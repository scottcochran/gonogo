# 0044. Build the app locally before the rest of the sources

- Status: Accepted. Where a local run's sources answer from is narrowed by [0045](0045-a-local-run-may-ask-the-live-sources.md): the live sources, by a switch
- Date: 2026-12-11

## Context

The plan builds the advisory application in phases 7 to 12, in order. Phase 7, the contracts and the policy, is done. Phase 8, the sources, is under way. Seven of the 23 sources it can ask are read end to end, and its plan still holds the remaining sources, the facility sources, the baselines, the checks on extracted text and the script that asks every source once. Each source has taken a pull request of its own, and some have needed an ADR.

Nothing yet shows the application working as a whole. No graph exists, and no web code. The project owner wants the graph and the web app built next, and the rest of the sources later.

Phases 9 to 12 are marked done only when each works in all three clouds. Phases 2 to 6 are not built: no Kafka, no mesh, no deployed app, no Postgres and no model access through the clouds. Phase 1 was applied and torn down.

What is already settled bears on a build with no cloud:

- The plan's schema lets a place be a point or an area with no name, and a route be drawn by hand ([0017](0017-plan-model-and-assessment-envelope.md)). So a plan can be made without the router and gazetteer of [0024](0024-geocoding-and-routes-on-open-data.md).
- Admission already has a speech stop. A request with a recording is refused while it is set, and a typed one is not ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)). Speech can be absent with no change to policy.
- [0011](0011-model-access-claude-per-cloud.md) names the Anthropic API as the fallback when a cloud's own endpoint cannot be used.
- Policy fails closed. A required source that does not answer makes its domain insufficient, and a missing part of the emergency plan makes the verdict `insufficient-information` ([0029](0029-source-requirements-policy.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md)).

## Decision

**The graph and the web app are built next, on one machine. The rest of the sources and speech wait.**

| Order | Phase | What is built now |
| --- | --- | --- |
| 1 | 9, the assessment graph | The pipeline of [0018](0018-assessment-graph.md), run locally against recordings |
| 2 | 11, the web app | The web app of [0032](0032-web-app-served-by-the-api.md), run locally against the graph, with places marked by hand |
| 3 | Chosen then | Phase 10 (routes), the rest of phase 8, or phases 2 to 6. The project owner chooses when phase 11 is built |
| Last | 13, speech | Moved out of phase 12, after every other phase |

**Each of phases 9 and 11 is built locally, and done in the clouds.** As phase 8 already is, each has two marks. Built: it works on one machine and `scripts/check.sh` tests it. Done: the phase's own test in all three clouds, which waits for phases 2 to 6.

**On one machine, each cloud part has a stand-in behind the same interface.** The code that runs in the clouds is the code that runs locally. Only what it is given changes.

| Part | In each cloud | Locally |
| --- | --- | --- |
| api and worker | Two roles, with Kafka between them ([0009](0009-langgraph-app-shape.md)) | Both roles in one process. Run requests and events go through a queue in memory |
| Checkpointer | Postgres ([0010](0010-agent-state-per-cloud-checkpointer.md)) | SQLite, in a file outside the repository |
| Model | Each cloud's endpoint, by workload identity ([0011](0011-model-access-claude-per-cloud.md)) | The Anthropic API, with a key from the environment. The tests use a fake model with written answers and call no model |
| Policy | An OPA sidecar ([0026](0026-policy-engine-opa-sidecar.md)) | OPA run locally from `policy/bundle`, asked the same seven decisions |
| Sources | Asked live, through the cache ([0022](0022-source-access-cache-and-evidence.md)) | Recordings and fixtures written by hand, through the same adapters. A source with neither is `unreachable` |
| Places and routes | The router and the gazetteer ([0024](0024-geocoding-and-routes-on-open-data.md)) | The user marks each place on the map and draws each route. A place given only by name is not located, and the user is asked to mark it |
| Speech | [0035](0035-speech-whisper-and-kokoro-in-each-cluster.md) | None. The web app offers no microphone, and the speech stop stays set |

**The rest of phase 8 is paused, with its plan kept.** Plan pull requests 7b to 12 of phase 8 are not built until the project owner picks phase 8 again. That includes the facility sources, the baselines and the checks on extracted text. The seven sources that are read stay in `scripts/check.sh`.

**The extract step waits for its checks.** None of the seven sources read gives free text that becomes a finding. So the graph's specialists fetch and map, and the step that extracts findings from free text ([0023](0023-fetched-text-is-untrusted-data.md)) is not built until the checks on extracted text are.

**Speech moves to a phase of its own, phase 13, built last.** Phase 12 keeps its drills. [0035](0035-speech-whisper-and-kokoro-in-each-cluster.md) stays Proposed and is not confirmed until phase 13.

## Consequences

- The application can be seen working, end to end, before any cloud is applied again. Nothing built in this order costs money to run, except the calls to the model.
- **No plan can get `proceed` yet.** The profiles require sources that are not read and facilities that are not found, so each domain short of a source is insufficient and the emergency plan lacks its facilities. A run ends `insufficient-information`, or `do-not-proceed` when a finding blocks it. This is policy failing closed, as designed, and the web app must show it as plainly as any other verdict. `proceed` becomes reachable as the sources come back.
- The web app's Confirm screen is built for places marked by hand. When the router arrives, a typed place is located and a route is offered, and the screen changes.
- A model key is needed on the machine that runs the app, held in `.env`, which is never committed ([0012](0012-identity-and-secrets.md)). The tests need none.
- The in-memory queue and SQLite are stand-ins for test and development only. Every cloud test of phases 4, 5, 9 and 11 still applies when those phases are done.
- The cost estimate, the `services` node pool and the speech server image are not needed until later. The open decisions about them stay open.

## Decided against

- **Phases 2 to 6 first, in their order.** The clouds cost money while they run, and the application would still not be seen working for several phases. Revisit if the graph needs something a stand-in cannot give.
- **Finishing phase 8 first.** About sixteen sources and the facilities remain, a pull request or more each. Revisit if the briefings shown are too thin to judge the graph or the web app by.
- **Routes before the web app.** The router and gazetteer of [0024](0024-geocoding-and-routes-on-open-data.md) are a phase of their own, with large data to build. The plan's schema already lets a person mark places and draw routes, so the web app need not wait.
- **Keeping the checks on extracted text in phase 9.** No source read so far needs them.
- **Dropping speech.** It stays in the design, built last. [0016](0016-the-application-plan-risk-briefings.md) and [0032](0032-web-app-served-by-the-api.md) already treat voice as an addition to a page that works by keyboard, touch and screen.

## Open questions

- Which phase comes after phase 11: routes, the rest of the sources, or the clouds.
- Which ADRs are confirmed before each local build. Phase 9 named 0040, and phase 4 named 0008, 0009, 0016, 0018 and 0039. Phase 11 named 0032, 0033, 0034, 0036, 0037 and 0038. Those that speak only of the clouds, such as the public entry of 0033, may wait for the cloud test.
- Where the map tiles come from on one machine, given that [0036](0036-maps-maplibre-and-pmtiles.md) keeps them in each cloud's object storage. Settled in phase 11.

## References

- [0009](0009-langgraph-app-shape.md), [0010](0010-agent-state-per-cloud-checkpointer.md), [0011](0011-model-access-claude-per-cloud.md): the app, its state and its model in the clouds.
- [0017](0017-plan-model-and-assessment-envelope.md), [0018](0018-assessment-graph.md): the plan and the graph.
- [0023](0023-fetched-text-is-untrusted-data.md), [0024](0024-geocoding-and-routes-on-open-data.md): extraction, and the router and gazetteer.
- [0032](0032-web-app-served-by-the-api.md), [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md), [0035](0035-speech-whisper-and-kokoro-in-each-cluster.md): the web app, its stops, and speech.
- [PLAN.md](../../PLAN.md): the phases.
