# 0009. LangGraph app shape: one image, api and worker roles

- Status: Proposed
- Date: 2026-12-09

## Context

The same multi-agent application runs in all three clouds. It is built with LangGraph: a graph of nodes, some of them agents that call a model and tools, with state checkpointed after each step ([0010](0010-agent-state-per-cloud-checkpointer.md)).

There are two places Kafka could sit:

1. **Between agents.** Each agent is a separate service; the supervisor sends work to agents over topics and collects results.
2. **Around the graph.** The whole graph runs in one process. Kafka carries requests into it and events out of it.

LangGraph already orchestrates agents within a graph: routing, parallel branches, retries, interrupts for human input, and checkpoints. Putting Kafka between agents duplicates that, adds a network hop and a serialisation step to every agent call, and splits one run's state across services.

The cross-cloud requirement is about visibility, not execution: each cloud should see what every agent did in every cloud.

## Decision

**One image, two roles.** The image `agents` is built from `app/` (Python 3.13, uv, FastAPI, LangGraph). Its first argument selects the role, as multi-cloud's example app does with `job`.

| Role | Runs as | Does |
| --- | --- | --- |
| `api` | Deployment, 2 replicas, behind a Service and the public gateway ([0033](0033-public-entry-and-client-side-cloud-selection.md)) | `POST /runs` creates a thread id and publishes a request. `GET /runs/{id}` and `GET /runs/{id}/events` (SSE) read the read model. `GET /threads/{id}` reads checkpointed state when the thread lives in this cloud. `POST /threads/{id}/resume` continues an interrupted run ([0018](0018-assessment-graph.md)). It also serves the web app ([0032](0032-web-app-served-by-the-api.md)) |
| `worker` | Deployment, scaled on consumer lag | Consumes run requests, runs the graph to completion or to an interrupt, and publishes lifecycle events |

**Topics** ([0005](0005-topic-classes-local-and-shared.md)):

| Topic | Producer | Consumer |
| --- | --- | --- |
| `local.agent.run-requests.v1` | api | worker (group `<cloud>.agents.worker`) |
| `shared.agent.run-events.v1` | worker | api read model in every cloud (group `<cloud>.agents.read-model`), subscribed to the local topic and its two remote copies |
| `local.agent.dead-letter.v1` | worker, read model | Operators |

Events on `shared.agent.run-events.v1` (types per [0008](0008-event-envelope-cloudevents-json.md)): `agent.run.started.v1`, `agent.step.completed.v1` (one per graph node that finishes), `agent.run.interrupted.v1`, `agent.run.completed.v1`, `agent.run.failed.v1`. Events carry lifecycle, timings and counts, never a step's output or anything a user wrote ([0039](0039-privacy-and-retention.md)).

**The graph.** A supervisor graph with specialist agents as subgraphs, all in one worker process. The specialist set is the application's business, not this ADR's: see [0016](0016-the-application-plan-risk-briefings.md) and [0018](0018-assessment-graph.md). The graph is defined once in `app/` and is identical in every cloud. Only model access differs ([0011](0011-model-access-claude-per-cloud.md)).

**Read model.** The api's read-model consumer writes run events into a Postgres table keyed by event id ([0008](0008-event-envelope-cloudevents-json.md)), so each cloud can list runs from all three clouds. It does not need order between clouds. Within one run, events arrive in order because they share a key and an origin. The list across clouds is for operators. A user reads one run, with its token ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)).

**Where a run executes.** In the cloud that received the request. There is no global load balancer and no cross-cloud routing of requests. Each cloud's api is reached at its own address.

## Consequences

- One codebase and one image. Deployment differs per cloud only in Helm values.
- An agent-to-agent call costs nothing beyond the model call. A run is debugged in one process with one checkpoint history.
- Scaling is per worker, not per agent. A graph with one slow specialist scales as a whole.
- Every cloud sees every run's progress within the MM2 lag. Continuing a thread that lives in another cloud is not possible ([0010](0010-agent-state-per-cloud-checkpointer.md)).
- Workers hold a Kafka consumer group and must shut down cleanly (finish or checkpoint the current step, commit, leave the group) to avoid duplicate runs on rebalance. A run request is processed at least once; the worker checks the thread's checkpoint before starting, so a redelivered request resumes rather than restarts.

## Decided against

- **One Kafka-connected service per agent.** Duplicates LangGraph's orchestration, adds latency and splits state. Revisit if one agent needs different hardware (a GPU) or a different language.
- **LangGraph Platform (LangSmith Deployment), self-hosted.** It provides a server, task queue and persistence, but its self-hosted form needs a licence and brings its own Postgres and Redis per deployment, and its model of a deployment is one region. The OSS `langgraph` library with `langgraph-checkpoint-postgres` and a small FastAPI server is enough.
- **Synchronous runs inside the api request.** Long agent runs exceed load balancer timeouts, and a restart loses the run. The queue decouples them; SSE gives the same interactive feel.
- **Running each request in all three clouds.** Triples model cost for no benefit.

## Open questions

- Whether the read model needs history beyond the topic's retention.
- KEDA for scaling workers on consumer lag, or a fixed replica count for the sandbox.

## References

- LangGraph documentation: multi-agent systems, persistence, interrupts
- [0005](0005-topic-classes-local-and-shared.md), [0008](0008-event-envelope-cloudevents-json.md), [0010](0010-agent-state-per-cloud-checkpointer.md), [0011](0011-model-access-claude-per-cloud.md), [0013](0013-delivery-one-image-one-chart-manual-helm.md)
- The application built on this shape: [0016](0016-the-application-plan-risk-briefings.md), [0018](0018-assessment-graph.md), [0033](0033-public-entry-and-client-side-cloud-selection.md), [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md), [0039](0039-privacy-and-retention.md)
