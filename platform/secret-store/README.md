# platform/secret-store

The one `ClusterSecretStore` in each cluster, named `gonogo`. Every `ExternalSecret` names it. It reads the cloud's own store with External Secrets' own identity, made in `bootstrap/<cloud>` ([0012](../../docs/adr/0012-identity-and-secrets.md), [0059](../../docs/adr/0059-operator-identities-live-in-bootstrap.md)). No credentials are in it.

| | AWS | GCP | Azure | Local |
| --- | --- | --- | --- | --- |
| Store | Parameter Store in us-east-2 | Secret Manager in the project | The Key Vault of `bootstrap/azure` | A fake store holding one test value |
| Identity | The controller's, through EKS Pod Identity | The controller's, through Workload Identity for GKE | A token for the controller's service account, through AKS Workload Identity | None |
| Set by `deploy.sh` | Nothing | `gcp.projectID` | `azure.vaultUrl` | Nothing |

Only the namespaces in `values.yaml` may read through it: `external-secrets` and `kafka` for now. Values go in with [`scripts/set-secret.sh`](../../scripts/set-secret.sh), and [`scripts/secret-ping.sh`](../../scripts/secret-ping.sh) proves the path end to end.

`values-check.yaml` holds stand-ins for what `deploy.sh` sets, so that `scripts/check.sh` can render the chart for every cloud. It is never deployed.

First run on the local cluster, 2027-01-01: the store was ready, the ping read its value back, and an `ExternalSecret` in the namespace `default` was refused.
