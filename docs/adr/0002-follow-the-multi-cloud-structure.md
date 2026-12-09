# 0002. Follow the multi-cloud structure

- Status: Accepted. The GCP Region in "Accounts and Regions" is superseded by [0015](0015-gcp-in-us-east1.md).
- Date: 2026-12-09

## Context

`../multi-cloud` already deploys containers to the same three clouds with OpenTofu. Its structure has held up across three providers and five phases:

- **`bootstrap/<cloud>`** creates the foundations that change rarely: state storage, registry, networking, the secret store, and the read-only identity CI plans with.
- **`modules/<cloud>`** implements one fixed interface per cloud.
- **`stacks/<cloud>`** is a thin root that reads the bootstrap outputs and calls the module.
- **State** lives in each cloud's own object storage, behind that cloud's credentials.
- **CI** runs checks and a read-only plan per cloud, signed in through GitHub OIDC. Applies are manual.

This project needs the same three clouds, the same accounts, and a similar separation between foundations and what runs on them. What runs on them is different: Kubernetes clusters, Kafka and an agent application instead of serverless containers ([0003](0003-run-on-managed-kubernetes-in-each-cloud.md)).

## Decision

Copy the structure. Do not copy the workload spec.

| Carried over | How |
| --- | --- |
| IaC tool | OpenTofu, `required_version = ">= 1.10"`, provider pins `aws ~> 6.0`, `google ~> 7.0`, `azurerm ~> 4.0`, lockfiles committed |
| Layers | `bootstrap/<cloud>`, `modules/<cloud>`, `stacks/<cloud>`, one root and one state per cloud |
| State | S3 with `use_lockfile = true`; GCS; `azurerm` with `storage_use_azuread = true`. The state store has `prevent_destroy`. Bucket names come from a gitignored `backend.hcl`, with a committed `backend.hcl.example` |
| Accounts and Regions | The same AWS project, GCP project and Azure subscription as multi-cloud. AWS `us-east-2`, GCP `us-east5`, Azure the location of its resource group |
| Naming | Every resource prefixed `langchain-cloud`, so it cannot collide with multi-cloud's `multi-cloud` prefix. Tags or labels `project`, `managed-by = "opentofu"`, `layer` |
| CI | `check.yml` (format, validate, test, schema, shellcheck) and `plan.yml` (matrix over the three clouds, OIDC into read-only identities). No apply from CI |
| Human access | Browser SSO only. Credentials selected through `.env`, loaded by direnv |
| Scripts | `scripts/check.sh` as the one entry point for checks. Bash 3.2 compatible |

| Not carried over | Why |
| --- | --- |
| `workloads/*.yaml` and `modules/spec` | The app is deployed by a Helm chart ([0013](0013-delivery-one-image-one-chart-manual-helm.md)), not by OpenTofu. The equivalent single source of truth here is the topic spec ([0005](0005-topic-classes-local-and-shared.md)) |
| Serverless modules (ECS, Cloud Run, Container Apps) | Replaced by Kubernetes ([0003](0003-run-on-managed-kubernetes-in-each-cloud.md)) |
| AWS public-subnet, no-NAT VPC | Kafka mirroring needs a fixed egress address ([0007](0007-cross-cloud-connectivity.md)) |

The `modules/<cloud>` interface becomes "add-ons for one cluster": the inputs are the bootstrap outputs, and the outputs are the same in every cloud (cluster name, kube context command, egress IP, registry, workload identity bindings). The exact interface is fixed in phase 1.

## Consequences

- Anyone who has worked in multi-cloud can find their way here.
- Credentials and blast radius stay per cloud. A broken AWS apply does not block GCP or Azure.
- The two projects share accounts, so their costs appear on the same bills. Tags and labels separate them; the inventory script must filter by prefix.
- OpenTofu stops at the cluster. Everything inside the cluster is applied by Helm, so a full deploy is two steps per cloud.

## Decided against

- **Separate accounts for this project.** Cleaner isolation, but three more sign-ups, billing setups and budget alerts for a sandbox. Revisit if the two projects' costs need separate invoices.
- **One root for all three clouds.** One plan would need credentials for every cloud at once, and a failure in one would block the rest. multi-cloud decided against it for the same reason.
- **Pulumi or CDKTF.** multi-cloud chose OpenTofu and kept Pulumi as the alternative. Nothing here needs real programming logic in the infrastructure layer.

## Open questions

- Whether to factor the shared parts (state bootstrap, CI identities, scripts) into a module both repositories use, or keep copying. Copy for now.

## References

- `../multi-cloud/README.md`, section "Layout"
- `../multi-cloud/PLAN.md`, sections "Design decisions" and "Linting and checking the configs"
- `../multi-cloud/docs/adding-a-provider.md`
