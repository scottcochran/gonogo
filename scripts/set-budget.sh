#!/usr/bin/env bash
#
# set-budget.sh: create or update the langchain-cloud-monthly budget in one
# cloud. A budget alert is the only warning that a cluster was left running:
# Azure pay-as-you-go has no spending limit, and the AWS Free Plan account
# closes when its credits run out (docs/cost-estimate.md).
#
# Each budget lives outside OpenTofu, like the Azure resource group: it
# survives teardown and keeps counting across rebuilds. Each counts only this
# project's spend, as far as the cloud allows, because ../multi-cloud shares
# the accounts and has its own budgets:
#
#   aws    Account-wide, filtered to EKS, EC2, EC2 - Other (NAT gateway, EBS)
#          and Elastic Load Balancing. This account is linked to an AWS-managed
#          payer, so it cannot activate cost allocation tags for a tag filter.
#          Credits are excluded, so spend the Free Plan's credits pay still
#          counts. The Budgets API is global and answers only in us-east-1.
#   gcp    The billing account, filtered to this project and the label
#          project=langchain-cloud. Credits are excluded. Alerts go to the
#          billing account's administrators.
#   azure  The subscription, filtered to this project's two resource groups.
#          Created through the REST API because `az consumption budget create`
#          cannot attach notifications (same as ../multi-cloud).
#
# Every budget alerts at 50%, 90% and 100% of actual spend and 100% of the
# forecast. Run again with a new amount to change it; the filters and alerts
# are set when the budget is created.
#
# Usage:
#   scripts/set-budget.sh [--dry-run] <aws|gcp|azure> <monthly amount in USD>
#
# Needs from .env: BUDGET_EMAIL for aws and azure, GOOGLE_PROJECT for gcp,
# ARM_SUBSCRIPTION_ID for azure. --dry-run prints what would be sent.
#
# Remove a budget with:
#   aws budgets delete-budget --region us-east-1 --account-id <id> --budget-name langchain-cloud-monthly
#   gcloud billing budgets delete <budget name from `gcloud billing budgets list`>
#   az consumption budget delete --budget-name langchain-cloud-monthly

set -euo pipefail

NAME="langchain-cloud-monthly"
LABEL="project=langchain-cloud"
AWS_SERVICES='"Amazon Elastic Container Service for Kubernetes", "Amazon Elastic Compute Cloud - Compute", "EC2 - Other", "Amazon Elastic Load Balancing"'
AZURE_RESOURCE_GROUPS='"langchain-cloud-sandbox", "langchain-cloud-sandbox-aks-nodes"'
AZURE_API_VERSION="2023-05-01"

usage() {
  echo "usage: $0 [--dry-run] <aws|gcp|azure> <monthly amount in USD>" >&2
  exit 2
}

dry_run=false
if [ "${1:-}" = "--dry-run" ]; then
  dry_run=true
  shift
fi

cloud="${1:-}"
amount="${2:-}"
case "$cloud" in aws | gcp | azure) ;; *) usage ;; esac
if ! printf '%s' "$amount" | grep -Eq '^[0-9]+(\.[0-9]{1,2})?$'; then
  usage
fi

require_email() {
  : "${BUDGET_EMAIL:?set BUDGET_EMAIL in .env}"
  if ! printf '%s' "$BUDGET_EMAIL" | grep -Eq '^[^@" ]+@[^@" ]+\.[^@" ]+$'; then
    echo "BUDGET_EMAIL does not look like an email address" >&2
    exit 2
  fi
}

aws_budget() {
  require_email

  local budget notifications account rule
  budget="$(
    cat <<EOF
{
  "BudgetName": "$NAME",
  "BudgetLimit": { "Amount": "$amount", "Unit": "USD" },
  "TimeUnit": "MONTHLY",
  "BudgetType": "COST",
  "CostFilters": { "Service": [$AWS_SERVICES] },
  "CostTypes": { "IncludeCredit": false, "IncludeRefund": false }
}
EOF
  )"

  notifications="["
  for rule in ACTUAL:50 ACTUAL:90 ACTUAL:100 FORECASTED:100; do
    [ "$notifications" = "[" ] || notifications="$notifications,"
    notifications="$notifications
  {
    \"Notification\": { \"NotificationType\": \"${rule%%:*}\", \"ComparisonOperator\": \"GREATER_THAN\", \"Threshold\": ${rule##*:}, \"ThresholdType\": \"PERCENTAGE\" },
    \"Subscribers\": [{ \"SubscriptionType\": \"EMAIL\", \"Address\": \"$BUDGET_EMAIL\" }]
  }"
  done
  notifications="$notifications
]"

  if $dry_run; then
    printf '%s\n%s\n' "$budget" "$notifications"
    return
  fi

  local found
  account="$(aws sts get-caller-identity --query Account --output text)"
  # Create only when AWS says the budget does not exist; stop on any other
  # error, such as an expired sign-in.
  if found="$(aws budgets describe-budget --region us-east-1 \
    --account-id "$account" --budget-name "$NAME" 2>&1)"; then
    aws budgets update-budget --region us-east-1 --account-id "$account" \
      --new-budget "$budget"
  elif printf '%s' "$found" | grep -q NotFoundException; then
    aws budgets create-budget --region us-east-1 --account-id "$account" \
      --budget "$budget" --notifications-with-subscribers "$notifications"
  else
    printf '%s\n' "$found" >&2
    exit 1
  fi
  aws budgets describe-budget --region us-east-1 --account-id "$account" \
    --budget-name "$NAME" \
    --query 'Budget.{name:BudgetName, amount:BudgetLimit.Amount, credits:CostTypes.IncludeCredit}' \
    --output table
}

gcp_budget() {
  : "${GOOGLE_PROJECT:?set GOOGLE_PROJECT in .env}"

  local account existing
  account="$(gcloud billing projects describe "$GOOGLE_PROJECT" \
    --format='value(billingAccountName)')"
  account="${account#billingAccounts/}"
  if [ -z "$account" ]; then
    echo "$GOOGLE_PROJECT has no billing account" >&2
    exit 1
  fi

  existing="$(gcloud billing budgets list --billing-account="$account" \
    --filter="displayName=$NAME" --format='value(name)')"

  local create=(gcloud billing budgets create
    --billing-account="$account"
    --display-name="$NAME"
    --budget-amount="${amount}USD"
    --calendar-period=month
    --filter-projects="projects/$GOOGLE_PROJECT"
    --filter-labels="$LABEL"
    --credit-types-treatment=exclude-all-credits
    --threshold-rule=percent=0.5
    --threshold-rule=percent=0.9
    --threshold-rule=percent=1.0
    "--threshold-rule=percent=1.0,basis=forecasted-spend")
  local update=(gcloud billing budgets update "$existing"
    --billing-account="$account"
    --budget-amount="${amount}USD")

  if [ -n "$existing" ]; then
    if $dry_run; then echo "${update[*]}"; return; fi
    "${update[@]}" >/dev/null
  else
    if $dry_run; then echo "${create[*]}"; return; fi
    "${create[@]}" >/dev/null
  fi
  gcloud billing budgets list --billing-account="$account" \
    --filter="displayName=$NAME" \
    --format='table(displayName, amount.specifiedAmount.units:label=AMOUNT, budgetFilter.creditTypesTreatment:label=CREDITS)'
}

azure_budget() {
  : "${ARM_SUBSCRIPTION_ID:?set ARM_SUBSCRIPTION_ID in .env}"
  require_email

  # A budget starts on the first day of a month; this month's.
  local start body url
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

  body="$(
    cat <<EOF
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
        "values": [$AZURE_RESOURCE_GROUPS]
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
    return
  fi

  url="https://management.azure.com/subscriptions/$ARM_SUBSCRIPTION_ID/providers/Microsoft.Consumption/budgets/$NAME?api-version=$AZURE_API_VERSION"
  az rest --method put --url "$url" --body "$body" \
    --query '{name:name, amount:properties.amount, start:properties.timePeriod.startDate}' \
    --output table
}

"${cloud}_budget"
