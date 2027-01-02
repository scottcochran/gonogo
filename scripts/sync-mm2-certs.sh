#!/usr/bin/env bash
#
# sync-mm2-certs.sh: copy what one cloud's MirrorMaker 2 needs to read
# another cloud's Kafka into its own cloud's secret store (ADR 0007).
#
# For the flow from <source> to <target>, the target needs the source's
# cluster CA certificate, to trust its brokers, and the certificate and key of
# the source's user mm2-<target>, to be let in. Strimzi keeps both as
# Kubernetes secrets in the source cluster; this script reads them there and
# pipes each, byte for byte, to scripts/set-secret.sh, which writes it to the
# target's store under the scope mm2-<source>: CA_CRT, USER_CRT and USER_KEY.
# External Secrets brings them into the target cluster as the secret
# mm2-from-<source> (platform/kafka). Nothing is written to disk, to the
# command line or to OpenTofu state.
#
# Run it once the first deploy of Kafka has made the mm2-<target> users, and
# again after Strimzi renews a certificate in a source cluster (the rotation
# runbook). It asks External Secrets in the target to read the new values
# at once, rather than at its next hourly refresh.
#
# Usage:
#   scripts/sync-mm2-certs.sh [--local] [<source> <target>]
#
# With no flow named, every flow: six among the clouds, two with --local
# (aws and gcp, the two clusters of scripts/local-cluster.sh). Requires
# kubectl with the clouds' contexts, and what set-secret.sh needs. Written
# for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAMESPACE=kafka

local_env=0
if [ "${1:-}" = "--local" ]; then
  local_env=1
  shift
fi
if [ "$local_env" -eq 1 ]; then
  clouds="aws gcp"
else
  clouds="aws gcp azure"
fi

usage() {
  echo "usage: scripts/sync-mm2-certs.sh [--local] [<source> <target>]" >&2
  exit 1
}

context_of() {
  if [ "$local_env" -eq 1 ]; then
    case "$1" in
      aws) echo kind-gonogo ;;
      gcp) echo kind-gonogo-gcp ;;
    esac
  else
    echo "gonogo-$1"
  fi
}

# store_of <alias>: the name set-secret.sh knows that cloud's store by.
store_of() {
  if [ "$local_env" -eq 1 ]; then
    case "$1" in
      aws) echo local ;;
      gcp) echo local-gcp ;;
    esac
  else
    echo "$1"
  fi
}

case $# in
  0)
    flows=""
    for source in $clouds; do
      for target in $clouds; do
        [ "$source" = "$target" ] || flows="$flows $source:$target"
      done
    done
    ;;
  2)
    case " $clouds " in *" $1 "*) ;; *) usage ;; esac
    case " $clouds " in *" $2 "*) ;; *) usage ;; esac
    [ "$1" != "$2" ] || usage
    flows="$1:$2"
    ;;
  *) usage ;;
esac

# copy <context> <secret> <key> <scope> <NAME> <store>: one value, from a
# Kubernetes secret in the source to the target's store, through a pipe.
copy() {
  local context="$1" secret="$2" key="$3" scope="$4" name="$5" store="$6" data
  data="$(kubectl --context "$context" --namespace "$NAMESPACE" get secret "$secret" \
    -o "jsonpath={.data.${key//./\\.}}" 2>/dev/null || true)"
  if [ -z "$data" ]; then
    echo "$context has no $key in the secret $secret; has Kafka with the mesh been deployed there?" >&2
    exit 1
  fi
  printf '%s' "$data" | base64 --decode | "$ROOT/scripts/set-secret.sh" "$scope" "$name" "$store"
}

for flow in $flows; do
  source="${flow%%:*}"
  target="${flow##*:}"
  from="$(context_of "$source")"
  to="$(context_of "$target")"
  store="$(store_of "$target")"
  echo "== $source to $target: from $from into the store of $target"
  copy "$from" "$source-cluster-ca-cert" ca.crt "mm2-$source" CA_CRT "$store"
  copy "$from" "mm2-$target" user.crt "mm2-$source" USER_CRT "$store"
  copy "$from" "mm2-$target" user.key "mm2-$source" USER_KEY "$store"
  # External Secrets reads again when this annotation changes.
  if kubectl --context "$to" --namespace "$NAMESPACE" get externalsecret "mm2-from-$source" >/dev/null 2>&1; then
    kubectl --context "$to" --namespace "$NAMESPACE" annotate externalsecret "mm2-from-$source" \
      --overwrite "force-sync=$(date +%s)" >/dev/null
    echo "asked $to to read mm2-from-$source again"
  fi
done
