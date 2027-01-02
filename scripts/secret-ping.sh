#!/usr/bin/env bash
#
# secret-ping.sh: prove a value written with set-secret.sh reaches the
# cluster through External Secrets, in one cloud (ADR 0012).
#
# It is the path MirrorMaker 2's certificates take in phase 3 and the API
# keys in phase 4, so it is tried alone first. It writes a test value (the
# time, not a secret) as scope "test", name "PING", with
# scripts/set-secret.sh; asks for it with an ExternalSecret in namespace
# external-secrets, through the ClusterSecretStore "gonogo"; waits until the
# Kubernetes secret it makes holds the same value; then deletes the
# ExternalSecret, its secret, and the value in the cloud's store. So it tests
# the store's name, the controller's cloud identity and its grant at once.
#
# "local" and "local-gcp" are the clusters of scripts/local-cluster.sh. Their
# store is Kubernetes secrets in the same cluster
# (platform/secret-store/values-local.yaml), written the same way, so they
# need no cloud.
#
# Usage:
#   scripts/secret-ping.sh <aws|gcp|azure|local|local-gcp>
#
# Requires kubectl and the cloud's context, and what set-secret.sh needs.
# Written for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAMESPACE=external-secrets
NAME=secret-ping

cloud="${1:-}"
case "$cloud" in
  aws)
    context=gonogo-aws
    ref="key: /gonogo/test/PING"
    ;;
  gcp)
    context=gonogo-gcp
    ref="key: gonogo-test-PING"
    ;;
  azure)
    context=gonogo-azure
    ref="key: test-ping"
    ;;
  local | local-gcp)
    if [ "$cloud" = local ]; then context=kind-gonogo; else context=kind-gonogo-gcp; fi
    ref="key: test
        property: PING"
    ;;
  *)
    echo "usage: scripts/secret-ping.sh <aws|gcp|azure|local|local-gcp>" >&2
    exit 1
    ;;
esac

current="$(kubectl config current-context 2>/dev/null || true)"
if [ "$current" != "$context" ]; then
  echo "the current kube context is '$current'; $cloud is '$context'." >&2
  echo "switch with: kubectl config use-context $context" >&2
  exit 1
fi

k() { kubectl --context "$context" --namespace "$NAMESPACE" "$@"; }

cleanup() {
  k delete externalsecret "$NAME" --ignore-not-found --wait=false >/dev/null || true
  "$ROOT/scripts/set-secret.sh" --delete test PING "$cloud" || true
}
trap cleanup EXIT

expected="ping $cloud $(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf '%s' "$expected" | "$ROOT/scripts/set-secret.sh" test PING "$cloud"

# The secret it makes belongs to the ExternalSecret, and goes with it.
k apply -f - <<EOF
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: $NAME
  labels:
    project: gonogo
    managed-by: secret-ping
    layer: secrets
spec:
  refreshInterval: 1m
  secretStoreRef:
    kind: ClusterSecretStore
    name: gonogo
  target:
    name: $NAME
    creationPolicy: Owner
  data:
    - secretKey: ping
      remoteRef:
        $ref
EOF

echo "waiting for External Secrets to read the test value"
if ! k wait "externalsecret/$NAME" --for=condition=Ready --timeout=2m; then
  k describe "externalsecret/$NAME" | sed -n '/^Status:/,$p' >&2
  exit 1
fi

got="$(k get secret "$NAME" -o jsonpath='{.data.ping}' | base64 --decode)"
if [ "$got" != "$expected" ]; then
  echo "the secret holds '$got', not '$expected'" >&2
  exit 1
fi
echo "read back '$expected' through the store, in $context"
