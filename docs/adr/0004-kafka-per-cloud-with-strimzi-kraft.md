# 0004. Kafka per cloud with Strimzi in KRaft mode

- Status: Accepted
- Date: 2026-12-09

## Context

Each cloud needs its own Kafka cluster. The app in each cloud works against its local cluster, and shared topics are mirrored between clusters ([0006](0006-three-way-active-active-mm2-mesh.md)). The three clusters should be configured the same way, so that mirroring, security and monitoring are written once.

Each cloud offers a managed Kafka, and they differ:

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Managed offering | Amazon MSK | Managed Service for Apache Kafka | Event Hubs (Kafka protocol) |
| Is it Apache Kafka | Yes | Yes | No. A Kafka-compatible endpoint on a different engine |
| Client auth | IAM, SCRAM, mTLS | Google IAM (SASL/OAUTHBEARER or PLAIN) | SAS key or Entra ID (SASL) |
| Notes | MSK Replicator replicates only between MSK clusters | No managed cross-cloud replication | Log compaction and many topic configs depend on the tier; not every Kafka admin operation is supported |

Three different auth models means three different MM2 configurations and three client configurations in the app. Event Hubs is not Kafka, so MM2 behaviour against it (offset translation, topic configs, ACL sync) is not the same.

## Decision

Run Apache Kafka in each cluster with the Strimzi operator, in KRaft mode (no ZooKeeper).

- **Operator.** Strimzi installed from its Helm chart into namespace `kafka`, watching that namespace only.
- **Versions.** Pin the Strimzi chart version and `spec.kafka.version` at implementation (phase 2), the same in all three clouds. Upgrade all three together.
- **Node pools.** One `KafkaNodePool` of 3 replicas with both `controller` and `broker` roles, on the `kafka` node pool ([0003](0003-run-on-managed-kubernetes-in-each-cloud.md)), one per zone. Split into separate controller and broker pools if the cluster grows beyond the sandbox.
- **Storage.** `persistent-claim`, `deleteClaim: false`, on each cloud's storage class: `gp3`, `pd-balanced`, `managed-csi-premium`. Start at 20 GiB per broker.
- **Rack awareness.** `rack.topologyKey: topology.kubernetes.io/zone`, so replicas spread over zones.
- **Defaults.** `default.replication.factor: 3`, `min.insync.replicas: 2`, `auto.create.topics.enable: false`. Topics come only from the topic spec ([0005](0005-topic-classes-local-and-shared.md)) or from MM2.
- **Listeners.**
  - `tls` on port 9093, internal (`type: internal`), `authentication: tls`, used by the app and by the local MM2.
  - `external` on port 9094, `type: loadbalancer`, used only by remote MM2 clusters. Defined in [0007](0007-cross-cloud-connectivity.md).
  - No plaintext listener.
- **Authorization.** `type: simple` ACLs. Every client is a `KafkaUser` with its own ACLs, managed by the Strimzi User Operator.
- **Cluster names.** The `Kafka` resource is named after the cloud (`aws`, `gcp`, `azure`). The same names are the MM2 cluster aliases.

The only differences between clouds are the storage class and the load balancer annotations, kept in `platform/kafka/values-<cloud>.yaml`.

## Consequences

- One Kafka configuration, one auth model (mTLS) and one MM2 setup for all three clouds.
- We run Kafka ourselves: upgrades, broker failures, disk growth. Strimzi automates rolling upgrades and certificate renewal; disk growth and rebalancing (Cruise Control) remain manual for now.
- Three brokers per cloud on dedicated nodes is the largest fixed cost after the control planes.
- Strimzi's resources (`Kafka`, `KafkaNodePool`, `KafkaTopic`, `KafkaUser`, `KafkaMirrorMaker2`) are declarative and fit the Helm-based delivery in [0013](0013-delivery-one-image-one-chart-manual-helm.md).

## Decided against

- **Managed Kafka in each cloud.** Three auth models, three client configurations, and Event Hubs is not Kafka. MM2 would still need a Connect runtime somewhere. Revisit if operating Kafka costs more time than the project is worth; MSK and GCP's managed Kafka could replace Strimzi in those two clouds while Azure keeps Strimzi.
- **Confluent Cloud in each cloud.** One vendor everywhere, but its native answer to cross-cluster replication is Cluster Linking, not MM2, and the project's purpose includes the MM2 mesh. Cost is also higher for a sandbox.
- **Kafka with ZooKeeper.** Removed from current Kafka and Strimzi releases.
- **Redpanda or another Kafka-compatible broker.** Not Apache Kafka; MM2 compatibility is not guaranteed.

## Open questions

- Whether to enable Cruise Control for rebalancing once there are more than three brokers.
- Tiered storage, if retention on shared topics grows.

## References

- Strimzi documentation: "Deploying and Managing", sections on `KafkaNodePool` and KRaft
- [0003](0003-run-on-managed-kubernetes-in-each-cloud.md), [0005](0005-topic-classes-local-and-shared.md), [0006](0006-three-way-active-active-mm2-mesh.md), [0007](0007-cross-cloud-connectivity.md)
