# bootstrap

One root per cloud (`aws/`, `gcp/`, `azure/`) for the foundations that change rarely. Applied by hand, once, then on change. Built in phase 1.

Each root creates:

- the state store, migrated into after the first apply, with `prevent_destroy`;
- the image registry;
- the network, with nodes on private addresses and one fixed egress IP (NAT gateway with an Elastic IP, Cloud NAT with a reserved address, NAT Gateway with a static IP);
- the Kubernetes cluster with `system`, `kafka` and `apps` node pools across three zones;
- the cluster's workload identity mechanism;
- the read-only identity CI plans with.

Outputs include the egress IP, which the other two clouds' Kafka allowlists need.

Governed by [0002](../docs/adr/0002-follow-the-multi-cloud-structure.md), [0003](../docs/adr/0003-run-on-managed-kubernetes-in-each-cloud.md), [0015](../docs/adr/0015-gcp-in-us-east1.md), [0007](../docs/adr/0007-cross-cloud-connectivity.md) and [0012](../docs/adr/0012-identity-and-secrets.md). Pattern: `../multi-cloud/bootstrap/`.

## What each root creates

| | AWS | GCP | Azure |
|---|---|---|---|
| Region | us-east-2 | us-east1 ([0015](../docs/adr/0015-gcp-in-us-east1.md)) | eastus2, from the resource group |
| State | S3 bucket, lock file in the bucket | GCS bucket `<project>-gonogo-tofu-state` | Storage account, keys disabled |
| Registry | ECR `gonogo` | Artifact Registry `gonogo` | ACR Basic |
| Network | VPC 10.30.0.0/16, private subnets in 3 zones | VPC subnet 10.40.0.0/20, pods 10.44.0.0/14 | VNet 10.50.0.0/16, pods on overlay 192.168.0.0/16 |
| Egress IP | NAT gateway with an Elastic IP | Cloud NAT with a reserved address | NAT gateway with a static public IP |
| Cluster | EKS, access entries | GKE Standard, regional, private nodes | AKS Free tier, Entra ID with Azure RBAC |
| Kubernetes | 1.36; AWS patches the control plane; node AMIs and minor upgrades by hand; standard support only | 1.36; patches from the REGULAR channel in a daily 07:00 UTC window, minor upgrades blocked until end of support | 1.36; patches from the `patch` upgrade channel |
| `system` pool | c7i-flex.large x1 | n2-standard-2 x1 | D2s_v7 x1, critical add-ons only |
| `apps` pool | m7i-flex.large x2 | n2-standard-2 x2 | D2s_v7 x2 (x1 on an Azure Free Trial) |
| `kafka` pool | m7i-flex.large, one group per zone | n2-standard-2, one pool over 3 zones | D2s_v7, one pool per zone |
| Pod identity | EKS Pod Identity | Workload Identity Federation for GKE | AKS Workload Identity |
| CI identity | IAM role, ReadOnlyAccess without secret reads | Service account, Viewer | Managed identity, Reader |
| Operator identities ([0059](../docs/adr/0059-operator-identities-live-in-bootstrap.md)) | IAM roles through Pod Identity: External Secrets reads `/gonogo/*` in Parameter Store; the Load Balancer Controller's published policy | Service account for External Secrets, reads `gonogo-*` in Secret Manager | Managed identity for External Secrets, Key Vault Secrets User |

The node types follow what each account could actually launch on 2026-12-09:

- AWS: Free Tier-eligible types, because the AWS project is on the Free Plan ([cost estimate](../docs/cost-estimate.md#aws-free-plan)).
- GCP: N2, because us-east5 had no E2 capacity; whether to return to E2 in us-east1 is open in [0015](../docs/adr/0015-gcp-in-us-east1.md).
- Azure: D2s_v7, because eastus2 does not offer D2s_v5 to this subscription ([cost estimate](../docs/cost-estimate.md#azure-subscription)).

All three run the same Kubernetes minor version (`kubernetes_version`). To upgrade, raise it one minor at a time, AWS first ([0003](../docs/adr/0003-run-on-managed-kubernetes-in-each-cloud.md)). Kafka pools have 0 nodes until phase 2 sets `kafka_nodes_per_zone = 1`. Every pool carries the label `gonogo/pool`; Kafka pools carry the taint `dedicated=kafka:NoSchedule`.

## Apply

One cloud at a time, each command in `bootstrap/<cloud>`. Each root's first apply runs on local state, because the bucket it would use does not exist yet. An override file (ignored by git) swaps the backend for that one apply; then the state moves into the bucket.

```sh
cd bootstrap/<cloud>
printf 'terraform {\n  backend "local" {}\n}\n' > backend_override.tf
tofu init
tofu plan -out tfplan
tofu apply tfplan
cp backend.hcl.example backend.hcl
rm backend_override.tf
tofu init -backend-config=backend.hcl -migrate-state
tofu plan
eval "$(tofu output -raw kubeconfig_command)"
kubectl get nodes
```

| | AWS | GCP | Azure |
|---|---|---|---|
| Before | `aws login --profile multi-cloud` | `gcloud auth login` and `gcloud auth application-default login`; `export GOOGLE_PROJECT=<project id>`, which `.env` sets | `az login`; `az group create --name gonogo-sandbox --location eastus2 --tags project=gonogo managed-by=hand layer=bootstrap`; `export ARM_SUBSCRIPTION_ID="$(az account show --query id -o tsv)"` |
| kubectl needs | AWS CLI | `gcloud components install gke-gcloud-auth-plugin`, with the SDK's `bin` on `PATH`: `source "$(brew --prefix)/share/google-cloud-sdk/path.zsh.inc"` | `brew install Azure/kubelogin/kubelogin` |

On an Azure Free Trial (4 vCPUs per region), plan and apply with `-var apps_node_count=1 -var node_upgrade_max_unavailable=1`. Upgrades of the system pool need a fifth vCPU and fail on the trial.

`eval` is needed because the GCP and Azure commands are two commands joined by `&&`, which `$(...)` alone passes to the first as arguments. Commands pasted into zsh do not treat `#` as a comment unless `setopt interactivecomments` is on, so keep comments out of pasted lines.

Fill in `backend.hcl` from `tofu output state_bucket` before removing the override file. Once it is gone, `tofu output` looks for the state in the bucket, where it is not yet, and prints nothing. The last plan should show no changes.

In phase 2 and later, plan and apply with `-var kafka_nodes_per_zone=1`, every time: a plan without it removes the Kafka nodes.

The egress IPs have `prevent_destroy`: the other clouds' allowlists name them. To tear a cloud down, remove that line first.

## Tear down and rebuild

| | AWS | GCP | Azure |
|---|---|---|---|
| Before `tofu destroy` | Set `prevent_destroy = false` on the state bucket and the Elastic IP | Set `prevent_destroy = false` on the state bucket and the egress address. Keep the Workload Identity pool: `tofu state rm google_iam_workload_identity_pool_provider.github google_iam_workload_identity_pool.github`, because a deleted pool's ID stays reserved for 30 days | Set `prevent_destroy = false` on the state account and the public IP. Use `tofu destroy`, not only `az group delete`: the custom role `gonogo-ci-plan-refresh` lives at subscription level and survives the group |
| After | Nothing left but the budget | APIs stay enabled (`disable_on_destroy = false`); the pool and the budget stay | `az group delete -n gonogo-sandbox` removes the empty group. Key Vault stays soft-deleted for 7 days; the next apply recovers it. The budget stays |
| Rebuild | Apply as above | Import the kept pool first: `tofu import google_iam_workload_identity_pool.github projects/<project>/locations/global/workloadIdentityPools/gonogo-github` and `tofu import google_iam_workload_identity_pool_provider.github projects/<project>/locations/global/workloadIdentityPools/gonogo-github/providers/github` | Apply as above |

The state lives in the bucket that `tofu destroy` deletes, and the bucket is versioned, so it cannot be deleted while it holds any version. Move the state back first, check it arrived, then empty the bucket:

```sh
cd bootstrap/<cloud>
printf 'terraform {\n  backend "local" {}\n}\n' > backend_override.tf
tofu init -migrate-state
tofu output state_bucket
```

`init` copies the state from the bucket to local. `output` must print the bucket's name; stop if it does not, because the next step deletes every copy in the bucket.

Then empty the bucket, every version, and destroy:

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Empty | `B="$(tofu output -raw state_bucket)"`, then `aws s3api delete-objects --bucket "$B" --delete "$(aws s3api list-object-versions --bucket "$B" --query '{Objects: [Versions, DeleteMarkers][][].{Key: Key, VersionId: VersionId}}' --output json)"` | First keep the pool: `tofu state rm google_iam_workload_identity_pool_provider.github google_iam_workload_identity_pool.github`. Then `gcloud storage rm --all-versions "gs://<bucket>/**"` | Nothing: deleting the storage account deletes every version in it |
| Destroy | `tofu destroy -var kafka_nodes_per_zone=1`: 50 resources | The same: 28 resources | The same: 30 resources |
| Then | `git checkout main.tf network.tf` | `git checkout main.tf network.tf` | `git checkout main.tf network.tf`; the resource group stays for the next build, or `az group delete --name gonogo-sandbox --yes` |

The override file and the empty local state stay, ready for the next build. Before any of this, delete Kafka's disks ([platform/kafka](../platform/kafka/README.md#tearing-down)): the cluster made them, not OpenTofu, so `tofu destroy` would leave them, billed.

Turn `prevent_destroy` back on before committing.

Each cloud's `gonogo-monthly` budget is outside OpenTofu and stays through teardown ([cost estimate](../docs/cost-estimate.md#budgets)).

### Left from before the rename

The project was named `langchain-cloud` when phase 1 was applied and torn down ([0042](../docs/adr/0042-the-project-is-named-gonogo.md)). What was kept through that teardown still has the old name. Remove it by hand; the first apply under the new name imports nothing.

| | AWS | GCP | Azure |
|---|---|---|---|
| Left | Budget `langchain-cloud-monthly` | Budget `langchain-cloud-monthly`; Workload Identity pool `langchain-cloud-github` | Budget `langchain-cloud-monthly`; resource group `langchain-cloud-sandbox`, if it was not deleted |
| Then | `scripts/set-budget.sh aws <usd>` | `scripts/set-budget.sh gcp <usd>`. The pool `gonogo-github` was made on 2026-12-27 and kept through that teardown, so every rebuild from then on imports it first, as the Rebuild row says | `scripts/set-budget.sh azure <usd>`; `az group create -n gonogo-sandbox -l eastus2` |

## When nodes do not start

| | Symptom | Where the reason is |
|---|---|---|
| AWS | Node group stuck in `CREATING`, Auto Scaling group with 0 instances | `aws autoscaling describe-scaling-activities --auto-scaling-group-name <asg>` |
| GCP | Cluster or node pool stuck in `PROVISIONING` | `gcloud compute instance-groups managed list-errors <group> --zone <zone>`; `ZONE_RESOURCE_POOL_EXHAUSTED` is a stockout. GKE fails the create after about 35 minutes and refuses deletion until then |
| Azure | Apply fails on quota | `az vm list-usage -l eastus2`; `az vm list-skus -l eastus2 --size <size>` for sizes not offered |

## CI

`.github/workflows/plan.yml` plans each bootstrap layer on pull requests that change `bootstrap/`, `modules/` or `stacks/`, signed in as that cloud's read-only identity (`ci.tf`). It never applies. A cloud is planned once its state is in its bucket and these repository variables are set; until then its job is skipped with a note.

| Variable | AWS | GCP | Azure |
|---|---|---|---|
| Identity | `AWS_PLAN_ROLE_ARN` = output `ci_plan_role_arn` | `GCP_WORKLOAD_IDENTITY_PROVIDER` = output `ci_workload_identity_provider`; `GCP_PLAN_SERVICE_ACCOUNT` = output `ci_plan_service_account` | `AZURE_PLAN_CLIENT_ID` = output `ci_plan_client_id`; `AZURE_TENANT_ID`; `AZURE_SUBSCRIPTION_ID` |
| State | `AWS_STATE_BUCKET` = output `state_bucket`; `AWS_REGION` = `us-east-2` | `GCP_STATE_BUCKET` = output `state_bucket`; `GCP_PROJECT_ID` | `AZURE_STATE_STORAGE_ACCOUNT` = output `state_storage_account`; `AZURE_RESOURCE_GROUP` = `gonogo-sandbox` |

Set them with `gh variable set <NAME> --body "<value>"`. They name accounts but grant nothing, so they are variables, not secrets.

GitHub must present the repository's immutable IDs in its tokens (`repo:<owner>@<id>/<name>@<id>:...`), which is what the identities trust. Check with `gh api repos/<owner>/gonogo/actions/oidc/customization/sub`: `use_immutable_subject` must be `true`.
