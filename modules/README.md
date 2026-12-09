# modules

One module per cloud (`aws/`, `gcp/`, `azure/`) behind the same interface: it takes the bootstrap outputs and creates the cloud resources the in-cluster workloads need. Nothing here yet; the interface is fixed in phase 1.

- Cloud identities for each Kubernetes service account, and their bindings ([0012](../docs/adr/0012-identity-and-secrets.md)).
- The bucket for Postgres backups ([0010](../docs/adr/0010-agent-state-per-cloud-checkpointer.md)).
- Model access grants ([0011](../docs/adr/0011-model-access-claude-per-cloud.md)).

The outputs have the same names in every cloud. Nothing inside the cluster is created here; that is Helm's job ([0013](../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md)).

Governed by [0002](../docs/adr/0002-follow-the-multi-cloud-structure.md).
