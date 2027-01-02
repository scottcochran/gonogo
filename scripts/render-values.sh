#!/usr/bin/env bash
#
# render-values.sh: write the mesh's addresses into the one values file the
# Kafka chart reads them from, platform/kafka/values-mesh.yaml (ADR 0058).
#
# The addresses name the accounts and change with every rebuild, so they are
# read where they are made, each time, and the file is not committed. For
# each cloud: its egress address, from bootstrap/<cloud>'s outputs, which the
# other clouds' allowlists admit (ADR 0007); and its Kafka's external
# bootstrap, from the Kafka resource's status, once Strimzi has it. A cloud
# whose Kafka has no external bootstrap yet gets an empty one, and nothing
# reads from it. So a session runs it twice: after bootstrap/<cloud> is
# applied in all three, and again after the first deploy of Kafka in all
# three (platform/kafka/README.md).
#
# With --local it writes platform/kafka/values-mesh-local.yaml instead, for
# the two clusters of scripts/local-cluster.sh, which play AWS and GCP. They
# reach each other's nodes, with no allowlist, so only the bootstraps are
# read.
#
# Usage:
#   scripts/render-values.sh [--local]
#
# Requires tofu and bootstrap/<cloud>'s state for each cloud, and kubectl
# with the clouds' contexts. Written for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

local_env=0
if [ "${1:-}" = "--local" ]; then
  local_env=1
  shift
fi
if [ $# -gt 0 ]; then
  echo "usage: scripts/render-values.sh [--local]" >&2
  exit 1
fi

if [ "$local_env" -eq 1 ]; then
  out="$ROOT/platform/kafka/values-mesh-local.yaml"
  clouds="aws gcp"
else
  out="$ROOT/platform/kafka/values-mesh.yaml"
  clouds="aws gcp azure"
fi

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

# bootstrap <alias>: the external bootstrap Strimzi reports, or nothing.
bootstrap() {
  kubectl --context "$(context_of "$1")" --namespace kafka get kafka "$1" \
    -o jsonpath='{.status.listeners[?(@.name=="external")].bootstrapServers}' 2>/dev/null || true
}

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
{
  echo "# $(basename "$out"): written by scripts/render-values.sh on $(date -u +%Y-%m-%dT%H:%M:%SZ)."
  echo "# Not committed: the addresses name the accounts. Run it again after any"
  echo "# rebuild (platform/kafka/README.md)."
  echo "mesh:"
  echo "  clouds:"
  for cloud in $clouds; do
    echo "    $cloud:"
    if [ "$local_env" -eq 0 ]; then
      if ! egress="$(tofu -chdir="$ROOT/bootstrap/$cloud" output -raw egress_ip 2>/dev/null)" || [ -z "$egress" ]; then
        echo "could not read egress_ip of bootstrap/$cloud; is it applied, and its backend set up?" >&2
        exit 1
      fi
      echo "      egressIP: $egress"
    fi
    echo "      bootstrap: \"$(bootstrap "$cloud")\""
  done
} >"$tmp"

# The first line carries the time, so it is left out of the comparison.
if [ -f "$out" ] && cmp -s <(sed 1d "$out") <(sed 1d "$tmp"); then
  echo "$(basename "$out") is unchanged"
else
  if [ -f "$out" ]; then
    diff <(sed 1d "$out") <(sed 1d "$tmp") || true
  fi
  mv "$tmp" "$out"
  echo "wrote platform/kafka/$(basename "$out")"
fi
sed -n '4,$p' "$out"
