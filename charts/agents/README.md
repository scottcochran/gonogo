# charts/agents

Helm chart for the application in one cluster. Built in phases 4 and 5.

- `api` and `worker` Deployments from the one `agents` image ([0009](../../docs/adr/0009-langgraph-app-shape.md)).
- ServiceAccounts annotated for the cloud's workload identity ([0012](../../docs/adr/0012-identity-and-secrets.md)).
- The CloudNativePG `Cluster` for checkpoints and the read model ([0010](../../docs/adr/0010-agent-state-per-cloud-checkpointer.md)).
- Local `KafkaUser`s for the api and worker, and `ExternalSecret`s.

Added for the advisory application:

- An OPA sidecar in the api and worker pods, with an init container that copies in the policy bundle from the `agents-policy` image, pinned by digest ([0026](../../docs/adr/0026-policy-engine-opa-sidecar.md), [0027](../../docs/adr/0027-policy-bundle-as-a-second-image.md)).
- The `speech` and router Deployments on the `services` node pool ([0035](../../docs/adr/0035-speech-whisper-and-kokoro-in-each-cluster.md), [0024](../../docs/adr/0024-geocoding-and-routes-on-open-data.md)).
- Gateway routes and the certificate for the cloud's public name ([0033](../../docs/adr/0033-public-entry-and-client-side-cloud-selection.md)).

`values-aws.yaml`, `values-gcp.yaml` and `values-azure.yaml` set the registry, the model provider and model ids ([0011](../../docs/adr/0011-model-access-claude-per-cloud.md)), and identity annotations. No secrets.
