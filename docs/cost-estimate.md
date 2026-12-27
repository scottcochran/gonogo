# Cost estimate: phase 1

What the `bootstrap/<cloud>` layers cost to run, per hour and per month, and what a short build-and-teardown session costs. PLAN.md asks for this estimate before the first apply.

- Date: 2026-12-09
- Shape: as written in `bootstrap/`, with Kafka pools at 0 nodes unless a row says otherwise.
- Prices: on-demand list prices in us-east-2, us-east1 and eastus2, in US dollars. These are estimates, not quotes. Check them in each cloud's pricing calculator before relying on them.

## Per hour, Kafka pools at 0

| | AWS us-east-2 | GCP us-east1 | Azure eastus2 |
|---|---|---|---|
| Control plane | EKS: $0.10 | GKE regional: $0.10 | AKS Free tier: $0 |
| `system` pool | c7i-flex.large x1: $0.085 | n2-standard-2 x1: $0.10 | D2s_v7 x1: about $0.10 |
| `apps` pool | m7i-flex.large x2: $0.19 | n2-standard-2 x2: $0.19 | D2s_v7 x2: about $0.19 |
| NAT | NAT gateway: $0.045 | Cloud NAT, 3 VMs: about $0.005 | NAT gateway: $0.045 |
| Egress IP | Elastic IP: $0.005 | Reserved address: $0.005 | Standard public IP: $0.005 |
| Node disks | 3 x 40 GB gp3: about $0.01 | 3 x 50 GB pd-balanced: about $0.02 | 3 x 64 GB Premium SSD: about $0.04 |
| Registry, state, secrets | ECR, S3: about $0 | Artifact Registry, GCS: about $0 | ACR Basic: $0.17 a day; storage, Key Vault: about $0 |
| **Total per hour** | **about $0.44** | **about $0.42** | **about $0.39**, plus ACR's daily charge |

All three together: about **$1.25 an hour**.

On an Azure Free Trial the `apps` pool has 1 node, not 2 (see below), and Azure costs about $0.29 an hour.

Data through each NAT gateway adds about $0.045 per GB. The first build pulls 2 to 3 GB of images per cloud, about $0.10 each.

## Per month, left running

730 hours a month.

| | AWS | GCP | Azure | Total |
|---|---|---|---|---|
| Kafka pools at 0 (phase 1) | about $320 | about $305 | about $290 | about $915 |
| Kafka nodes added, 3 per cloud | m7i-flex.large x3: about $210 | n2-standard-2 x3: about $215 | D2s_v7 x3: about $210 | about $635 |
| **Phase 2 shape** | **about $530** | **about $520** | **about $500** | **about $1,550** |

Not included, because later phases add them:

- Kafka broker volumes (phase 2);
- the Kafka load balancers, one per broker plus a bootstrap per cloud (phase 3, ADR 0007);
- cross-cloud data transfer for MM2 (phase 3);
- model tokens on Bedrock, Vertex AI and Foundry (phase 5);
- logs and metrics beyond the defaults (phase 6).

## A build-and-teardown session

| Session | Estimate |
|---|---|
| All three clouds up for one hour | about $1.35 |
| A realistic session: about 1.5 to 2 hours of resources, counting create and destroy time, with some charges billing a partial hour as a full one | $2 to $4 |
| One cloud at a time: apply, check `kubectl get nodes`, destroy | $0.50 to $1 per cloud |

Phase 1 does not need all three clouds up at once; phase 3 does. Pay for the time each cloud is up, not for the overlap.

Creation takes about 10 to 15 minutes for EKS and 5 to 10 minutes each for GKE and AKS. Deletion takes as long. Start the teardown before the hour is up.

How billing counts time:

- EC2, GKE and Azure VMs bill per second, or per minute.
- The AWS and Azure NAT gateways and the EKS control plane bill a partial hour as a full hour. Treat each one as at least one hour.
- ACR Basic bills per day, so even a short session pays a day.

## AWS Free Plan

The AWS project is on the Free Plan (`aws freetier get-account-plan-state`). Its credits pay for the AWS part, and the plan ends when they run out or after six months.

The Free Plan launches only Free Tier-eligible instance types. In us-east-2 the ones big enough for EKS nodes are c7i-flex.large (2 vCPU, 4 GB) and m7i-flex.large (2 vCPU, 8 GB); t3.medium, t3.large and m7i.large are refused. EKS reports this as a node group stuck in CREATING, and the Auto Scaling activity shows the reason. List the eligible types with:

```sh
aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true
```

At about $0.44 an hour, the AWS part alone would use $100 of credits in about ten days. When the credits run out the plan ends and the account closes unless it is upgraded, so the budget alert ([Budgets](#budgets)) counts the spend the credits pay.

## Azure subscription

The Azure subscription started as a Free Trial and was upgraded to pay-as-you-go on 2026-12-09 (quota id `PayAsYouGo_2014-09-01`). The trial had two limits worth knowing if a new subscription starts on one:

- **4 vCPUs per region, in every VM family**, with no quota increases. Phase 1 fit only with the `apps` pool at 1 node and in-place upgrades (`-var apps_node_count=1 -var node_upgrade_max_unavailable=1`).
- **A spending limit**, which disables the subscription when the credit runs out.

Pay-as-you-go has no spending limit, so the budget alert ([Budgets](#budgets)) is the only warning that a cluster was left running. Its default quota in eastus2 is 10 vCPUs in the region and 10 in the Dsv7 family:

| Shape | vCPUs | During an upgrade | Fits in 10 |
|---|---|---|---|
| Phase 1 (system 1, apps 2) | 6 | 8 | Yes |
| Phase 2 (plus 3 Kafka nodes) | 12 | 14 | No: request 20 for "Total Regional vCPUs" and "Standard Dsv7 Family vCPUs" in eastus2. Granted on 2026-12-27: 30 regional, 20 for the family |

Not every size is offered to every subscription. eastus2 did not offer Standard_D2s_v5 to this one, so every pool uses Standard_D2s_v7, the same shape one generation newer. List what is offered with `az vm list-skus -l eastus2 --size Standard_D2s_v`.

## GCP capacity

GCP's limit on 2026-12-09 was capacity, not quota: us-east5 had no E2 or N2 machines to give, and GKE spent 35 minutes per attempt before failing the create. The GCP layer moved to us-east1 ([0015](adr/0015-gcp-in-us-east1.md)). GKE bills its control plane while it waits.

## Budgets

Each cloud has a `gonogo-monthly` budget, created by `scripts/set-budget.sh <cloud> <usd>`. They live outside OpenTofu, like the Azure resource group, so they survive teardown and keep counting across rebuilds. multi-cloud shares the accounts and has its own budgets, so each one counts only this project's spend, as far as the cloud allows:

| | AWS | GCP | Azure |
|---|---|---|---|
| Lives on | The account (the Budgets API answers only in us-east-1) | The billing account | The subscription |
| Counts | Services `Amazon Elastic Container Service for Kubernetes`, `Amazon Elastic Compute Cloud - Compute`, `EC2 - Other` (NAT gateway, EBS) and `Amazon Elastic Load Balancing`. The first three were checked against Cost Explorer on 2026-12-10; check the last once phase 3 creates a load balancer | This project, label `project=gonogo` | Resource groups `gonogo-sandbox` and `gonogo-sandbox-aks-nodes` |
| Misses | Public IPv4 addresses and ECR, which bill under services multi-cloud also uses | Costs with no label, such as Cloud NAT | Nothing this project creates |
| Why not a tag filter | The account is linked to an AWS-managed payer and cannot activate cost allocation tags | Labels need no activation | AKS does not tag what Kubernetes creates for it |
| Credits | Excluded, so the Free Plan's credits do not hide spend | Excluded | None |
| Alerts | 50%, 90% and 100% of actual spend; 100% of forecast | Same | Same |
| Sent to | `BUDGET_EMAIL` from `.env` | The billing account's administrators | `BUDGET_EMAIL` and subscription Owners |
| Amount | $25 a month, about 57 hours of phase 1; created on 2026-12-10 | $25, about 60 hours; created on 2026-12-10 | $25, about 64 hours; created on 2026-12-09 |

Budgets read cost data that lags usage by 8 to 24 hours, so an alert is a warning about yesterday, not a brake. Tear down at the end of every session regardless. Raise the amounts in phase 2 by running the script again with a new amount.

multi-cloud's own budgets, `multi-cloud-monthly` on AWS and Azure and `multi-cloud-sandbox monthly` on GCP, are $10 each. The AWS and Azure ones cover the whole account and subscription, and the GCP one the whole project, so this project's spend trips them as well.

## Teardown

| | AWS | GCP | Azure |
|---|---|---|---|
| Command | `tofu destroy` | `tofu destroy` | `az group delete -n gonogo-sandbox` |
| Blocks it | `prevent_destroy` on the state bucket and the Elastic IP | `prevent_destroy` on the state bucket and the reserved address | Nothing; deleting the group removes everything, including the AKS node group |
| Comes back after | Nothing | The WIF pool ID `gonogo-github` stays reserved for 30 days; a rebuild within that time fails | Key Vault stays soft-deleted for 7 days; the provider recovers it on the next apply |

For a short trial:

1. Keep state local. Skip `tofu init -migrate-state`, so that destroying the bucket does not destroy the state it holds.
2. Remove `prevent_destroy` from the egress IP before `tofu destroy`. No allowlist names it until phase 3.

Keeping the egress IPs between sessions keeps the addresses stable. Unattached, they cost about $3.65 a month each, about $11 for all three.
