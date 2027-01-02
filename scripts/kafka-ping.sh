#!/usr/bin/env bash
#
# kafka-ping.sh: prove one cloud's Kafka works end to end, as a client sees
# it, and that its shared records reach the other clouds. Phase 2 is done
# when the first part passes in each cloud; phase 3 when the second does.
#
# It runs a short-lived pod in namespace kafka, from the Kafka image pinned in
# platform/versions.yaml, as the KafkaUser "ping" (platform/kafka). Over the
# internal TLS listener, with ping's client certificate, it sends one record
# to shared.test.ping.v1, keyed by the cloud, then reads the topic in the
# consumer group <cloud>-ping until that record comes back. So it tests the
# listener, the certificates, the ACLs, the topic and a consumer group at
# once. The record carries only the cloud and the time (topics/README.md).
#
# With the mesh, it then looks for the same record in each other cloud whose
# MirrorMaker 2 reads from this one: in that cloud's cluster, as its own ping
# user, it reads <this cloud>.shared.test.ping.v1 in the group
# <that cloud>-ping until the record arrives, or three minutes pass. A new
# copy topic is made within a minute of the first record (ADR 0006), so the
# first ping of a session takes longest. Running it in each cloud covers the
# six flows. A cloud whose context is not in your kubeconfig is skipped, and
# named.
#
# Usage:
#   scripts/kafka-ping.sh <aws|gcp|azure|local|local-gcp>
#
# "local" and "local-gcp" are the clusters of scripts/local-cluster.sh, which
# play AWS and GCP. Requires kubectl and the clouds' contexts. Written for
# bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAMESPACE=kafka
TOPIC=shared.test.ping.v1

# context_of <alias>: the kube context of that cloud, in the clouds or on the
# local clusters.
context_of() {
  if [ "$env" = local ]; then
    case "$1" in
      aws) echo kind-gonogo ;;
      gcp) echo kind-gonogo-gcp ;;
      *) echo "" ;;
    esac
  else
    echo "gonogo-$1"
  fi
}

case "${1:-}" in
  aws | gcp | azure)
    env=cloud
    cluster="$1"
    ;;
  local)
    env=local
    cluster=aws
    ;;
  local-gcp)
    env=local
    cluster=gcp
    ;;
  *)
    echo "usage: scripts/kafka-ping.sh <aws|gcp|azure|local|local-gcp>" >&2
    exit 1
    ;;
esac
context="$(context_of "$cluster")"

pin() { awk -v key="$1:" '$1 == key { print $2; exit }' "$ROOT/platform/versions.yaml"; }
image="$(pin kafka-image)"
sent_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
record="{\"cloud\":\"$cluster\",\"sent_at\":\"$sent_at\"}"

# What the pod runs. Kafka reads a PEM key store that holds the key and its
# certificate in one file; Strimzi gives them apart. MODE "send" sends the
# record and reads it back; "look" reads the copy in another cloud, with
# tries of twenty seconds until the deadline.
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
read_topic() {
  /opt/kafka/bin/kafka-console-consumer.sh \
    --bootstrap-server "$BOOTSTRAP" --topic "$1" --group "$GROUP" \
    --command-config /tmp/client.properties \
    --consumer-property auto.offset.reset=earliest \
    --timeout-ms 20000 2>/dev/null | grep -m 1 -F "$RECORD"
}
if [ "$MODE" = send ]; then
  echo "$KEY|$RECORD" | /opt/kafka/bin/kafka-console-producer.sh \
    --bootstrap-server "$BOOTSTRAP" --topic "$TOPIC" \
    --command-config /tmp/client.properties \
    --reader-property parse.key=true --reader-property key.separator='|'
  echo "sent: $RECORD"
  # Read from where the group left off; a new group starts at the beginning.
  if read_topic "$TOPIC" >/dev/null; then
    echo "read back in group $GROUP"
  else
    echo "the record did not come back" >&2
    exit 1
  fi
else
  deadline=$(($(date +%s) + 180))
  while [ "$(date +%s)" -lt "$deadline" ]; do
    if read_topic "$TOPIC" >/dev/null; then
      echo "arrived as $TOPIC, read in group $GROUP"
      exit 0
    fi
  done
  echo "the record did not arrive as $TOPIC in three minutes" >&2
  exit 1
fi
EOF

# ping_pod <alias> <mode> <topic>: run the pod in that cloud's cluster, as its
# ping user, in its group <alias>-ping.
ping_pod() {
  local alias="$1" mode="$2" topic="$3" ctx overrides pod
  ctx="$(context_of "$alias")"
  pod="ping-$mode-$(date -u +%Y%m%d%H%M%S)"
  overrides="$(python3 - "$pod" "$image" "$alias" "$mode" "$topic" "$cluster" "$record" "$run" <<'PY'
import json
import sys

pod, image, alias, mode, topic, key, record, run = sys.argv[1:]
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
                {"name": "MODE", "value": mode},
                {"name": "TOPIC", "value": topic},
                {"name": "GROUP", "value": f"{alias}-ping"},
                {"name": "KEY", "value": key},
                {"name": "RECORD", "value": record},
                {"name": "BOOTSTRAP", "value": f"{alias}-kafka-bootstrap:9093"},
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
            {"name": "ca", "secret": {"secretName": f"{alias}-cluster-ca-cert"}},
        ],
    },
}))
PY
)"
  kubectl --context "$ctx" --namespace "$NAMESPACE" run "$pod" \
    --image "$image" --restart=Never --rm --attach --quiet \
    --pod-running-timeout=3m --overrides "$overrides"
}

current="$(kubectl config current-context 2>/dev/null || true)"
if [ "$current" != "$context" ]; then
  echo "the current kube context is '$current'; $1 is '$context'." >&2
  echo "switch with: kubectl config use-context $context" >&2
  exit 1
fi

echo "ping $cluster in $context"
ping_pod "$cluster" send "$TOPIC"

# The mesh: every other cloud whose MirrorMaker 2 has a mirror from this one.
known="$(kubectl config get-contexts -o name)"
failed=0
for peer in aws gcp azure; do
  [ "$peer" != "$cluster" ] || continue
  ctx="$(context_of "$peer")"
  [ -n "$ctx" ] || continue
  if ! printf '%s\n' "$known" | grep -qx "$ctx"; then
    echo "$peer: no context $ctx; not looked at"
    continue
  fi
  sources="$(kubectl --context "$ctx" --namespace "$NAMESPACE" get kafkamirrormaker2 mm2 \
    -o jsonpath='{.spec.mirrors[*].source.alias}' 2>/dev/null || true)"
  case " $sources " in
    *" $cluster "*) ;;
    *)
      echo "$peer: no mirror from $cluster; not looked at"
      continue
      ;;
  esac
  echo "look for it in $peer, in $ctx"
  if ! ping_pod "$peer" look "$cluster.$TOPIC"; then
    failed=1
  fi
done
exit "$failed"
