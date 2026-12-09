# charts/agents

Helm chart for the application in one cluster. Built in phases 4 and 5.

- `api` and `worker` Deployments from the one `agents` image ([0009](../../docs/adr/0009-langgraph-app-shape.md)).
- ServiceAccounts annotated for the cloud's workload identity ([0012](../../docs/adr/0012-identity-and-secrets.md)).
- The CloudNativePG `Cluster` for checkpoints and the read model ([0010](../../docs/adr/0010-agent-state-per-cloud-checkpointer.md)).
- Local `KafkaUser`s for the api and worker, and `ExternalSecret`s.

`values-aws.yaml`, `values-gcp.yaml` and `values-azure.yaml` set the registry, the model provider and model ids ([0011](../../docs/adr/0011-model-access-claude-per-cloud.md)), and identity annotations. No secrets.
