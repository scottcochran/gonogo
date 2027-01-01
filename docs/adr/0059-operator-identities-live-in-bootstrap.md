# 0059. The platform operators' identities live in bootstrap

- Status: Accepted
- Date: 2027-01-01

## Context

[0012](0012-identity-and-secrets.md) gives each Kubernetes service account one cloud identity, and says the roles and their bindings are made in `modules/<cloud>`, called from `stacks/<cloud>`. Neither exists yet ([0002](0002-follow-the-multi-cloud-structure.md)).

Phase 3 needs two operators' identities: External Secrets in every cloud, and the AWS Load Balancer Controller in AWS. They serve the cluster, not the application, and exist exactly as long as it does. The EBS CSI driver's identity, of the same kind, is already in `bootstrap/aws`, beside its add-on.

## Decision

The identities of the platform's operators are made in `bootstrap/<cloud>/operators.tf`, with the cluster.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| External Secrets | IAM role through Pod Identity: reads `/gonogo/*` in Parameter Store | Google service account through Workload Identity: reads `gonogo-*` in Secret Manager | Managed identity with a federated credential: reads the project's Key Vault |
| AWS Load Balancer Controller | IAM role through Pod Identity, with the policy its release publishes | Not needed: GKE makes its own load balancers | Not needed: AKS makes its own |
| EBS CSI driver | Unchanged, in `eks.tf` | | |

The application's identities (the rows of 0012 under `agents/`) stay in `modules/<cloud>`, as 0012 says, when phase 4 makes them.

## Consequences

- An operator's identity is made and torn down with the cluster it serves, in one apply.
- Phase 3 needs no `stacks/` layer.
- `bootstrap/<cloud>` grows by one file, and its apply grants a few more permissions.

## Decided against

- **Making `stacks/<cloud>` now for two identities.** A second state, a second apply and a second teardown in every session, for identities with the cluster's lifetime.

## References

- [0002](0002-follow-the-multi-cloud-structure.md), [0012](0012-identity-and-secrets.md), [0013](0013-delivery-one-image-one-chart-manual-helm.md)
