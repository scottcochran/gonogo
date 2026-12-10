# 0013. Delivery: one image, one chart per concern, Helm applied by hand

- Status: Proposed
- Date: 2026-12-09

## Context

OpenTofu builds each cloud's cluster ([0002](0002-follow-the-multi-cloud-structure.md), [0003](0003-run-on-managed-kubernetes-in-each-cloud.md)). Inside each cluster there is a stack of operators and resources, the same in every cloud except for a few values:

1. Cluster add-ons: AWS Load Balancer Controller (AWS only), External Secrets Operator.
2. Operators: Strimzi, CloudNativePG.
3. The Kafka platform: `Kafka`, `KafkaNodePool`, `KafkaTopic` from the topic spec, `KafkaUser`, `KafkaMirrorMaker2`.
4. The app: api, worker, the Postgres `Cluster`, `ExternalSecret`s.

multi-cloud builds an image once, pushes it to all three registries with `scripts/push-image.sh`, and applies each cloud by hand. CI only plans. It decided against applying from CI because that needs a second, write-capable identity per cloud, and a free private repository cannot enforce branch protection.

## Decision

**One image, three registries.** `scripts/push-image.sh agents <version> app` builds `linux/amd64` once and pushes to ECR, Artifact Registry and ACR, as in multi-cloud. The image tag is the app version. The chart's per-cloud values name the registry.

**Two charts in this repository, upstream charts for the rest.**

| Chart | Contains | Per-cloud values |
| --- | --- | --- |
| Upstream: Strimzi, CloudNativePG, External Secrets, AWS Load Balancer Controller | Operators | Versions pinned in `platform/versions.yaml` |
| `platform/kafka` | `Kafka`, `KafkaNodePool`, `KafkaTopic` (rendered from `topics/*.yaml`), `KafkaUser`, `KafkaMirrorMaker2` | Cluster alias, storage class, load balancer annotations, the other clouds' bootstrap addresses and egress IPs |
| `charts/agents` | api and worker Deployments, Services, ServiceAccounts with identity annotations, the Postgres `Cluster`, `ExternalSecret`s, local `KafkaUser`s | Image registry, model provider and ids, identity annotations |

Each chart has `values.yaml` (shared) and `values-aws.yaml`, `values-gcp.yaml`, `values-azure.yaml`. Values files hold no secrets and no account identifiers that are not already public (load balancer addresses and egress IPs are needed by the other clouds anyway).

**Additions for the advisory application.** The shape above holds; these are added to it:

- A second image, `agents-policy`, carries the policy bundle and is pushed the same way ([0027](0027-policy-bundle-as-a-second-image.md)). The app image gains a Node build stage for the web app ([0032](0032-web-app-served-by-the-api.md)).
- `charts/agents` gains the OPA sidecar and its init container ([0026](0026-policy-engine-opa-sidecar.md)), the `speech` and router Deployments ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md), [0024](0024-geocoding-and-routes-on-open-data.md)), and the gateway routes ([0033](0033-public-entry-and-client-side-cloud-selection.md)).
- The upstream charts gain a Gateway API controller and cert-manager ([0033](0033-public-entry-and-client-side-cloud-selection.md)).
- OpenTofu gains the buckets, the reserved public addresses and the `services` node pool ([0022](0022-source-access-cache-and-evidence.md), [0033](0033-public-entry-and-client-side-cloud-selection.md), [0035](0035-speech-whisper-and-kokoro-in-each-cluster.md)).
- `check.sh` gains the policy, source registry, scenario and web checks ([0040](0040-evaluation-scenarios-and-policy-tests.md)).

**OpenTofu stops at the cluster.** It creates the cluster, node pools, network, identities and registries. It installs nothing with Helm. Its outputs (egress IP, registry path, identity ids) are copied into the values files by `scripts/render-values.sh <cloud>`, which writes only the generated keys.

**Applying.** `scripts/deploy.sh <cloud> [layer]` runs `helm upgrade --install` for each layer in order, against that cloud's kube context, with `--atomic` for the app chart. It refuses to run if the current context does not match the cloud. As in multi-cloud, applying is manual.

**Order across clouds.** The mesh needs each cluster's external listener up before the other two can configure MM2. Phase 3's runbook brings up all three Kafka clusters, runs `sync-mm2-certs.sh` for the six flows, then deploys MM2 in each cloud.

**CI.** `check.sh` adds `helm lint` and `helm template` for each chart with each cloud's values, and validates the rendered resources against the Kubernetes and Strimzi CRD schemas (`kubeconform`). No cluster access from CI.

## Consequences

- One deploy command per cloud per layer, the same in all three.
- Each layer can be upgraded alone: an app release does not touch Kafka.
- OpenTofu state holds no Kubernetes resources, so a cluster can be emptied and refilled without touching state, and a failed Helm release never blocks a `tofu apply`.
- Drift inside the clusters is not detected automatically. `helm diff` before each deploy is the check.

## Decided against

- **The Helm or Kubernetes provider in OpenTofu.** CRDs must exist before resources that use them, which needs two applies or careful dependencies. A cluster replacement would also try to destroy everything inside it through a provider pointed at a cluster that no longer exists.
- **Argo CD or Flux.** Three more controllers to run, and a git-hosted desired state that needs write access to every cluster from somewhere. Revisit when the project leaves the sandbox, or if manual deploys start to drift.
- **Kustomize instead of Helm.** Overlays work for per-cloud differences, but the topic spec has to be rendered from YAML files into resources, which is templating. Helm does both.
- **One umbrella chart for everything.** Operators, Kafka and the app have different lifecycles; one release would roll all of them on any change.

## Open questions

- Whether CI should build and push images (multi-cloud left this open too).

## References

- `../multi-cloud/scripts/push-image.sh`, `../multi-cloud/PLAN.md` (Phase 4, "Decided against")
- [0004](0004-kafka-per-cloud-with-strimzi-kraft.md), [0005](0005-topic-classes-local-and-shared.md), [0012](0012-identity-and-secrets.md), [0027](0027-policy-bundle-as-a-second-image.md), [0032](0032-web-app-served-by-the-api.md), [0033](0033-public-entry-and-client-side-cloud-selection.md)
