# scripts

Bash 3.2 compatible, apart from two Python scripts run by uv. Each opens with a comment that explains why it exists. `check.sh`, `set-budget.sh`, the three policy scripts, `check-schemas.py` and `build-registry.py` exist; the rest are planned.

| Script | Does | From |
| --- | --- | --- |
| `check.sh` | Every check that needs no cloud credentials. Now: `tofu fmt` and `validate`, `tofu test`, topic specs, source specs ([sources/](../sources/README.md)), policy ([policy/](../policy/README.md)), schemas ([app/schemas/](../app/schemas/README.md)), actionlint, diagrams up to date, Markdown links, `shellcheck`. Later: event schemas, `helm lint` and `helm template` per cloud, `kubeconform`. CI runs it as `.github/workflows/check.yml` | Adapted from multi-cloud |
| `set-budget.sh [--dry-run] <cloud> <usd>` | Create or update the `langchain-cloud-monthly` budget in one cloud, filtered to this project's spend, with alerts at 50%, 90% and 100% of actual spend and 100% of forecast ([cost estimate](../docs/cost-estimate.md#budgets)) | Adapted from multi-cloud's budget commands |
| `get-policy-tools.sh` | Download OPA and Regal at the versions pinned in `platform/versions.yaml` into `.tools/bin`, refusing a file whose SHA-256 differs. `check.sh` calls it | New ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)) |
| `policy-capabilities.sh --write \| --check` | Turn `policy/capabilities.allow` into `policy/capabilities.json`, the built-ins policy may call. Refuses the clock, the network, random sources and printing | New ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)) |
| `build-policy.sh <out-dir>` | Build the policy bundle without its tests, compute the policy digest and check the built bundle carries it | New ([0027](../docs/adr/0027-policy-bundle-as-a-second-image.md)) |
| `check-schemas.py --data <dir>/data.json` | Check the schemas in `app/schemas`: each is strict, its lists of names equal the policy vocabulary, its valid examples pass, every invalid case is rejected by the rule it names, and every required key has a case. Check the decision schemas in `policy/schemas/decisions` the same way, and every golden case in `policy/testdata` against them. Run by uv, with its packages pinned in `check-schemas.py.lock`. `check.sh` calls it | New ([0019](../docs/adr/0019-findings-in-cap-vocabulary.md), [0020](../docs/adr/0020-briefing-contract.md)) |
| `build-registry.py --write \| --check` | Check every file in `sources/` against `schema/source.schema.json`, and write or compare the registry the policy bundle reads. Its packages are pinned in `build-registry.py.lock` | New ([0021](../docs/adr/0021-source-registry.md), [0027](../docs/adr/0027-policy-bundle-as-a-second-image.md)) |
| `push-image.sh` | Build the `agents` image once and push it to ECR, Artifact Registry and ACR | Adapted from multi-cloud |
| `set-secret.sh` | Write a secret value to each cloud's store under the `langchain-cloud` prefix | Adapted from multi-cloud |
| `render-values.sh <cloud>` | Copy OpenTofu outputs (egress IP, registry, identity ids) into the generated keys of the values files | New ([0013](../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md)) |
| `deploy.sh <cloud> [layer]` | `helm upgrade --install` each layer in order against the cloud's kube context | New ([0013](../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md)) |
| `sync-mm2-certs.sh <source> <target>` | Copy the source cluster CA certificate and the `mm2-<target>` user certificate into the target cloud's secret store | New ([0007](../docs/adr/0007-cross-cloud-connectivity.md)) |
| `cloud-status.sh` | Inventory and billing for this project's resources, filtered by prefix | Adapted from multi-cloud |
