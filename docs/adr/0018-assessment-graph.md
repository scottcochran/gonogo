# 0018. Assessment graph: a fixed pipeline around specialist agents

- Status: Accepted
- Date: 2026-12-10

## Context

[0009](0009-langgraph-app-shape.md) decided that a supervisor graph with specialist agents as subgraphs runs in one worker process, and left the specialists to the application. It also left open how an interrupted run is resumed.

The usual supervisor is a model that chooses which agent to call next. That fits open-ended tasks. It does not fit this one. Policy says which sources are required ([0029](0029-source-requirements-policy.md)); a model that decides what to ask could decide not to. Policy sets the verdict ([0030](0030-verdict-thresholds.md)); a model that weighs findings could weigh them differently each time.

What a model is needed for is narrower: understanding a request in plain language, reading prose from sources, and explaining a result.

## Decision

**The graph is a fixed pipeline. The order is code, not a model's choice.**

| Stage | Done by | Does |
| --- | --- | --- |
| Admit | Policy | Quotas, scope, and the emergency check ([0031](0031-emergency-planning-policy.md), [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)). Asked again once the plan exists, for the profile's limits and margins, and once the envelope exists, for its size ([0026](0026-policy-engine-opa-sidecar.md)) |
| Intake | Model, then the user | Turns the request into a plan ([0017](0017-plan-model-and-assessment-envelope.md)). Interrupts to ask for what is missing |
| Route | Code, then the user | Geocodes and routes ([0024](0024-geocoding-and-routes-on-open-data.md)). Interrupts for the user to confirm the route. Until the router exists, each place is marked and each route drawn by the user ([0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)) |
| Envelope | Code | Builds the envelope from the plan and policy margins |
| Source plan | Policy | Lists the sources to ask ([0029](0029-source-requirements-policy.md)) |
| Fan-out | Specialists, in parallel | One subgraph per domain fetches and extracts |
| Sufficiency | Policy | Judges what came back, per domain |
| Emergency plan | Code and policy | Builds the egress options, facilities and numbers, and checks the required parts ([0031](0031-emergency-planning-policy.md)) |
| Verdict | Policy | Sets the class and conditions ([0030](0030-verdict-thresholds.md)). Reads the sufficiency and emergency decisions |
| Triggers | Code | Writes one turn-back trigger for each condition on the verdict ([0031](0031-emergency-planning-policy.md)) |
| Narrate | Model | Writes the summary from findings and the verdict |
| Release | Policy | Checks the briefing before it is shown ([0028](0028-prompts-and-guardrails-as-policy.md)) |
| Package | Code | Stores the briefing ([0020](0020-briefing-contract.md)). A run that took the emergency path, or that policy could not assess, is packaged too, with what it had gathered |

**Seven specialists, one per domain:** advisories, weather, hazards, access and traffic, health, security, and seasonal and historical ([0025](0025-seasonal-and-historical-baselines.md)). Each is a subgraph with the same two steps: fetch its sources through adapters ([0022](0022-source-access-cache-and-evidence.md)), then extract findings from any free text ([0023](0023-fetched-text-is-untrusted-data.md)). They run in parallel and return findings ([0019](0019-findings-in-cap-vocabulary.md)). A specialist that fails returns its sources as `unreachable`; it does not stop the others.

**Four model roles,** each with its own prompt from policy ([0028](0028-prompts-and-guardrails-as-policy.md)) and its own model setting ([0011](0011-model-access-claude-per-cloud.md)):

| Role | Tools | Model |
| --- | --- | --- |
| `intake` | None | A smaller model |
| `extract` | None | A smaller model |
| `classify` (guardrail signals) | None | A smaller model |
| `narrate` | None | The default model |

No model role has tools. Everything that reaches outside the process is code called by the pipeline. The smaller model for a role is confirmed by the evaluation suites before it is used ([0040](0040-evaluation-scenarios-and-policy-tests.md)). Until then every role uses the default model, with its own `effort`.

**Each role answers in a fixed shape.** Each has a JSON Schema in `app/schemas/roles/`, and the model is asked for output in that shape. An answer that does not match it fails the step, as a refusal does ([0028](0028-prompts-and-guardrails-as-policy.md)).

| Role | Answers with |
| --- | --- |
| `intake` | The plan as far as the request gives it, which may be incomplete, and suggested labels |
| `extract` | Candidate findings, each with its quote ([0023](0023-fetched-text-is-untrusted-data.md)), and suggested labels |
| `classify` | A confidence for each label it was asked about |
| `narrate` | The summary as sentences, each with the ids of the findings it cites, the verdict class and conditions it states, and suggested labels. Code joins the sentences into the briefing's summary after release has checked them |

**What code reports to the emergency check.** Code builds the plan; policy judges it ([0031](0031-emergency-planning-policy.md)). Code reports only what a source or the plan establishes.

| Part | Code reports |
| --- | --- |
| A way out | Each route the user confirmed, primary first. It is reported `open` only when a source that speaks for access and traffic answered for it and nothing it reported closes it, and `lost` when a finding closes it. Otherwise it is not said to be open, and policy counts it as missing. A way out is never assumed open |
| Facilities | Those found by the facility sources, with their source and when they were retrieved. None, while no facility source is read |
| The country | The destination's country, from the outline that holds its point, using the outlines kept for the sources ([0021](0021-source-registry.md)) |
| Check-in times | From the window and the profile's longest gap, which admission returns at the plan stage |
| Communications | That a source reported a gap in coverage, or that nothing is known |

**Any role may suggest a negative label; the pipeline acts on it, not the model** ([0028](0028-prompts-and-guardrails-as-policy.md)). The output of `intake`, `extract` and `narrate` has an optional list of suggested labels. When one is present, the pipeline sends the same text to `classify` and passes the answer, with the suggestion, to the decision point that owns the label:

| Label suggested on | Goes to | Possible outcome |
| --- | --- | --- |
| The user's request | Admission, asked again | The emergency path ([0031](0031-emergency-planning-policy.md)), a refusal, or no change |
| Fetched text | A count against the source ([0023](0023-fetched-text-is-untrusted-data.md)) | No change to the user's run |
| The narrated summary | Release | The summary is withheld, or no change |

Only a policy decision changes the path of a run. A suggestion by itself changes nothing.

**Interrupts and resume.** This settles [0009](0009-langgraph-app-shape.md)'s open question. A stage that needs the user raises a LangGraph interrupt; the worker checkpoints and publishes `agent.run.interrupted.v1`. The web app shows the question. The answer goes to `POST /threads/{id}/resume`, which publishes a resume request on `local.agent.run-requests.v1`. A worker in the home cloud resumes from the checkpoint ([0010](0010-agent-state-per-cloud-checkpointer.md)).

**Events.** Each stage publishes `agent.step.completed.v1` with its name, duration and counts, and nothing of the content ([0039](0039-privacy-and-retention.md)). The web app shows progress from these.

**A run has a deadline.** It is policy data, `run.deadline_seconds` in the limits table, one value for every profile, returned by admission at the plan stage. It counts from the start of the fan-out; time spent waiting for the user is not in it. Sources that have not answered by then are `unreachable`, and the run completes with what it has.

## Consequences

- The same request takes the same path every time. A run can be replayed from recorded sources and must give the same verdict ([0040](0040-evaluation-scenarios-and-policy-tests.md)).
- The model cannot skip a required source or soften a verdict, because it is never asked to decide either.
- A model that notices something wrong has a way to say so, at any stage, without being given the power to act on it. Each suggestion costs one classifier call.
- Most model calls are small extraction calls, which a cheaper model can do. This matters for a public app on a small budget ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)).
- The graph is less flexible than a model supervisor. A new kind of question needs a new stage, in code.
- "Multi-agent" here means specialists with narrow jobs, not agents negotiating.

## Decided against

- **A model supervisor that picks agents and tools.** It can skip what policy requires. Revisit for a follow-up mode that answers questions about a finished briefing.
- **One agent with every source as a tool.** One long context where any fetched text can steer every later step ([0023](0023-fetched-text-is-untrusted-data.md)).
- **Specialists as separate services.** Already decided against in 0009.
- **Letting specialists call each other.** Findings from one domain rarely change what another should fetch; where they do, the source plan is the place to say so.

## Open questions

- Whether a second pass is needed when one domain's findings widen the envelope, such as a closure that forces a longer route. Not in version 1: a run has one pass.
- Whether follow-up questions about a briefing are in scope. Not in version 1.
- Whether the deadline should differ by profile. One value for all, for now.

## References

- LangGraph documentation: subgraphs, parallel branches, interrupts, persistence
- [0009](0009-langgraph-app-shape.md), [0010](0010-agent-state-per-cloud-checkpointer.md), [0011](0011-model-access-claude-per-cloud.md), [0022](0022-source-access-cache-and-evidence.md), [0023](0023-fetched-text-is-untrusted-data.md), [0026](0026-policy-engine-opa-sidecar.md), [0028](0028-prompts-and-guardrails-as-policy.md), [0031](0031-emergency-planning-policy.md)
