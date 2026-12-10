# app

The LangGraph multi-agent application. Python 3.13, uv, FastAPI, LangGraph with the Postgres checkpointer. Built in phase 4.

So far only [`schemas/`](schemas/README.md) exists: the plan, the finding, the briefing and the suggested labels, written in phase 7.

One image, two roles selected by the first argument:

- `api`: accepts runs, serves the read model and SSE event streams.
- `worker`: consumes run requests, runs the supervisor graph, publishes run events.

Planned layout: the graph, a model factory that hides which cloud's Claude endpoint is used, Kafka producer and consumer wrappers that apply the CloudEvents envelope, and `schemas/events/` with one JSON Schema per event type, beside the document schemas already in [`schemas/`](schemas/README.md).

Governed by [0008](../docs/adr/0008-event-envelope-cloudevents-json.md), [0009](../docs/adr/0009-langgraph-app-shape.md), [0010](../docs/adr/0010-agent-state-per-cloud-checkpointer.md) and [0011](../docs/adr/0011-model-access-claude-per-cloud.md).

What the application does is decided in [0016](../docs/adr/0016-the-application-plan-risk-briefings.md): it turns a plan into a risk briefing. Read these before changing the graph or its data:

- The plan and envelope ([0017](../docs/adr/0017-plan-model-and-assessment-envelope.md)), the graph ([0018](../docs/adr/0018-assessment-graph.md)), findings ([0019](../docs/adr/0019-findings-in-cap-vocabulary.md)) and the briefing ([0020](../docs/adr/0020-briefing-contract.md)). Their schemas are in [`schemas/`](schemas/README.md).
- Source access ([0022](../docs/adr/0022-source-access-cache-and-evidence.md)) and the rules for reading fetched text ([0023](../docs/adr/0023-fetched-text-is-untrusted-data.md)).
- The policy decision points the app must ask ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). The app holds no prompt text and no thresholds.
- What may leave the home cloud ([0039](../docs/adr/0039-privacy-and-retention.md)), and the tests a change must pass ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)).
