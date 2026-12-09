# Architecture decision records

Each significant decision is one file here. Why and how: [0001](0001-record-architecture-decisions.md).

| # | Decision | Status |
| --- | --- | --- |
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-follow-the-multi-cloud-structure.md) | Follow the multi-cloud structure | Accepted; GCP Region superseded by 0015 |
| [0003](0003-run-on-managed-kubernetes-in-each-cloud.md) | Run on managed Kubernetes in each cloud | Accepted |
| [0004](0004-kafka-per-cloud-with-strimzi-kraft.md) | Kafka per cloud with Strimzi in KRaft mode | Accepted |
| [0005](0005-topic-classes-local-and-shared.md) | Topic classes: local and shared, from one spec | Accepted |
| [0006](0006-three-way-active-active-mm2-mesh.md) | Three-way active/active MirrorMaker 2 mesh | Accepted |
| [0007](0007-cross-cloud-connectivity.md) | Cross-cloud connectivity: public TLS listeners, mTLS and allowlists | Accepted |
| [0008](0008-event-envelope-cloudevents-json.md) | Event envelope: CloudEvents JSON, no schema registry in v1 | Proposed |
| [0009](0009-langgraph-app-shape.md) | LangGraph app shape: one image, api and worker roles | Proposed |
| [0010](0010-agent-state-per-cloud-checkpointer.md) | Agent state: a Postgres checkpointer per cloud, threads homed in one cloud | Proposed |
| [0011](0011-model-access-claude-per-cloud.md) | Model access: Claude through each cloud's own endpoint | Proposed |
| [0012](0012-identity-and-secrets.md) | Identity and secrets | Proposed |
| [0013](0013-delivery-one-image-one-chart-manual-helm.md) | Delivery: one image, one chart per concern, Helm applied by hand | Proposed |
| [0014](0014-observability-baseline.md) | Observability baseline | Proposed |
| [0015](0015-gcp-in-us-east1.md) | Run the GCP infrastructure in us-east1 | Accepted |

## How the decisions fit together

- **Platform.** 0002, 0003 and 0015 decide where things run.
- **Data plane.** 0004 to 0008: Kafka in each cloud, which topics cross clouds, how they cross, over what network, and in what format.
- **Application.** 0009 to 0011: the app, its state and its model.
- **Operations.** 0012 to 0014: identity, delivery and monitoring.

Accepted decisions were confirmed when the design was agreed. Proposed decisions are the recommended default and are confirmed, changed or replaced before their phase starts (see [PLAN.md](../../PLAN.md)).

## Adding a decision

1. Copy [template.md](template.md) to `NNNN-short-title.md` with the next free number.
2. Write it with status `Proposed`.
3. Add a row to the table above in the same change.
4. When it is agreed, set the status to `Accepted`. To change an Accepted decision, write a new ADR and mark the old one `Superseded by NNNN`.
