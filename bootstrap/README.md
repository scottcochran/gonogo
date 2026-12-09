# bootstrap

One root per cloud (`aws/`, `gcp/`, `azure/`) for the foundations that change rarely. Applied by hand, once, then on change. Nothing here yet; built in phase 1.

Each root creates:

- the state store, migrated into after the first apply, with `prevent_destroy`;
- the image registry;
- the network, with nodes on private addresses and one fixed egress IP (NAT gateway with an Elastic IP, Cloud NAT with a reserved address, NAT Gateway with a static IP);
- the Kubernetes cluster with `system`, `kafka` and `apps` node pools across three zones;
- the cluster's workload identity mechanism;
- the read-only identity CI plans with.

Outputs include the egress IP, which the other two clouds' Kafka allowlists need.

Governed by [0002](../docs/adr/0002-follow-the-multi-cloud-structure.md), [0003](../docs/adr/0003-run-on-managed-kubernetes-in-each-cloud.md), [0007](../docs/adr/0007-cross-cloud-connectivity.md) and [0012](../docs/adr/0012-identity-and-secrets.md). Pattern: `../multi-cloud/bootstrap/`.
