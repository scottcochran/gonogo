# Plan

## Goal

Deploy one LangGraph multi-agent application to AWS, Google Cloud and Azure, from one codebase and one set of charts. Give each cloud its own Kafka cluster, and connect the three with a MirrorMaker 2 mesh that copies shared topics, so that each cloud has the global view of agent activity while running on its own.

## Approach

Reuse what `../multi-cloud` proved: OpenTofu with a bootstrap layer, a module and a stack per cloud, state in each cloud's own storage, CI that checks and plans but never applies, and one identity per workload. Change what this project needs changed: Kubernetes instead of serverless containers, Strimzi for Kafka and MM2, and Helm for everything inside the clusters.

Decisions are recorded as ADRs in [docs/adr/](docs/adr/README.md). This file keeps the current state, a short table of decisions linking to them, risks, phases and open decisions. The phase sections record what was done and found at the time; the rest is kept current.

## Current state

Status snapshot, 2026-12-09:

- Phase 0 is done: the ADRs and the repository skeleton.
- Nothing is deployed. No cloud resources exist for this project.
- ADRs 0001 to 0007 are Accepted; 0008 to 0014 are Proposed and are to be confirmed before their phase.

## Design decisions

| Decision | Choice | ADR |
| --- | --- | --- |
| Decision records | ADRs in `docs/adr/`, superseded rather than edited | [0001](docs/adr/0001-record-architecture-decisions.md) |
| Structure | multi-cloud's OpenTofu layers, state, CI and naming, prefix `langchain-cloud` | [0002](docs/adr/0002-follow-the-multi-cloud-structure.md) |
| Runtime | EKS, GKE Standard and AKS; supersedes multi-cloud's runtime decision for this project | [0003](docs/adr/0003-run-on-managed-kubernetes-in-each-cloud.md) |
| GCP Region | `us-east1`, after GKE stockouts in `us-east5`; Vertex AI stays on the `global` endpoint | [0015](docs/adr/0015-gcp-in-us-east1.md) |
| Kafka | Strimzi in KRaft mode in each cluster, 3 dual-role nodes, mTLS, no auto-created topics | [0004](docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md) |
| Topics | `local.*` never mirrored, `shared.*` mirrored; one spec rendered into every cluster | [0005](docs/adr/0005-topic-classes-local-and-shared.md) |
| Mirroring | Full mesh, active/active, MM2 at the target, `DefaultReplicationPolicy`, filter `shared\..*` | [0006](docs/adr/0006-three-way-active-active-mm2-mesh.md) |
| Cross-cloud network | Public TLS listeners, mTLS, allowlists of fixed NAT egress IPs | [0007](docs/adr/0007-cross-cloud-connectivity.md) |
| Event format | CloudEvents structured JSON, keyed by thread id, no schema registry | [0008](docs/adr/0008-event-envelope-cloudevents-json.md) |
| App | One image, `api` and `worker` roles, graph runs in one process, Kafka around it | [0009](docs/adr/0009-langgraph-app-shape.md) |
| Agent state | CloudNativePG Postgres checkpointer per cloud; threads homed in one cloud | [0010](docs/adr/0010-agent-state-per-cloud-checkpointer.md) |
| Model | Claude via Bedrock, Vertex AI and Foundry with workload identity; Anthropic API as fallback | [0011](docs/adr/0011-model-access-claude-per-cloud.md) |
| Identity and secrets | Cluster workload identity per service account, External Secrets from each cloud's store | [0012](docs/adr/0012-identity-and-secrets.md) |
| Delivery | One image to three registries; Helm per layer by hand; OpenTofu stops at the cluster | [0013](docs/adr/0013-delivery-one-image-one-chart-manual-helm.md) |
| Observability | Prometheus metrics in each cluster, MM2 lag and certificate expiry alerts, OTel traces | [0014](docs/adr/0014-observability-baseline.md) |

## Risks and how to handle them

| Risk | Handling |
| --- | --- |
| **Cost.** Three control planes, dedicated Kafka nodes, NAT gateways and twelve load balancers cost several hundred dollars a month per cloud if left running. | Phase 1 records a per-cloud estimate before the first apply ([cost estimate](docs/cost-estimate.md)). Budget alerts in all three clouds. Tear down between sessions; the scripts make a full rebuild routine. |
| **Brokers on the internet.** | IP allowlists, mTLS, read-only ACLs for remote users, no plaintext listener ([0007](docs/adr/0007-cross-cloud-connectivity.md)). |
| **Certificate expiry stops the mesh.** | Expiry metrics and alerts; a rotation runbook in phase 3 ([0014](docs/adr/0014-observability-baseline.md)). |
| **A mirror loop or a multi-hop chain.** | Topic class prefixes enforced by schema, and a fixed full-match filter. A phase 3 test checks that no `<alias>.<alias>.shared.*` topic ever appears. |
| **Duplicate events.** | At-least-once is assumed everywhere; consumers deduplicate by event id ([0008](docs/adr/0008-event-envelope-cloudevents-json.md)). |
| **AWS single-Region rule.** The AWS project is limited to `us-east-2`. | Everything on AWS is in `us-east-2`. Bedrock cross-Region inference profiles are an open question ([0011](docs/adr/0011-model-access-claude-per-cloud.md)). |
| **Shared accounts with multi-cloud.** | Every resource carries the `langchain-cloud` prefix and `project` tag or label; inventory and teardown filter on it. |
| **Three Kubernetes upgrade schedules.** | Pin versions; upgrade one cloud at a time, AWS first. |

## Phases

0. **Design and skeleton.** Done. ADRs 0001 to 0014, the repository layout, and the conventions in CLAUDE.md.
1. **Networks and clusters.** `bootstrap/<cloud>` for all three: state, registry, network with a fixed egress IP, cluster with `system`, `kafka` and `apps` node pools, CI identity. Done when `kubectl get nodes` works in all three contexts and each egress IP is an output. Confirm the cost estimate first.
2. **Kafka in each cloud.** Strimzi and a KRaft `Kafka` in each cluster, internal TLS listener, topic spec and schema, `KafkaTopic` rendering. Done when a test client in each cloud produces to and consumes from `shared.test.ping.v1`.
3. **The mesh.** External listeners with allowlists, `KafkaUser mm2-<target>` on each source, `sync-mm2-certs.sh`, `KafkaMirrorMaker2` in each cloud. Done when a record produced to `shared.test.ping.v1` in each cloud appears as `<alias>.shared.test.ping.v1` in the other two, no doubly prefixed topic exists, and the rotation runbook has been run once.
4. **The app.** `app/` with the supervisor graph, api and worker; image push to three registries; `charts/agents`. Confirm 0008 and 0009 first. Done when a run started in each cloud is visible in the read model of all three.
5. **State and models.** CloudNativePG with backups; model access per cloud through workload identity. Confirm 0010 and 0011 first, including the Bedrock Region question. Done when an interrupted run survives a worker restart, and each cloud calls Claude without an API key.
6. **Observability.** Metrics, alerts and traces. Confirm 0014 first. Done when stopping one MM2 flow raises its alert.

## Open decisions

- Node sizes and the cost estimate per cloud (phase 1). Drafted in [docs/cost-estimate.md](docs/cost-estimate.md); confirm before the first apply.
- A shared custom root CA instead of per-flow certificate copies ([0007](docs/adr/0007-cross-cloud-connectivity.md)).
- Whether Bedrock in AWS can use cross-Region inference profiles, given the single-Region rule ([0011](docs/adr/0011-model-access-claude-per-cloud.md)).
- Where metrics and traces are stored and viewed ([0014](docs/adr/0014-observability-baseline.md)).
- Whether event payloads carry full agent outputs or references to object storage ([0008](docs/adr/0008-event-envelope-cloudevents-json.md)).
- Whether to share code with multi-cloud or keep copying ([0002](docs/adr/0002-follow-the-multi-cloud-structure.md)).
