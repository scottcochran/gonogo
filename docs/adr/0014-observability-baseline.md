# 0014. Observability baseline

- Status: Proposed
- Date: 2026-12-09

## Context

multi-cloud uses only each cloud's native logs. This project has more moving parts whose failures are silent:

- An MM2 flow can stop and no error appears in the app. The other clouds simply stop seeing events.
- A consumer group can fall behind without failing.
- A certificate copied between clouds expires on a date nobody is watching ([0007](0007-cross-cloud-connectivity.md)).
- An agent run can loop on model calls and cost money without failing.

## Decision

**Metrics: Prometheus format, scraped in each cluster.**

| Source | Metrics that matter |
| --- | --- |
| Strimzi Kafka (JMX Prometheus exporter) | Under-replicated partitions, offline partitions, request latency, disk use |
| Strimzi Kafka Exporter | Consumer group lag per topic and group |
| `KafkaMirrorMaker2` | Per flow: `replication-latency-ms`, `record-age-ms`, record count; connector and task state |
| Strimzi certificate expiry | Days to expiry of the cluster CA, clients CA and MM2 user certificates, including the copies in the other clouds |
| CloudNativePG | Replication lag, backup age |
| App (OpenTelemetry) | Runs started, completed and failed per graph; model calls, tokens and latency per agent role; duplicate events dropped |

**Traces and logs.** The app emits OpenTelemetry traces: one trace per run, with a span per graph node and per model call. Logs are JSON to stdout, collected by each cloud's native log service, as in multi-cloud.

**Alerts** (the minimum):

- An MM2 flow with `record-age-ms` above five minutes, or a connector not `RUNNING`.
- Consumer lag on the worker or read-model group growing for ten minutes.
- Any offline or under-replicated partition.
- Any certificate within 30 days of expiry.
- Postgres backup older than 24 hours.
- Model tokens per run above a set limit.

**LangSmith tracing** is off by default. It can be turned on per cloud with `LANGSMITH_TRACING=true` and a key from the secret store. It sends prompts and outputs to LangSmith, so it needs a decision per environment.

## Consequences

- The questions "is the mesh working" and "is any cloud falling behind" have one metric each.
- Telemetry stays in-cluster or in-cloud; nothing leaves by default.
- Someone has to choose where metrics are stored and viewed. That choice is open.

## Decided against

- **Native logs only, as in multi-cloud.** No view of MM2 lag or consumer lag.
- **A single observability backend in one cloud.** A cross-cloud dependency for monitoring the cross-cloud system; it fails exactly when it is needed.

## Open questions

- Where metrics live: an in-cluster Prometheus and Grafana per cloud (cheap, three places to look), or each cloud's managed Prometheus (Amazon Managed Service for Prometheus, Google Cloud Managed Service for Prometheus, Azure Monitor managed service for Prometheus), or a third-party backend that all three send to.
- Where traces go, for the same reasons.
- Whether LangSmith is acceptable for this project's data.

## References

- Strimzi documentation: metrics and Kafka Exporter
- Apache Kafka documentation: MirrorMaker 2 metrics
- [0006](0006-three-way-active-active-mm2-mesh.md), [0007](0007-cross-cloud-connectivity.md), [0009](0009-langgraph-app-shape.md), [0011](0011-model-access-claude-per-cloud.md)
