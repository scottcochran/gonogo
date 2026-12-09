# 0006. Three-way active/active MirrorMaker 2 mesh

- Status: Accepted
- Date: 2026-12-09

## Context

Each cloud has its own Kafka cluster ([0004](0004-kafka-per-cloud-with-strimzi-kraft.md)), and the app in each cloud writes to shared topics ([0005](0005-topic-classes-local-and-shared.md)). Every cloud must see the shared events of the other two. All three clouds are active: none is a standby.

MirrorMaker 2 copies topics from a source cluster to a target cluster with three Kafka Connect connectors:

- **MirrorSourceConnector** copies records and topic configs.
- **MirrorCheckpointConnector** translates consumer group offsets from the source to the target.
- **MirrorHeartbeatConnector** emits heartbeats, used to check that a flow is alive.

The replication policy decides what a copy is called. `DefaultReplicationPolicy` names it `<source alias>.<topic>`. `IdentityReplicationPolicy` keeps the source name.

With three clusters each sending to the other two there are six directed flows. Two things can go wrong in a mesh:

- **Loops.** A copy is copied back to where it came from. MM2 detects this from the alias prefix, which only `DefaultReplicationPolicy` writes.
- **Multi-hop chains.** AWS receives `gcp.shared.x`, then sends it to Azure as `aws.gcp.shared.x`, which Azure already has as `gcp.shared.x`. MM2's cycle check does not stop this, because the chain does not return to its origin. Only the topic filter can.

## Decision

**Topology.** Full mesh, active/active, with cluster aliases `aws`, `gcp`, `azure` (the `Kafka` resource names).

```mermaid
flowchart LR
  subgraph AWS[aws]
    KA[(Kafka aws)]
    MA[MM2 in aws]
  end
  subgraph GCP[gcp]
    KG[(Kafka gcp)]
    MG[MM2 in gcp]
  end
  subgraph AZ[azure]
    KZ[(Kafka azure)]
    MZ[MM2 in azure]
  end
  KG -- shared.* --> MA
  KZ -- shared.* --> MA
  MA -- gcp.shared.* / azure.shared.* --> KA
  KA -- shared.* --> MG
  KZ -- shared.* --> MG
  MG -- aws.shared.* / azure.shared.* --> KG
  KA -- shared.* --> MZ
  KG -- shared.* --> MZ
  MZ -- aws.shared.* / gcp.shared.* --> KZ
```

**Placement: consume remote, produce local.** Each cloud runs one Strimzi `KafkaMirrorMaker2`. Its Connect cluster uses the local Kafka as its target and holds two mirrors, one from each remote cluster. That gives three MM2 deployments and six flows.

Running MM2 next to its target means:
- the slow, failure-prone hop across the internet is the consumer side, which retries reads;
- the producer side, where an acknowledgement is required, stays in-cluster;
- each cloud owns the flows into itself and can stop them without touching the others.

| MM2 in | Target | Mirrors from | Creates in the local cluster |
| --- | --- | --- | --- |
| aws | aws | gcp, azure | `gcp.shared.*`, `azure.shared.*` |
| gcp | gcp | aws, azure | `aws.shared.*`, `azure.shared.*` |
| azure | azure | aws, gcp | `aws.shared.*`, `gcp.shared.*` |

**Replication policy.** `DefaultReplicationPolicy` with separator `.`. The local topic stays unprefixed; copies carry their origin as a prefix.

**Topic filter.** `topicsPattern: "shared\\..*"`. MM2 matches the whole name, so `shared.agent.run-events.v1` matches and `gcp.shared.agent.run-events.v1` does not. Only topics that originate in the source cluster are copied. That prevents multi-hop chains, and with them every route to a loop. `local.*` topics never match.

The one exception is by design. MM2 always copies `heartbeats` topics, whatever the filter, so heartbeats travel more than one hop (`gcp.aws.heartbeats`). They are small and show the full path of each flow.

**Connector settings.** These are Kafka MM2 properties. The surrounding Strimzi field names follow the Strimzi version pinned in phase 2.

| Setting | Value | Why |
| --- | --- | --- |
| `replication.factor` | `3` | Remote copies are as durable as local topics |
| `offset-syncs.topic.location` | `target` | The MM2 user is read-only on the source cluster ([0007](0007-cross-cloud-connectivity.md)), so MM2 keeps its offset-sync topic in the local cluster |
| `offset-syncs.topic.replication.factor`, `checkpoints.topic.replication.factor`, `heartbeats.topic.replication.factor` | `3` | As above |
| `sync.topic.configs.enabled` | `true` | Copies carry the source's retention and cleanup policy |
| `sync.topic.acls.enabled` | `false` | ACLs are managed by the Strimzi User Operator, which does not support ACL sync |
| `refresh.topics.interval.seconds` | `60` | New shared topics start flowing within a minute |
| `emit.checkpoints.enabled`, `sync.group.offsets.enabled` | `true` | A consumer group can move to another cloud and resume from a translated offset |
| `groupsPattern` | `"(aws\|gcp\|azure)\\..*"` | Only groups named by the convention below are checkpointed |
| `tasks.max` | `2` per mirror | Enough for the sandbox's partition counts |

**Consumer group names carry the cloud.** Group ids are `<cloud>.<app>.<purpose>`, for example `aws.agents.read-model`. MM2's group offset sync writes the source group's translated offsets into a group with the same id in the target cluster, when that group is idle there. If every cloud used the same id (`agents.read-model`), a restart in GCP could let MM2 move GCP's offsets on `aws.shared.x` to where AWS's group is on `shared.x`. GCP would then skip events. With the cloud in the id, the synced group in the target is one nobody uses until a deliberate failover.

**Delivery guarantee.** At least once. Producers in the app write with `acks=all` and idempotence on; MM2 can still duplicate records across a restart. Every event has an id ([0008](0008-event-envelope-cloudevents-json.md)), and consumers ignore ids they have already processed.

**Ordering.** Kept per partition, so per key within one origin. Copies have the same partition count and MM2 keeps the source partition. There is no order between events from different clouds. The app must not need one ([0009](0009-langgraph-app-shape.md)).

## Consequences

- Each cloud has the global view of every shared topic: its own `shared.x` plus two `<alias>.shared.x` copies. Consumers subscribe to all three ([0009](0009-langgraph-app-shape.md)).
- Adding a shared topic needs no MM2 change. Adding a fourth cloud adds one mirror to each existing MM2 and one new MM2 with three mirrors; the filter is unchanged.
- Every shared event crosses the internet twice (to each other cloud) and is stored three times. Egress is billed by the source cloud. Shared topics should carry events, not bulk data.
- Replication lag is visible per flow from MM2's `replication-latency-ms` and record-age metrics ([0014](0014-observability-baseline.md)).
- Losing one cloud does not stop the other two from exchanging events. When it returns, MM2 resumes from its stored offsets, as long as the source retention covers the outage.

## Decided against

- **`IdentityReplicationPolicy` (same topic name everywhere).** MM2 can no longer tell a copy from an original, so `shared.x` from AWS arrives in GCP as `shared.x` and is copied back to AWS. Breaking the loop needs headers or filters on every flow. It also mixes local and remote records in one topic, which hides where an event came from.
- **Hub and spoke** (one cloud relays for the other two). Fewer flows (four), but the hub's outage stops all exchange, and spoke-to-spoke events take two hops and twice the lag.
- **MM2 at the source (consume local, produce remote).** The producer would cross the internet. Remote clusters would have to grant write access to a foreign identity.
- **One central MM2 in one cloud running all six flows.** One point of failure, and the two flows between the other clouds would cross the internet twice: once to read and once to write.
- **Confluent Cluster Linking or MSK Replicator.** Not available across all three clouds with self-managed Kafka.

## Open questions

- Exactly-once delivery with KIP-618 (exactly-once source connectors). It needs `exactly.once.source.support` on the Connect workers and transactional reads by consumers. Not needed while consumers deduplicate.
- Whether failover of a consumer group between clouds is ever used. If not, turn off group offset sync and keep checkpoints only.

## References

- Apache Kafka documentation, "Geo-Replication (Cross-Cluster Data Mirroring)"
- KIP-382 (MirrorMaker 2.0), KIP-545 (automated consumer offset sync), KIP-716 (offset-syncs topic location), KIP-618 (exactly-once source connectors)
- Strimzi documentation, "Using MirrorMaker 2"
- [0005](0005-topic-classes-local-and-shared.md), [0007](0007-cross-cloud-connectivity.md), [0008](0008-event-envelope-cloudevents-json.md)
