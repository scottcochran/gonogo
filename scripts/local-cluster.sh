#!/usr/bin/env bash
#
# local-cluster.sh: a throwaway Kubernetes cluster in Docker, shaped like the
# clouds' clusters, to try the platform charts on before any cloud is applied.
#
# A chart mistake found here costs nothing; found in a cloud, it costs an hour
# of nodes. The cluster is kind's, at the clusters' Kubernetes minor
# (platform/versions.yaml). It has three Kafka workers, each in its own
# pretend zone, labelled gonogo/pool=kafka and tainted dedicated=kafka, as the
# kafka node pool is (bootstrap/README.md), and a control plane that also
# runs ordinary pods, as the system and apps pools do. Its context is
# kind-gonogo, which scripts/deploy.sh and scripts/kafka-ping.sh accept as
# "local"; it plays the AWS cluster.
#
# The mesh needs a second cluster to mirror from, "local-gcp", which plays
# the GCP cluster, with the context kind-gonogo-gcp. Both are on Docker's
# network "kind", so each reaches the other's nodes, as the clouds reach each
# other's load balancers (platform/kafka).
#
# Usage:
#   scripts/local-cluster.sh up [local|local-gcp]     make it, if it is not there
#   scripts/local-cluster.sh down [local|local-gcp]   delete it, and its volumes
#
# Requires: Docker, with about 6 GiB of memory for it, 12 GiB for both. kind is fetched at its
# pinned version by scripts/get-chart-tools.sh --kind. Written for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
case "${2:-local}" in
  local) NAME=gonogo ;;
  local-gcp) NAME=gonogo-gcp ;;
  *)
    echo "usage: scripts/local-cluster.sh up | down [local|local-gcp]" >&2
    exit 1
    ;;
esac

pin() { awk -v key="$1:" '$1 == key { print $2; exit }' "$ROOT/platform/versions.yaml"; }

if ! docker info >/dev/null 2>&1; then
  echo "Docker is not running" >&2
  exit 1
fi
"$ROOT/scripts/get-chart-tools.sh" --kind
kind="$ROOT/.tools/bin/kind"

# One Kafka worker in a pretend zone.
worker() {
  cat <<EOF
  - role: worker
    labels:
      gonogo/pool: kafka
      topology.kubernetes.io/zone: local-$1
    kubeadmConfigPatches:
      - |
        kind: JoinConfiguration
        nodeRegistration:
          taints:
            - key: dedicated
              value: kafka
              effect: NoSchedule
EOF
}

case "${1:-}" in
  up)
    if "$kind" get clusters 2>/dev/null | grep -qx "$NAME"; then
      echo "the local cluster is already up (context kind-$NAME)"
      exit 0
    fi
    {
      cat <<EOF
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
    labels:
      gonogo/pool: apps
    kubeadmConfigPatches:
      - |
        kind: InitConfiguration
        nodeRegistration:
          taints: []
EOF
      worker a
      worker b
      worker c
    } | "$kind" create cluster --name "$NAME" --image "$(pin kind-node)" --config -
    kubectl --context "kind-$NAME" get nodes --label-columns gonogo/pool,topology.kubernetes.io/zone
    ;;
  down)
    "$kind" delete cluster --name "$NAME"
    ;;
  *)
    echo "usage: scripts/local-cluster.sh up | down [local|local-gcp]" >&2
    exit 1
    ;;
esac
