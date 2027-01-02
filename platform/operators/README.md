# platform/operators

Values for the upstream operators' charts, pinned in [`versions.yaml`](../versions.yaml) and installed by [`scripts/deploy.sh`](../../scripts/deploy.sh). No secrets, and nothing that names an account: `deploy.sh` adds those from `bootstrap/<cloud>`'s outputs.

| File | Chart | Where |
| --- | --- | --- |
| [`external-secrets.yaml`](external-secrets.yaml) | External Secrets | Every cluster, namespace `external-secrets` |
| [`aws-load-balancer-controller.yaml`](aws-load-balancer-controller.yaml) | AWS Load Balancer Controller | AWS only, namespace `kube-system` |

What `deploy.sh` sets from the outputs:

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| External Secrets | Nothing: the Pod Identity association ties its service account to its role | `iam.gke.io/gcp-service-account` on its service account | `azure.workload.identity/client-id` and `tenant-id` on its service account |
| Load Balancer Controller | `vpcId` | Not installed | Not installed |
| [`secret-store`](../secret-store) | Nothing | `gcp.projectID` | `azure.vaultUrl` |

Governed by [0012](../../docs/adr/0012-identity-and-secrets.md), [0013](../../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md) and [0059](../../docs/adr/0059-operator-identities-live-in-bootstrap.md).
