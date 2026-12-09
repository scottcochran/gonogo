#!/usr/bin/env bash
#
# azure-budget.sh: create or update the langchain-cloud monthly budget in the
# Azure subscription. Pay-as-you-go has no spending limit, so this alert is
# the only warning that a cluster was left running (docs/cost-estimate.md).
#
# The budget lives at subscription scope, outside OpenTofu, like the resource
# group: it survives `tofu destroy` and `az group delete`, and keeps counting
# across rebuilds. It counts only this project's two resource groups, so
# ../multi-cloud's spend in the same subscription does not trip it.
#
# It is created through the REST API because `az consumption budget create`
# cannot attach notifications (same as ../multi-cloud).
#
# Usage:
#   scripts/azure-budget.sh [--dry-run] <monthly amount in USD>
#
# Needs ARM_SUBSCRIPTION_ID and BUDGET_EMAIL from .env. Azure requires an
# email address on every alert at subscription scope; subscription Owners are
# notified as well. --dry-run prints the request body and sends nothing.
#
# Remove it with:
#   az consumption budget delete --budget-name langchain-cloud-monthly

set -euo pipefail

NAME="langchain-cloud-monthly"
RESOURCE_GROUPS='"langchain-cloud-sandbox", "langchain-cloud-sandbox-aks-nodes"'
API_VERSION="2023-05-01"

dry_run=false
if [ "${1:-}" = "--dry-run" ]; then
  dry_run=true
  shift
fi

amount="${1:-}"
if ! printf '%s' "$amount" | grep -Eq '^[0-9]+(\.[0-9]{1,2})?$'; then
  echo "usage: $0 [--dry-run] <monthly amount in USD>" >&2
  exit 2
fi

: "${ARM_SUBSCRIPTION_ID:?set ARM_SUBSCRIPTION_ID in .env}"
: "${BUDGET_EMAIL:?set BUDGET_EMAIL in .env}"
if ! printf '%s' "$BUDGET_EMAIL" | grep -Eq '^[^@" ]+@[^@" ]+\.[^@" ]+$'; then
  echo "BUDGET_EMAIL does not look like an email address" >&2
  exit 2
fi

# A budget starts on the first day of a month; this month's.
start="$(date -u +%Y-%m-01)T00:00:00Z"

notification() {
  # $1 threshold percent, $2 Actual or Forecasted
  cat <<EOF
{
        "enabled": true,
        "operator": "GreaterThanOrEqualTo",
        "threshold": $1,
        "thresholdType": "$2",
        "contactEmails": ["$BUDGET_EMAIL"],
        "contactRoles": ["Owner"]
      }
EOF
}

body="$(cat <<EOF
{
  "properties": {
    "category": "Cost",
    "amount": $amount,
    "timeGrain": "Monthly",
    "timePeriod": { "startDate": "$start" },
    "filter": {
      "dimensions": {
        "name": "ResourceGroupName",
        "operator": "In",
        "values": [$RESOURCE_GROUPS]
      }
    },
    "notifications": {
      "actual50": $(notification 50 Actual),
      "actual90": $(notification 90 Actual),
      "actual100": $(notification 100 Actual),
      "forecasted100": $(notification 100 Forecasted)
    }
  }
}
EOF
)"

if $dry_run; then
  printf '%s\n' "$body"
  exit 0
fi

url="https://management.azure.com/subscriptions/$ARM_SUBSCRIPTION_ID/providers/Microsoft.Consumption/budgets/$NAME?api-version=$API_VERSION"
az rest --method put --url "$url" --body "$body" \
  --query '{name:name, amount:properties.amount, start:properties.timePeriod.startDate, alerts:keys(properties.notifications)}' \
  --output table
