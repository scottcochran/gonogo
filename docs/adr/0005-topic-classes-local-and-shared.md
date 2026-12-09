# 0005. Topic classes: local and shared, from one spec

- Status: Accepted
- Date: 2026-12-09

## Context

Some topics only matter inside one cloud: work queues for that cloud's workers, retries, internal state. Others carry events every cloud needs to see: run results, shared knowledge. The mirror mesh ([0006](0006-three-way-active-active-mm2-mesh.md)) must copy the second kind and never the first.

MM2 picks topics with a regular expression. If the rule that separates the two kinds lives only in that expression, it is easy to get wrong: a topic named so that it matches by accident is copied to two other clouds, and a mirrored copy that matches is copied again (see 0006).

All three clusters also need the same topics with the same settings. multi-cloud solved the equivalent problem for workloads with one YAML file per workload, a JSON Schema, and a module that reads them.

## Decision

**Two classes, named by prefix.**

| Class | Prefix | Mirrored | Example |
| --- | --- | --- | --- |
| Local | `local.` | Never | `local.agent.run-requests.v1` |
| Shared | `shared.` | To the other two clusters | `shared.agent.run-events.v1` |

Topic names are `<class>.<domain>.<entity>.v<N>`: lower case, words joined with hyphens, a major version at the end. A breaking change to the event format means a new topic with the next version, not an in-place change.

**Remote copies.** In each cluster MM2 creates `<alias>.<topic>` for each shared topic of the two other clusters, for example `gcp.shared.agent.run-events.v1` in the AWS cluster. These copies are not in the spec. Nothing produces to them except MM2.

**Internal topics** (MM2's `mm2-offset-syncs.*`, `heartbeats`, `*.checkpoints.internal`, Strimzi's own) use neither prefix and are never matched by the mirror filter.

**One spec for all clusters.** One file per topic under `topics/`:

```yaml
# yaml-language-server: $schema=../schema/topic.schema.json
name: shared.agent.run-events.v1
partitions: 6
retention: 7d
cleanup: delete            # delete | compact
key: thread_id             # documents the partition key; see 0008
description: Lifecycle events of every agent run, from every cloud.
```

- `schema/topic.schema.json` validates each file. The class prefix is enforced by a `pattern`: `^(local|shared)\.[a-z0-9-]+\.[a-z0-9-]+\.v[0-9]+$`.
- `scripts/check.sh` validates the specs, as multi-cloud does for workloads.
- The Kafka platform chart ([0013](0013-delivery-one-image-one-chart-manual-helm.md)) renders each file into a Strimzi `KafkaTopic` in every cluster, with replication factor 3 and `min.insync.replicas` 2 from the cluster defaults.
- The same partition count everywhere, so a remote copy has the same partitions as its source.

## Consequences

- Whether a topic crosses clouds is visible in its name, in every log line and every metric.
- The mirror filter is one fixed expression that never changes when topics are added.
- Renaming a topic between classes is a migration, not an edit: create the new topic, move producers, then consumers, then delete the old one.
- Consumers that want the global view of a shared topic read the local topic and the two remote copies ([0009](0009-langgraph-app-shape.md)).

## Decided against

- **Mirror everything except a deny list.** One forgotten entry leaks a local work queue to two other clouds.
- **A topic-level label or config instead of a prefix.** MM2 selects by name, so the label would have to be turned into a name pattern anyway.
- **Unprefixed shared topics with `IdentityReplicationPolicy`, so every cloud has one topic with the same name.** Loops in a mesh. See [0006](0006-three-way-active-active-mm2-mesh.md).
- **Letting applications create topics.** `auto.create.topics.enable` is off ([0004](0004-kafka-per-cloud-with-strimzi-kraft.md)), so a typo in a topic name fails rather than creating a stray topic.

## Open questions

- Retention for shared topics once the read model ([0009](0009-langgraph-app-shape.md)) is built. Seven days is a starting point.

## References

- `../multi-cloud/workloads/`, `../multi-cloud/schema/workload.schema.json`, `../multi-cloud/modules/spec/`
- [0006](0006-three-way-active-active-mm2-mesh.md), [0008](0008-event-envelope-cloudevents-json.md)
