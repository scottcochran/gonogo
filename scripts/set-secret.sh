#!/usr/bin/env bash
#
# set-secret.sh: write one secret value to each cloud's secret store, under
# the name External Secrets reads it by (ADR 0012).
#
# Secret values never enter OpenTofu state, Helm values or the repository
# (CLAUDE.md). This script is the one way they go in: from standard input,
# or typed at a prompt that does not echo, so a value is never on a command
# line or in shell history. Adapted from ../multi-cloud's, with the gonogo
# prefix.
#
# Usage:
#   scripts/set-secret.sh <scope> <NAME> [aws] [gcp] [azure] [local] [local-gcp] < value
#   scripts/set-secret.sh --delete <scope> <NAME> [aws] [gcp] [azure] [local] [local-gcp]
#
# Examples:
#   scripts/set-secret.sh agents ANTHROPIC_API_KEY aws
#   scripts/set-secret.sh mm2-aws CA_CRT gcp azure < ca.crt
#
# With no cloud named, all three. Where the value goes, for scope "agents"
# and name "API_KEY":
#   aws    Parameter Store SecureString  /gonogo/agents/API_KEY
#   gcp    Secret Manager secret         gonogo-agents-API_KEY
#   azure  Key Vault secret              agents-api-key
#   local  Kubernetes secret "agents", key API_KEY, in namespace
#          secret-store of kind-gonogo (local-gcp: of kind-gonogo-gcp)
#
# The two local clusters of scripts/local-cluster.sh play the store with
# Kubernetes secrets (platform/secret-store), so the mesh is tried there
# with the same scripts. They are named only when asked for.
#
# The stores differ in how long a secret lasts. Parameter Store and Secret
# Manager outlive the cluster: a secret stays after bootstrap/<cloud> is
# torn down, until --delete. The Key Vault is part of bootstrap/azure and
# goes with it. --delete in Azure also purges, so the name can be used again
# at once.
#
# A running pod keeps the value it started with. After changing one, wait
# for the ExternalSecret's refresh, then restart what reads it.
#
# Needs: each cloud's CLI signed in. GOOGLE_PROJECT from .env for gcp;
# bootstrap/azure applied, for its vault's name. Written for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

usage() {
  sed -n '12,14p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' >&2
  exit 2
}

delete=0
if [ "${1:-}" = "--delete" ]; then
  delete=1
  shift
fi
if [ $# -lt 2 ]; then
  usage
fi
SCOPE="$1"
NAME="$2"
shift 2
CLOUDS="${*:-aws gcp azure}"

case "$SCOPE" in
  -* | *[!a-z0-9-]* | "")
    echo "scope must be lowercase letters, digits and hyphens" >&2
    exit 2
    ;;
esac
# Upper case only, so that two names cannot become one in Azure, which
# lowers them.
case "$NAME" in
  [!A-Z]* | *[!A-Z0-9_]* | "")
    echo "NAME must be upper-case letters, digits and underscores, starting with a letter" >&2
    exit 2
    ;;
esac
for cloud in $CLOUDS; do
  case "$cloud" in
    aws | gcp | azure | local | local-gcp) ;;
    *)
      echo "unknown cloud: $cloud (expected aws, gcp, azure, local or local-gcp)" >&2
      exit 2
      ;;
  esac
done

VALUE=""
if [ "$delete" -eq 0 ]; then
  if [ -t 0 ]; then
    printf 'Value for %s (not shown): ' "$NAME" >&2
    IFS= read -rs VALUE
    printf '\n' >&2
  else
    # Byte for byte: $(cat) alone would drop a final newline, which a
    # certificate file has.
    VALUE="$(
      cat
      printf x
    )"
    VALUE="${VALUE%x}"
  fi
  if [ -z "$VALUE" ]; then
    echo "empty value; nothing stored" >&2
    exit 1
  fi
fi

tmp=""
trap 'if [ -n "$tmp" ]; then rm -f "$tmp"; fi' EXIT

aws_secret() {
  local param="/gonogo/$SCOPE/$NAME"
  if [ "$delete" -eq 1 ]; then
    if aws ssm delete-parameter --name "$param" >/dev/null 2>&1; then
      echo "aws    deleted $param"
    else
      echo "aws    $param was not there"
    fi
    return
  fi
  # The value is piped in, not passed on the command line. Tags cannot be
  # given with --overwrite, so they are added after.
  printf '%s' "$VALUE" | aws ssm put-parameter --name "$param" \
    --type SecureString --overwrite --value "file:///dev/stdin" >/dev/null
  aws ssm add-tags-to-resource --resource-type Parameter --resource-id "$param" \
    --tags Key=project,Value=gonogo Key=managed-by,Value=set-secret Key=layer,Value=secrets
  echo "aws    $param"
}

gcp_secret() {
  : "${GOOGLE_PROJECT:?set GOOGLE_PROJECT in .env}"
  local secret="gonogo-$SCOPE-$NAME"
  if [ "$delete" -eq 1 ]; then
    if gcloud secrets delete "$secret" --project "$GOOGLE_PROJECT" --quiet >/dev/null 2>&1; then
      echo "gcp    deleted $secret"
    else
      echo "gcp    $secret was not there"
    fi
    return
  fi
  if ! gcloud secrets describe "$secret" --project "$GOOGLE_PROJECT" >/dev/null 2>&1; then
    gcloud secrets create "$secret" --project "$GOOGLE_PROJECT" \
      --replication-policy=user-managed --locations=us-east1 \
      --labels=project=gonogo,managed-by=set-secret,layer=secrets >/dev/null
  fi
  printf '%s' "$VALUE" | gcloud secrets versions add "$secret" \
    --project "$GOOGLE_PROJECT" --data-file=- >/dev/null
  echo "gcp    $secret"
}

azure_secret() {
  local vault_uri vault secret
  vault_uri="$(tofu -chdir="$ROOT/bootstrap/azure" output -raw key_vault_uri)"
  vault="${vault_uri#https://}"
  vault="${vault%%.*}"
  secret="$(printf '%s-%s' "$SCOPE" "$NAME" | tr '[:upper:]_' '[:lower:]-')"
  if [ "$delete" -eq 1 ]; then
    if ! az keyvault secret delete --vault-name "$vault" --name "$secret" \
      --only-show-errors --output none 2>/dev/null; then
      echo "azure  $secret was not there"
      return
    fi
    # Deleting takes a moment; purging before it finishes is refused.
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
      if az keyvault secret purge --vault-name "$vault" --name "$secret" \
        --only-show-errors --output none 2>/dev/null; then
        echo "azure  deleted and purged $secret"
        return
      fi
      sleep 5
    done
    echo "azure  deleted $secret, but could not purge it; it is kept 7 days" >&2
    return 1
  fi
  # az reads the value from a file, so it is not on the command line. The
  # file is readable only by you and removed at once.
  tmp="$(mktemp)"
  printf '%s' "$VALUE" >"$tmp"
  az keyvault secret set --vault-name "$vault" --name "$secret" --file "$tmp" \
    --tags project=gonogo managed-by=set-secret layer=secrets \
    --only-show-errors --output none
  rm -f "$tmp"
  tmp=""
  echo "azure  $secret"
}

# kube_secret <context>: the secret <scope> in namespace secret-store, with
# one key per NAME. The value goes in a patch read from standard input, not
# on the command line.
kube_secret() {
  local context="$1" namespace=secret-store encoded
  local k=(kubectl --context "$context" --namespace "$namespace")
  if [ "$delete" -eq 1 ]; then
    if "${k[@]}" patch secret "$SCOPE" --type json \
      --patch "[{\"op\": \"remove\", \"path\": \"/data/$NAME\"}]" >/dev/null 2>&1; then
      echo "$context  deleted $SCOPE/$NAME"
    else
      echo "$context  $SCOPE/$NAME was not there"
    fi
    return
  fi
  if ! "${k[@]}" get secret "$SCOPE" >/dev/null 2>&1; then
    "${k[@]}" create secret generic "$SCOPE" >/dev/null
    "${k[@]}" label secret "$SCOPE" project=gonogo managed-by=set-secret layer=secrets >/dev/null
  fi
  encoded="$(printf '%s' "$VALUE" | base64 | tr -d '\n')"
  printf '{"data": {"%s": "%s"}}' "$NAME" "$encoded" |
    "${k[@]}" patch secret "$SCOPE" --type merge --patch-file /dev/stdin >/dev/null
  echo "$context  $SCOPE/$NAME"
}

for cloud in $CLOUDS; do
  case "$cloud" in
    aws) aws_secret ;;
    gcp) gcp_secret ;;
    azure) azure_secret ;;
    local) kube_secret kind-gonogo ;;
    local-gcp) kube_secret kind-gonogo-gcp ;;
  esac
done
