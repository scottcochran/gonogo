# 0008. Event envelope: CloudEvents JSON, no schema registry in v1

- Status: Proposed
- Date: 2026-12-09

## Context

Events on shared topics are read in three clouds by consumers that may run different versions of the app. MM2 can deliver an event more than once ([0006](0006-three-way-active-active-mm2-mesh.md)), so consumers need a stable id to deduplicate. They also need to know which cloud an event came from, without parsing the topic name.

A schema registry (Confluent Schema Registry, Apicurio) is the usual way to manage formats. A registry stores schemas in a Kafka topic (`_schemas`) and gives each schema a numeric id that producers embed in each record. With three clusters, ids assigned independently in each cloud collide, so either one registry is shared across clouds (a cross-cloud dependency on every produce) or `_schemas` is mirrored and only one cloud may write to it.

## Decision

**Envelope.** Every record value on a `shared.*` topic is a [CloudEvents 1.0](https://cloudevents.io) structured-mode JSON document. Records on `local.*` topics use the same envelope, so code reads both the same way.

| Attribute | Value |
| --- | --- |
| `specversion` | `"1.0"` |
| `id` | A UUIDv7, set by the producer. The deduplication key |
| `source` | `"langchain-cloud/<cloud>/<service>"`, for example `langchain-cloud/aws/worker` |
| `type` | `"<domain>.<entity>.<event>.v<N>"`, for example `agent.run.completed.v1` |
| `time` | RFC 3339, UTC |
| `subject` | The thread id ([0010](0010-agent-state-per-cloud-checkpointer.md)) |
| `datacontenttype` | `"application/json"` |
| `data` | The payload |

**Key and headers.**
- The record key is the thread id, so every event of one thread is in one partition and stays in order within its origin cloud.
- Kafka headers `ce_id` and `ce_type` repeat the two attributes, so consumers and tools can filter without parsing the value.

**Schemas.** One JSON Schema per `type`, in the repository under `app/schemas/events/`. Producers validate before sending; consumers validate on read and send failures to a local dead-letter topic `local.<domain>.dead-letter.v1`. Changes within a version are additive only. A breaking change is a new `type` version and, where the topic carries only that type, a new topic version ([0005](0005-topic-classes-local-and-shared.md)).

**Deduplication.** Consumers keep the ids they have processed for at least the topic's retention. The read model ([0009](0009-langgraph-app-shape.md)) stores them in Postgres with a unique constraint, so a duplicate insert is a no-op.

## Consequences

- No extra service to run, mirror or reach across clouds.
- Events are readable with any Kafka tool and in logs.
- JSON is larger than Avro or Protobuf. At agent event volumes this does not matter.
- Compatibility is enforced by review and by schema tests in `scripts/check.sh`, not by a registry at produce time.

## Decided against

- **A schema registry in each cloud with `_schemas` mirrored.** Only one cloud could register schemas, and a registry outage would block producers. Revisit if event volume makes Avro or Protobuf worth it; then mirror `_schemas` from one designated cloud.
- **One shared registry.** A cross-cloud call on the produce path.
- **Bare JSON without an envelope.** Every consumer would invent its own id and origin fields.
- **CloudEvents binary mode** (attributes only in headers). Headers are easy to lose in tools and in MM2 transforms; structured mode keeps the whole event in the value.

## Open questions

None. Whether `data` should be large or a reference to object storage is settled: events on shared topics are small, carry no user content ([0039](0039-privacy-and-retention.md)), and refer to stored data instead of carrying it ([0022](0022-source-access-cache-and-evidence.md)).

## References

- CloudEvents 1.0 specification and its Kafka protocol binding
- [0005](0005-topic-classes-local-and-shared.md), [0006](0006-three-way-active-active-mm2-mesh.md), [0009](0009-langgraph-app-shape.md), [0022](0022-source-access-cache-and-evidence.md), [0039](0039-privacy-and-retention.md)
