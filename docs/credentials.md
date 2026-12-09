# Credentials and sign-in

How people, OpenTofu, kubectl, CI and workloads authenticate to each cloud, and where credentials live. No long-lived key exists anywhere in this project. Every credential is short-lived and issued by a sign-in or a federation.

Governed by [0012](adr/0012-identity-and-secrets.md). The rules in [CLAUDE.md](../CLAUDE.md) apply.

## People

Each cloud's CLI signs you in through a browser and caches short-lived tokens on your machine. OpenTofu and kubectl read those tokens through each cloud's standard credential chain. `.env` selects which identity, project and subscription to use.

| | AWS | GCP | Azure |
|---|---|---|---|
| Sign in | `aws login --profile multi-cloud` | `gcloud auth login` and `gcloud auth application-default login` | `az login` |
| Cached where | The AWS CLI's login cache: temporary credentials for the role the new AWS experience manages | Application-default credentials and gcloud user credentials under `~/.config/gcloud` | Azure CLI tokens under `~/.azure` |
| Selected by (`.env`) | `AWS_PROFILE`, `AWS_REGION` | `CLOUDSDK_ACTIVE_CONFIG_NAME`, `GOOGLE_PROJECT` | `ARM_SUBSCRIPTION_ID` |
| OpenTofu uses | The AWS SDK chain, reading the profile | Application-default credentials | The Azure CLI sign-in; state storage through Entra ID, never account keys |
| Long-lived keys | None | None | None |

Copy `.env.example` to `.env` and fill it in. direnv loads it through `.envrc` when you enter the folder. `.env` is ignored by git.

Sessions expire. An apply that outlives its session fails partway. The state keeps what was created; sign in again, then plan and apply to finish.

## kubectl

The kubeconfig holds no secret. It holds the server address, the cluster's public CA certificate, and a command that kubectl runs to fetch a fresh token from the cloud CLI.

| | AWS | GCP | Azure |
|---|---|---|---|
| Add the cluster | `kubeconfig_command` output of `bootstrap/aws` | `kubeconfig_command` output of `bootstrap/gcp` | `kubeconfig_command` output of `bootstrap/azure` |
| Token command | `aws eks get-token` | `gke-gcloud-auth-plugin` (`gcloud components install gke-gcloud-auth-plugin`) | `kubelogin` with the Azure CLI (`brew install Azure/kubelogin/kubelogin`) |
| Cluster admin comes from | An EKS access entry for the IAM role that created the cluster | IAM rights on the GCP project | The Azure Kubernetes Service RBAC Cluster Admin role on the cluster |
| Static admin credential | None (access entries, no aws-auth ConfigMap) | None | None (local accounts disabled) |

On AWS, cluster admin goes to the role that created the cluster, not to one person's session. Anyone who can assume that role is cluster admin. For narrower access, give each person an access entry and set `bootstrap_cluster_creator_admin_permissions = false`.

Kubeconfig files are ignored by git (`kubeconfig*`).

## CI

GitHub Actions exchanges its own short-lived OIDC token for a read-only identity in each cloud. No cloud secret is stored in GitHub. Trust is limited to this repository's pull requests and its main branch, and checked against the numeric owner and repository IDs, so a renamed or re-created repository cannot inherit it.

| | AWS | GCP | Azure |
|---|---|---|---|
| Identity | IAM role `langchain-cloud-ci-plan` | Service account `langchain-cloud-ci-plan` | Managed identity `langchain-cloud-ci-plan` |
| Federation | GitHub OIDC provider, shared with multi-cloud (one per account) | Workload Identity pool `langchain-cloud-github` | Federated identity credentials |
| Cloud access | ReadOnlyAccess, with reads of SSM parameters and Secrets Manager values denied | Viewer, Security Reviewer, read on the state bucket | Reader, Storage Blob Data Reader on state, the cluster user credential |
| Cluster access | EKS view policy | Viewer (Kubernetes objects except Secrets) | Azure Kubernetes Service RBAC Reader |

CI plans; it never applies. Applies are made by hand, one cloud at a time.

## Workloads

Pods get cloud credentials from the cluster's workload identity mechanism, scoped to one Kubernetes service account each. No pod receives a cloud key.

| | AWS | GCP | Azure |
|---|---|---|---|
| Mechanism | EKS Pod Identity | Workload Identity Federation for GKE | AKS Workload Identity |
| Node metadata | IMDSv2 only, hop limit 1: pods cannot reach the node's role | GKE metadata server: pods never see the node's service account | Pods use federated tokens from the cluster's OIDC issuer |
| First user | EBS CSI driver (phase 1) | | |

Secret values, such as an Anthropic API key used as a fallback, are set with `scripts/set-secret.sh` into the cloud's secret store, and reach pods through External Secrets.

| | AWS | GCP | Azure |
|---|---|---|---|
| Secret store | SSM Parameter Store | Secret Manager | Key Vault (RBAC) |

## What stays out of git and state

- Never committed: `claude.txt`, `key.txt`, `.env`, `backend.hcl`, kubeconfigs, `*.tfstate`, `*_override.tf`, and certificate material (`*.pem`, `*.key`, `*.crt`, `*.p12`, `*.jks`). `.gitignore` covers each one.
- Secret values never enter OpenTofu state or Helm values.
- OpenTofu state holds resource attributes, such as a cluster's public CA certificate, and no credential. Treat it as sensitive all the same: it is in a private, versioned bucket once migrated, and in an ignored local file before that.
