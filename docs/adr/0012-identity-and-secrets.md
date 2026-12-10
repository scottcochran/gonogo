# 0012. Identity and secrets

- Status: Proposed
- Date: 2026-12-09

## Context

multi-cloud's rules for identity carry over ([0002](0002-follow-the-multi-cloud-structure.md)):

- Humans sign in through the browser. No long-lived keys.
- CI signs in through GitHub OIDC to read-only identities.
- Each workload has its own identity, with grants scoped to the specific secrets and buckets it uses.
- Secret values never enter OpenTofu state. `scripts/set-secret.sh` writes them straight to each cloud's store.

What changes is that workloads now run as Kubernetes pods, and some secrets are created inside the clusters (Strimzi certificates, CloudNativePG passwords) or copied between clouds (MM2 trust, [0007](0007-cross-cloud-connectivity.md)).

## Decision

**Pods get cloud identities through each cluster's workload identity.**

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Mechanism | EKS Pod Identity (association between a service account and an IAM role) | Workload Identity Federation for GKE (service account bound to a Google service account) | AKS Workload Identity (federated credential on a user-assigned managed identity) |
| Created in | `bootstrap/aws` (cluster add-on), `modules/aws` (roles and associations) | `bootstrap/gcp`, `modules/gcp` | `bootstrap/azure`, `modules/azure` |

**One identity per Kubernetes service account,** named `langchain-cloud-<namespace>-<service account>`:

| Service account | Needs |
| --- | --- |
| `agents/worker` | Model access ([0011](0011-model-access-claude-per-cloud.md)). Write to the evidence bucket ([0022](0022-source-access-cache-and-evidence.md)) and the download bucket ([0037](0037-downloads-and-offline-pack.md)) |
| `agents/api` | Read the map tile bucket ([0036](0036-maps-maplibre-and-pmtiles.md)) and the download bucket ([0037](0037-downloads-and-offline-pack.md)) |
| `agents/speech`, `agents/router` | Nothing beyond the cluster, unless their model and tile files are kept in object storage ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md), [0024](0024-geocoding-and-routes-on-open-data.md)) |
| `agents/agents-db` (CloudNativePG) | Write to its backup bucket ([0010](0010-agent-state-per-cloud-checkpointer.md)) |
| `external-secrets/external-secrets` | Read secrets under the project prefix |
| `kube-system/aws-load-balancer-controller` (AWS only) | The controller's documented policy |
| `kube-system/ebs-csi-controller-sa` (AWS only) | The EBS CSI driver's managed policy |

**Secrets reach pods through External Secrets Operator.** One `ClusterSecretStore` per cluster points at that cloud's store, with the same naming as multi-cloud's `set-secret.sh`:

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Store | Parameter Store SecureString | Secret Manager | Key Vault (RBAC) |
| Name | `/langchain-cloud/<scope>/<NAME>` | `langchain-cloud-<scope>-<NAME>` | `<scope>-<name-with-hyphens>` |

Each `ExternalSecret` names the secrets one workload needs, and the store identity is granted only the project prefix.

**Where each kind of secret lives.**

| Secret | Source of truth | Reaches pods through |
| --- | --- | --- |
| Kafka client certificates for local apps | Strimzi User Operator (`KafkaUser`) | The Kubernetes secret it creates, in the same namespace |
| MM2 trust and credentials for a remote cluster | The remote cluster's Strimzi; copied by `scripts/sync-mm2-certs.sh` | Cloud secret store, then External Secrets |
| Postgres credentials | CloudNativePG | The Kubernetes secret it creates |
| Anthropic API key (fallback only) | `scripts/set-secret.sh` | Cloud secret store, then External Secrets |
| Keys for sources that need one, and the contact address sent to sources ([0022](0022-source-access-cache-and-evidence.md)) | `scripts/set-secret.sh` | Cloud secret store, then External Secrets |
| The public TLS certificate and key ([0033](0033-public-entry-and-client-side-cloud-selection.md)) | cert-manager; saved to the cloud secret store so a rebuild can restore it | The Kubernetes secret cert-manager creates |

Strimzi and CloudNativePG secrets stay in the cluster that created them, except for the MM2 copies.

**End users have no identity.** The application is public and anonymous. A run is reached with the token issued when it was created ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)).

**CI.** As in multi-cloud's `bootstrap/<cloud>/ci.tf`: one read-only identity per cloud for `tofu plan`, with the subject pinned to the repository's numeric ids, and an explicit deny on reading secret values. CI gets no Kubernetes credentials.

**Kubernetes access for humans.** Each cloud's CLI writes a kube context after browser sign-in (`aws eks update-kubeconfig`, `gcloud container clusters get-credentials`, `az aks get-credentials`). Cluster admin is granted to the signed-in user by the cloud's access mapping (EKS access entries, GKE IAM, AKS Entra ID integration), not by static kubeconfig credentials.

## Consequences

- No cloud credentials in pods, images, Helm values or state.
- The same secret naming as multi-cloud, so its scripts adapt with a prefix change.
- External Secrets is one more operator per cluster, and the path from store to pod has one more step to debug.
- The Kubernetes secrets that External Secrets creates are only as protected as the cluster. Each cloud's cluster encrypts secrets at rest with its own key management.

## Decided against

- **Secrets Store CSI Driver** instead of External Secrets. It mounts secrets as files, but Strimzi and other operators expect Kubernetes secrets, which the CSI driver only creates as a side effect of a pod mounting them.
- **Writing secrets with OpenTofu.** Puts values in state. multi-cloud decided against it.
- **Node-level identities** (instance profiles, node service accounts) for workloads. Every pod on a node would share them.
- **Sealed Secrets in git.** Moves secrets into the repository; key rotation and per-cluster keys add work for no gain over the cloud stores.

## Open questions

- Whether CI should get a read-only Kubernetes identity to run `helm diff` on pull requests.

## References

- `../multi-cloud/bootstrap/*/ci.tf`, `../multi-cloud/scripts/set-secret.sh`
- [0007](0007-cross-cloud-connectivity.md), [0010](0010-agent-state-per-cloud-checkpointer.md), [0011](0011-model-access-claude-per-cloud.md), [0022](0022-source-access-cache-and-evidence.md), [0033](0033-public-entry-and-client-side-cloud-selection.md), [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)
