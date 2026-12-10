# scripts

All bash 3.2 compatible, each opening with a comment that explains why it exists. `check.sh` and `set-budget.sh` exist; the rest are planned.

| Script | Does | From |
| --- | --- | --- |
| `check.sh` | Every check that needs no cloud credentials. Now: `tofu fmt` and `validate`, `tofu test`, topic specs, actionlint, diagrams up to date, Markdown links, `shellcheck`. Later: event schemas, `helm lint` and `helm template` per cloud, `kubeconform`. CI runs it as `.github/workflows/check.yml` | Adapted from multi-cloud |
| `set-budget.sh [--dry-run] <cloud> <usd>` | Create or update the `langchain-cloud-monthly` budget in one cloud, filtered to this project's spend, with alerts at 50%, 90% and 100% of actual spend and 100% of forecast ([cost estimate](../docs/cost-estimate.md#budgets)) | Adapted from multi-cloud's budget commands |
| `push-image.sh` | Build the `agents` image once and push it to ECR, Artifact Registry and ACR | Adapted from multi-cloud |
| `set-secret.sh` | Write a secret value to each cloud's store under the `langchain-cloud` prefix | Adapted from multi-cloud |
| `render-values.sh <cloud>` | Copy OpenTofu outputs (egress IP, registry, identity ids) into the generated keys of the values files | New ([0013](../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md)) |
| `deploy.sh <cloud> [layer]` | `helm upgrade --install` each layer in order against the cloud's kube context | New ([0013](../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md)) |
| `sync-mm2-certs.sh <source> <target>` | Copy the source cluster CA certificate and the `mm2-<target>` user certificate into the target cloud's secret store | New ([0007](../docs/adr/0007-cross-cloud-connectivity.md)) |
| `cloud-status.sh` | Inventory and billing for this project's resources, filtered by prefix | Adapted from multi-cloud |
