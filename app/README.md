# app

The LangGraph multi-agent application. Python 3.13, uv, FastAPI, LangGraph with the Postgres checkpointer. Built in phase 4.

One image, two roles selected by the first argument:

- `api`: accepts runs, serves the read model and SSE event streams.
- `worker`: consumes run requests, runs the supervisor graph, publishes run events.

Planned layout: the graph, a model factory that hides which cloud's Claude endpoint is used, Kafka producer and consumer wrappers that apply the CloudEvents envelope, and `schemas/events/` with one JSON Schema per event type.

Governed by [0008](../docs/adr/0008-event-envelope-cloudevents-json.md), [0009](../docs/adr/0009-langgraph-app-shape.md), [0010](../docs/adr/0010-agent-state-per-cloud-checkpointer.md) and [0011](../docs/adr/0011-model-access-claude-per-cloud.md).
