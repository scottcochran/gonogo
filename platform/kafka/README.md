# platform/kafka

Helm chart for the Kafka platform in one cluster. Built in phases 2 and 3.

| Resource | From |
| --- | --- |
| `Kafka`, `KafkaNodePool` | Named after the cloud (`aws`, `gcp`, `azure`); KRaft, 3 dual-role nodes ([0004](../../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md)) |
| `KafkaTopic` | Rendered from `topics/*.yaml` ([0005](../../docs/adr/0005-topic-classes-local-and-shared.md)) |
| `KafkaUser` | `mm2-<target>` read-only users for the other clouds, and the local MM2 user ([0007](../../docs/adr/0007-cross-cloud-connectivity.md)) |
| `KafkaMirrorMaker2` | Target is the local cluster; mirrors from the other two ([0006](../../docs/adr/0006-three-way-active-active-mm2-mesh.md)) |

`values-<cloud>.yaml` holds the cluster alias, storage class, load balancer annotations, and the other clouds' bootstrap addresses and egress IPs. No secrets.
