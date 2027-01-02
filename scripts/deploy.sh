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
#   lb-controller     AWS only: the AWS Load Balancer Controller, from its
#                     pinned chart, in kube-system (ADR 0007, 0059)
#   external-secrets  External Secrets, from its pinned chart, in namespace
#                     external-secrets, tied to its cloud identity (ADR 0012)
#   secret-store      platform/secret-store: the ClusterSecretStore; waits
#                     until External Secrets can read the cloud's store
#   strimzi           the Strimzi operator, from its pinned chart, in
#                     namespace kafka
#   kafka             platform/kafka with values-<cloud>.yaml, and in a cloud
#                     values-mesh.yaml when it exists; waits for the Kafka,
#                     its topics and its users to be ready, and then for
#                     MirrorMaker 2 and its secrets, if the mesh has any
#
# What names an account (the VPC, the GCP project, the Azure identity and
# vault) is read from bootstrap/<cloud>'s outputs when its layer is applied,
# not kept in a values file (platform/operators).
#
# "local" is the cluster of scripts/local-cluster.sh, context kind-gonogo. It
# plays the AWS cluster, with each chart's values-local.yaml laid over
# values-aws.yaml. "local-gcp", context kind-gonogo-gcp, plays the GCP one
# the same way, for the mesh. They have no load balancer controller, and
# their secret store is Kubernetes secrets in the same cluster. They need no
# cloud.
#
# Usage:
#   scripts/deploy.sh [--yes] <aws|gcp|azure|local|local-gcp> [layer|all]
#
# Without --yes, it asks before applying each layer. The layer is "all" when
# none is named. Requires kubectl, and the cloud's context in your kubeconfig
# (bootstrap/<cloud>: tofu output -raw kubeconfig_command); for a cloud's
# operators, tofu and bootstrap/<cloud>'s state. Written for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAMESPACE=kafka
LAYERS="lb-controller external-secrets secret-store strimzi kafka"

usage() {
  echo "usage: scripts/deploy.sh [--yes] <aws|gcp|azure|local|local-gcp> [${LAYERS// /|}|all]" >&2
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
    store_values=(-f "$ROOT/platform/secret-store/values-$cloud.yaml")
    cluster="$cloud"
    mesh="$ROOT/platform/kafka/values-mesh.yaml"
    ;;
  local | local-gcp)
    if [ "$cloud" = local ]; then
      context="kind-gonogo"
      cluster=aws
    else
      context="kind-gonogo-gcp"
      cluster=gcp
    fi
    values=(-f "$ROOT/platform/kafka/values-$cluster.yaml" -f "$ROOT/platform/kafka/values-local.yaml")
    store_values=(-f "$ROOT/platform/secret-store/values-local.yaml")
    mesh="$ROOT/platform/kafka/values-mesh-local.yaml"
    ;;
  *) usage ;;
esac
case " $LAYERS all " in
  *" $layer "*) ;;
  *) usage ;;
esac
if [ "$layer" = lb-controller ] && [ "$cloud" != aws ]; then
  echo "the lb-controller layer is for AWS only" >&2
  exit 1
fi

# applying <layer>: whether this run applies it.
applying() {
  [ "$layer" = "$1" ] || [ "$layer" = all ]
}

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
eso_chart="$ROOT/.tools/charts/external-secrets-$(pin external-secrets).tgz"
lbc_chart="$ROOT/.tools/charts/aws-load-balancer-controller-$(pin aws-load-balancer-controller).tgz"
operators="$ROOT/platform/operators"

# output <name>: one of bootstrap/<cloud>'s outputs.
output() {
  local value
  if ! value="$(tofu -chdir="$ROOT/bootstrap/$cloud" output -raw "$1")" || [ -z "$value" ]; then
    echo "could not read output $1 of bootstrap/$cloud; is it applied, and its backend set up?" >&2
    exit 1
  fi
  printf '%s' "$value"
}

# has_crd <name>: whether the cluster serves it.
has_crd() {
  kubectl --context "$context" get crd "$1" >/dev/null 2>&1
}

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

# diff_release <release> <namespace> <chart> [args]: what Helm would change,
# from the cluster's own view. A first install shows everything as new. In a
# namespace not made yet, the cluster cannot say, so it only says so.
diff_release() {
  local release="$1" namespace="$2" status=0
  shift 2
  if ! kubectl --context "$context" get namespace "$namespace" >/dev/null 2>&1; then
    echo "== $release: first install, in a new namespace $namespace =="
    return
  fi
  echo "== what would change: $release =="
  quiet_helm template "$release" "$@" --namespace "$namespace" >"$rendered"
  # kubectl diff exits 1 when there are differences, and more on an error.
  kubectl --context "$context" diff --namespace "$namespace" -f "$rendered" || status=$?
  if [ "$status" -gt 1 ]; then
    exit "$status"
  fi
}

if applying lb-controller && [ "$cloud" = aws ]; then
  lbc_args=(-f "$operators/aws-load-balancer-controller.yaml" --set "vpcId=$(output vpc_id)")
  diff_release aws-load-balancer-controller kube-system "$lbc_chart" "${lbc_args[@]}"
  confirm "the AWS Load Balancer Controller $(pin aws-load-balancer-controller)"
  "$helm" upgrade --install aws-load-balancer-controller "$lbc_chart" "${lbc_args[@]}" \
    --kube-context "$context" --namespace kube-system --wait --timeout 5m
  kubectl --context "$context" --namespace kube-system rollout status deployment/aws-load-balancer-controller --timeout=5m
fi

if applying external-secrets; then
  eso_args=(-f "$operators/external-secrets.yaml")
  case "$cloud" in
    gcp)
      eso_args+=(--set-string "serviceAccount.annotations.iam\.gke\.io/gcp-service-account=$(output external_secrets_service_account)")
      ;;
    azure)
      eso_args+=(--set-string "serviceAccount.annotations.azure\.workload\.identity/client-id=$(output external_secrets_client_id)")
      eso_args+=(--set-string "serviceAccount.annotations.azure\.workload\.identity/tenant-id=$(output tenant_id)")
      ;;
  esac
  diff_release external-secrets external-secrets "$eso_chart" "${eso_args[@]}"
  confirm "External Secrets $(pin external-secrets)"
  "$helm" upgrade --install external-secrets "$eso_chart" "${eso_args[@]}" \
    --kube-context "$context" --namespace external-secrets --create-namespace \
    --wait --timeout 5m
fi

if applying secret-store; then
  if ! has_crd clustersecretstores.external-secrets.io; then
    echo "External Secrets is not installed in $context; deploy the external-secrets layer first" >&2
    exit 1
  fi
  case "$cloud" in
    gcp) store_values+=(--set-string "gcp.projectID=$(output project_id)") ;;
    azure) store_values+=(--set-string "azure.vaultUrl=$(output key_vault_uri)") ;;
  esac
  diff_release secret-store external-secrets "$ROOT/platform/secret-store" "${store_values[@]}"
  confirm "the secret store"
  "$helm" upgrade --install secret-store "$ROOT/platform/secret-store" "${store_values[@]}" \
    --kube-context "$context" --namespace external-secrets
  # Ready means External Secrets reached the cloud's store with its own
  # identity. When it is not, the store's status says why.
  echo "waiting for the secret store to be ready"
  if ! kubectl --context "$context" wait clustersecretstore/gonogo --for=condition=Ready --timeout=2m; then
    kubectl --context "$context" describe clustersecretstore/gonogo | sed -n '/^Status:/,$p' >&2
    exit 1
  fi
fi

if applying strimzi; then
  if has_crd kafkas.kafka.strimzi.io; then
    diff_release strimzi "$NAMESPACE" "$strimzi_chart"
  else
    echo "== strimzi $(pin strimzi): first install, with its CRDs =="
  fi
  confirm "strimzi $(pin strimzi)"
  "$helm" upgrade --install strimzi "$strimzi_chart" \
    --kube-context "$context" --namespace "$NAMESPACE" --create-namespace \
    --wait --timeout 5m
  kubectl --context "$context" --namespace "$NAMESPACE" rollout status deployment/strimzi-cluster-operator --timeout=5m
fi

if applying kafka; then
  if ! has_crd kafkas.kafka.strimzi.io; then
    echo "Strimzi is not installed in $context; deploy the strimzi layer first" >&2
    exit 1
  fi
  # The mesh's addresses, from scripts/render-values.sh: values-mesh.yaml in
  # the clouds, values-mesh-local.yaml on the local clusters. Without them
  # Kafka has no external listener and no MirrorMaker 2.
  if [ -f "$mesh" ]; then
    values+=(-f "$mesh")
    echo "with the mesh values in platform/kafka/$(basename "$mesh")"
  fi
  if [ -f "$mesh" ] && ! has_crd externalsecrets.external-secrets.io; then
    echo "External Secrets is not installed in $context; deploy the external-secrets layer first" >&2
    exit 1
  fi
  diff_release kafka "$NAMESPACE" "$ROOT/platform/kafka" "${values[@]}"
  confirm "the kafka chart"
  quiet_helm upgrade --install kafka "$ROOT/platform/kafka" "${values[@]}" \
    --kube-context "$context" --namespace "$NAMESPACE"
  # Helm cannot tell when Strimzi has made the cluster, so wait on Strimzi's
  # own conditions. The first start of three brokers takes some minutes.
  echo "waiting for Kafka $cluster to be ready"
  kubectl --context "$context" --namespace "$NAMESPACE" wait "kafka/$cluster" --for=condition=Ready --timeout=20m
  kubectl --context "$context" --namespace "$NAMESPACE" wait kafkatopic,kafkauser --all --for=condition=Ready --timeout=5m
  kubectl --context "$context" --namespace "$NAMESPACE" get kafka,kafkanodepool,kafkatopic,kafkauser
  # MirrorMaker 2 starts once its certificates from the other clouds are here
  # (scripts/sync-mm2-certs.sh); its first start takes a few minutes.
  if [ -n "$(kubectl --context "$context" --namespace "$NAMESPACE" get kafkamirrormaker2 -o name 2>/dev/null)" ]; then
    echo "waiting for the certificates from the other clouds"
    kubectl --context "$context" --namespace "$NAMESPACE" wait externalsecret --all --for=condition=Ready --timeout=5m
    echo "waiting for MirrorMaker 2 to be ready"
    kubectl --context "$context" --namespace "$NAMESPACE" wait kafkamirrormaker2/mm2 --for=condition=Ready --timeout=15m
    kubectl --context "$context" --namespace "$NAMESPACE" get kafkamirrormaker2,externalsecret
  fi
fi
