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

At about $0.44 an hour, the AWS part alone would use $100 of credits in about ten days.

## Azure subscription

The Azure subscription started as a Free Trial and was upgraded to pay-as-you-go on 2026-12-09 (quota id `PayAsYouGo_2014-09-01`). The trial had two limits worth knowing if a new subscription starts on one:

- **4 vCPUs per region, in every VM family**, with no quota increases. Phase 1 fit only with the `apps` pool at 1 node and in-place upgrades (`-var apps_node_count=1 -var node_upgrade_max_unavailable=1`).
- **A spending limit**, which disables the subscription when the credit runs out.

Pay-as-you-go has no spending limit, so a budget alert is the only warning that a cluster was left running. `scripts/azure-budget.sh <usd>` creates `langchain-cloud-monthly`:

| Setting | Value | Why |
|---|---|---|
| Scope | The subscription, filtered to `langchain-cloud-sandbox` and `langchain-cloud-sandbox-aks-nodes` | Counts the cluster's VMs and disks, which AKS puts in its own group; leaves out multi-cloud |
| Lives | Outside OpenTofu, like the resource group | Survives `tofu destroy` and `az group delete`; keeps counting across rebuilds |
| Alerts | 50%, 90% and 100% of actual spend; 100% of forecast | The forecast alert fires before the money is spent |
| Sent to | `BUDGET_EMAIL` from `.env`, and subscription Owners | Azure requires an address at subscription scope; the address stays out of git |

Created on 2026-12-09 at $25 a month. Azure evaluates budgets from cost data that lags usage by 8 to 24 hours, so an alert is a warning about yesterday, not a brake. At about $0.39 an hour, $25 is about 64 hours of phase 1. The subscription also holds multi-cloud's `multi-cloud-monthly`, $10 across the whole subscription, which this project's spend trips as well.

Its default quota in eastus2 is 10 vCPUs in the region and 10 in the Dsv7 family:

| Shape | vCPUs | During an upgrade | Fits in 10 |
|---|---|---|---|
| Phase 1 (system 1, apps 2) | 6 | 8 | Yes |
| Phase 2 (plus 3 Kafka nodes) | 12 | 14 | No: request 20 for "Total Regional vCPUs" and "Standard Dsv7 Family vCPUs" in eastus2 |

Not every size is offered to every subscription. eastus2 did not offer Standard_D2s_v5 to this one, so every pool uses Standard_D2s_v7, the same shape one generation newer. List what is offered with `az vm list-skus -l eastus2 --size Standard_D2s_v`.

## GCP capacity

GCP's limit on 2026-12-09 was capacity, not quota: us-east5 had no E2 or N2 machines to give, and GKE spent 35 minutes per attempt before failing the create. The GCP layer moved to us-east1 ([0015](adr/0015-gcp-in-us-east1.md)). GKE bills its control plane while it waits.

## Teardown

| | AWS | GCP | Azure |
|---|---|---|---|
| Command | `tofu destroy` | `tofu destroy` | `az group delete -n langchain-cloud-sandbox` |
| Blocks it | `prevent_destroy` on the state bucket and the Elastic IP | `prevent_destroy` on the state bucket and the reserved address | Nothing; deleting the group removes everything, including the AKS node group |
| Comes back after | Nothing | The WIF pool ID `langchain-cloud-github` stays reserved for 30 days; a rebuild within that time fails | Key Vault stays soft-deleted for 7 days; the provider recovers it on the next apply |

For a short trial:

1. Keep state local. Skip `tofu init -migrate-state`, so that destroying the bucket does not destroy the state it holds.
2. Remove `prevent_destroy` from the egress IP before `tofu destroy`. No allowlist names it until phase 3.

Keeping the egress IPs between sessions keeps the addresses stable. Unattached, they cost about $3.65 a month each, about $11 for all three.
