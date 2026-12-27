#!/usr/bin/env bash
#
# deploy.sh: install or upgrade the platform's layers in one cloud's cluster,
# in order, with the pinned Helm (ADR 0013).
#
# Applying is by hand, one cloud at a time (CLAUDE.md). This script makes the
# hand steps the same every time: it refuses to run unless the current kube
# context is the cloud named, shows what would change before it changes
# anything, and waits until each layer is ready before the next.
#
# Layers, in order:
#   strimzi  the Strimzi operator, from its pinned chart, in namespace kafka
#   kafka    platform/kafka with values-<cloud>.yaml; waits for the Kafka,
#            its topics and its users to be ready
#
# "local" is the cluster of scripts/local-cluster.sh, context kind-gonogo. It
# plays the AWS cluster, with platform/kafka/values-local.yaml laid over
# values-aws.yaml.
#
# Usage:
#   scripts/deploy.sh [--yes] <aws|gcp|azure|local> [strimzi|kafka|all]
#
# Without --yes, it asks before applying each layer. The layer is "all" when
# none is named. Requires kubectl, and the cloud's context in your kubeconfig
# (bootstrap/<cloud>: tofu output -raw kubeconfig_command). Written for bash
# 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAMESPACE=kafka

usage() {
  echo "usage: scripts/deploy.sh [--yes] <aws|gcp|azure|local> [strimzi|kafka|all]" >&2
  exit 1
}

yes=0
if [ "${1:-}" = "--yes" ]; then
  yes=1
  shift
fi
cloud="${1:-}"
layer="${2:-all}"
case "$cloud" in
  aws | gcp | azure)
    context="gonogo-$cloud"
    values=(-f "$ROOT/platform/kafka/values-$cloud.yaml")
    cluster="$cloud"
    ;;
  local)
    context="kind-gonogo"
    values=(-f "$ROOT/platform/kafka/values-aws.yaml" -f "$ROOT/platform/kafka/values-local.yaml")
    cluster=aws
    ;;
  *) usage ;;
esac
case "$layer" in
  strimzi | kafka | all) ;;
  *) usage ;;
esac

current="$(kubectl config current-context 2>/dev/null || true)"
if [ "$current" != "$context" ]; then
  echo "the current kube context is '$current'; $cloud is '$context'." >&2
  echo "switch with: kubectl config use-context $context" >&2
  exit 1
fi

"$ROOT/scripts/get-chart-tools.sh"
helm="$ROOT/.tools/bin/helm"
pin() { awk -v key="$1:" '$1 == key { print $2; exit }' "$ROOT/platform/versions.yaml"; }
strimzi_chart="$ROOT/.tools/charts/strimzi-kafka-operator-helm-3-chart-$(pin strimzi).tgz"

# confirm <what>: ask, unless --yes.
confirm() {
  if [ "$yes" -eq 1 ]; then
    return 0
  fi
  printf 'apply %s to %s? [y/N] ' "$1" "$context"
  read -r answer
  case "$answer" in
    y | Y | yes) return 0 ;;
    *)
      echo "not applied"
      exit 1
      ;;
  esac
}

rendered="$(mktemp)"
trap 'rm -f "$rendered"' EXIT

# quiet_helm: Helm, without its note on each link it follows, such as
# platform/kafka/topics. Every other line it writes still shows.
quiet_helm() {
  "$helm" "$@" 2> >(grep -v 'found symbolic link in path' >&2)
}

# diff_release <release> <chart> [args]: what Helm would change, from the
# cluster's own view. A first install shows everything as new.
diff_release() {
  local release="$1" status=0
  shift
  echo "== what would change: $release =="
  quiet_helm template "$release" "$@" --namespace "$NAMESPACE" >"$rendered"
  # kubectl diff exits 1 when there are differences, and more on an error.
  kubectl --context "$context" diff --namespace "$NAMESPACE" -f "$rendered" || status=$?
  if [ "$status" -gt 1 ]; then
    exit "$status"
  fi
}

if [ "$layer" = strimzi ] || [ "$layer" = all ]; then
  if kubectl --context "$context" get crd kafkas.kafka.strimzi.io >/dev/null 2>&1; then
    diff_release strimzi "$strimzi_chart"
  else
    echo "== strimzi $(pin strimzi): first install, with its CRDs =="
  fi
  confirm "strimzi $(pin strimzi)"
  "$helm" upgrade --install strimzi "$strimzi_chart" \
    --kube-context "$context" --namespace "$NAMESPACE" --create-namespace \
    --wait --timeout 5m
  kubectl --context "$context" --namespace "$NAMESPACE" rollout status deployment/strimzi-cluster-operator --timeout=5m
fi

if [ "$layer" = kafka ] || [ "$layer" = all ]; then
  if ! kubectl --context "$context" get crd kafkas.kafka.strimzi.io >/dev/null 2>&1; then
    echo "Strimzi is not installed in $context; deploy the strimzi layer first" >&2
    exit 1
  fi
  diff_release kafka "$ROOT/platform/kafka" "${values[@]}"
  confirm "the kafka chart"
  quiet_helm upgrade --install kafka "$ROOT/platform/kafka" "${values[@]}" \
    --kube-context "$context" --namespace "$NAMESPACE"
  # Helm cannot tell when Strimzi has made the cluster, so wait on Strimzi's
  # own conditions. The first start of three brokers takes some minutes.
  echo "waiting for Kafka $cluster to be ready"
  kubectl --context "$context" --namespace "$NAMESPACE" wait "kafka/$cluster" --for=condition=Ready --timeout=20m
  kubectl --context "$context" --namespace "$NAMESPACE" wait kafkatopic,kafkauser --all --for=condition=Ready --timeout=5m
  kubectl --context "$context" --namespace "$NAMESPACE" get kafka,kafkanodepool,kafkatopic,kafkauser
fi
