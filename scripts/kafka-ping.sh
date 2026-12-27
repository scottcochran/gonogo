#!/usr/bin/env bash
#
# kafka-ping.sh: prove one cloud's Kafka works end to end, as a client sees
# it. Phase 2 is done when this passes in each cloud.
#
# It runs a short-lived pod in namespace kafka, from the Kafka image pinned in
# platform/versions.yaml, as the KafkaUser "ping" (platform/kafka). Over the
# internal TLS listener, with ping's client certificate, it sends one record
# to shared.test.ping.v1, keyed by the cloud, then reads the topic in the
# consumer group <cloud>-ping until that record comes back. So it tests the
# listener, the certificates, the ACLs, the topic and a consumer group at
# once. The record carries only the cloud and the time (topics/README.md).
#
# Phase 3 adds the check that the record appears in the other two clouds as
# <cloud>.shared.test.ping.v1.
#
# Usage:
#   scripts/kafka-ping.sh <aws|gcp|azure|local>
#
# "local" is the cluster of scripts/local-cluster.sh, which plays AWS.
# Requires kubectl and the cloud's context. Written for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAMESPACE=kafka
TOPIC=shared.test.ping.v1

case "${1:-}" in
  aws | gcp | azure)
    context="gonogo-$1"
    cluster="$1"
    ;;
  local)
    context="kind-gonogo"
    cluster=aws
    ;;
  *)
    echo "usage: scripts/kafka-ping.sh <aws|gcp|azure|local>" >&2
    exit 1
    ;;
esac

pin() { awk -v key="$1:" '$1 == key { print $2; exit }' "$ROOT/platform/versions.yaml"; }
image="$(pin kafka-image)"
sent_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
pod="ping-$(date -u +%Y%m%d%H%M%S)"

# What the pod runs. Kafka reads a PEM key store that holds the key and its
# certificate in one file; Strimzi gives them apart.
read -r -d '' run <<'EOF' || true
set -eu
cat /certs/user/user.key /certs/user/user.crt > /tmp/user.pem
cat > /tmp/client.properties <<PROPS
security.protocol=SSL
ssl.truststore.type=PEM
ssl.truststore.location=/certs/ca/ca.crt
ssl.keystore.type=PEM
ssl.keystore.location=/tmp/user.pem
PROPS
record="{\"cloud\":\"$CLOUD\",\"sent_at\":\"$SENT_AT\"}"
echo "$CLOUD|$record" | /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server "$BOOTSTRAP" --topic "$TOPIC" \
  --command-config /tmp/client.properties \
  --reader-property parse.key=true --reader-property key.separator='|'
echo "sent: $record"
# Read from where the group left off; a new group starts at the beginning.
# Stop when twenty seconds pass with nothing new, and look for the record
# just sent among what was read.
if /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server "$BOOTSTRAP" --topic "$TOPIC" --group "$CLOUD-ping" \
  --command-config /tmp/client.properties \
  --consumer-property auto.offset.reset=earliest \
  --timeout-ms 20000 2>/dev/null | grep -m 1 -F "$record"; then
  echo "read back in group $CLOUD-ping"
else
  echo "the record did not come back" >&2
  exit 1
fi
EOF

overrides="$(python3 - "$pod" "$image" "$cluster" "$TOPIC" "$sent_at" "$run" <<'PY'
import json
import sys

pod, image, cluster, topic, sent_at, run = sys.argv[1:]
print(json.dumps({
    "apiVersion": "v1",
    "metadata": {"labels": {"project": "gonogo", "managed-by": "kafka-ping", "layer": "kafka"}},
    "spec": {
        "restartPolicy": "Never",
        "securityContext": {"runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}},
        "containers": [{
            "name": pod,
            "image": image,
            "command": ["/bin/bash", "-c", run],
            "env": [
                {"name": "CLOUD", "value": cluster},
                {"name": "TOPIC", "value": topic},
                {"name": "SENT_AT", "value": sent_at},
                {"name": "BOOTSTRAP", "value": f"{cluster}-kafka-bootstrap:9093"},
            ],
            "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
            "resources": {"requests": {"cpu": "100m", "memory": "512Mi"}, "limits": {"memory": "512Mi"}},
            "volumeMounts": [
                {"name": "user", "mountPath": "/certs/user", "readOnly": True},
                {"name": "ca", "mountPath": "/certs/ca", "readOnly": True},
            ],
        }],
        "volumes": [
            {"name": "user", "secret": {"secretName": "ping"}},
            {"name": "ca", "secret": {"secretName": f"{cluster}-cluster-ca-cert"}},
        ],
    },
}))
PY
)"

echo "ping $cluster in $context"
kubectl --context "$context" --namespace "$NAMESPACE" run "$pod" \
  --image "$image" --restart=Never --rm --attach --quiet \
  --pod-running-timeout=3m --overrides "$overrides"
