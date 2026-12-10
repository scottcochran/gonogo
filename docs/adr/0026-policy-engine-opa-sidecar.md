# 0026. Policy engine: an OPA sidecar asked at fixed decision points

- Status: Proposed
- Date: 2026-12-10

## Context

The requirement puts policy in Open Policy Agent (OPA): the system prompt, prompt guardrails, required sources, the thresholds for each verdict, and emergency planning.

Policy written as rules, separate from the app, can be read by someone who is not a programmer, tested as a table, and changed without touching the pipeline ([0018](0018-assessment-graph.md)). That only holds if the app asks policy at known points and cannot go on without an answer.

Three facts about OPA shape the design:

- OPA is a separate process, asked over HTTP. If it does not answer, the app must do something.
- A rule whose conditions do not match is undefined, and a query for it returns no result at all.
- `opa run` has no option to switch off built-in functions. The capabilities file that does so is accepted by `opa check`, `opa build`, `opa eval` and `opa test`, not by the server.

## Decision

**OPA runs as a sidecar in every `api` and `worker` pod,** listening on localhost only. The image is the upstream `openpolicyagent/opa`, pinned in `platform/versions.yaml` ([0013](0013-delivery-one-image-one-chart-manual-helm.md)). It loads one bundle from disk ([0027](0027-policy-bundle-as-a-second-image.md)).

**The app asks at seven fixed points.** Each is one Rego package with one documented input and one output document, with a JSON Schema in `policy/schemas/`.

| Point | Package | Decides |
| --- | --- | --- |
| Admission | `langchain_cloud.admission` | Whether a request is taken: quotas, scope, size, the emergency check. Returns the profile's limits and margins ([0017](0017-plan-model-and-assessment-envelope.md), [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)) |
| Prompt | `langchain_cloud.prompt` | The prompt for a role and profile ([0028](0028-prompts-and-guardrails-as-policy.md)) |
| Source plan | `langchain_cloud.sources.plan` | Which sources to ask, and how each is required ([0029](0029-source-requirements-policy.md)) |
| Sufficiency | `langchain_cloud.sources.sufficiency` | Whether each domain has enough |
| Verdict | `langchain_cloud.verdict` | The class and conditions ([0030](0030-verdict-thresholds.md)) |
| Emergency plan | `langchain_cloud.emergency` | What the plan must contain, and whether it does ([0031](0031-emergency-planning-policy.md)) |
| Release | `langchain_cloud.release` | Whether a briefing may be shown ([0028](0028-prompts-and-guardrails-as-policy.md)) |

**One query, one complete answer.** The app asks for a whole decision document, never for single rules it then combines. Every decision document has a `default`, so an answer always exists.

**Decisions are repeatable.** The current time is passed in as `input.now`. Policy does not call the clock, the network or a random source. A capabilities file that leaves out those built-ins is applied by `opa check` in `scripts/check.sh`, so a bundle that uses them does not build.

**Fail closed.**

| Failure | Result |
| --- | --- |
| OPA not reachable, or slow past a short limit | The call fails. No retry with a different answer |
| No result, or one that does not match the output schema | Treated as failure |
| The policy digest is not the one the pod expects ([0027](0027-policy-bundle-as-a-second-image.md)) | The pod is not ready |
| Any of these during a run | The run ends as failed with reason `policy-unavailable`. The user sees the fixed emergency guidance and is told no assessment was made |

There is no fallback to the model's judgement, and no cached decision.

**The API is read-only.** OPA's authorisation policy allows data queries and health checks only. Policy and data cannot be changed over the API.

**Decision logs go to the container's output** and from there to the cloud's log service ([0014](0014-observability-baseline.md)). A mask rule removes the input, which holds the plan ([0039](0039-privacy-and-retention.md)). What remains is the decision id, the package, the result and the policy digest. Each briefing records its decision ids ([0020](0020-briefing-contract.md)).

## Consequences

- Every rule that governs a briefing is in one place, with a test beside it.
- The app has no local network hop to fail across, and OPA shares the pod's fate: if the sidecar is down, the pod is not ready.
- The app must build input documents carefully. A missing field is the commonest way to get a wrong answer from a correct policy, so inputs are validated against their schema before the call.
- Built-ins cannot be switched off in the running server. The build-time check and the read-only API together are the control. A bundle from our own registry is the only policy the server ever loads.
- Each pod carries one more container, small in memory.

## Decided against

- **Rules in Python.** Faster to write, but policy would be code again: no separate review, no table tests a non-programmer can read.
- **One central OPA service per cluster.** A network dependency on every decision, and one failure stops every pod.
- **OPA compiled to WebAssembly and run inside the app.** No sidecar, but a second runtime in the app and fewer built-ins. Revisit if the sidecar's latency or memory matters.
- **Gatekeeper.** It applies OPA to Kubernetes admission, a different job.
- **Amazon Verified Permissions or Cedar.** One cloud's service, and a language aimed at authorisation, not at thresholds over data.
- **A managed guardrail service in each cloud.** Three products with different behaviour ([0011](0011-model-access-claude-per-cloud.md): "The app uses only what all three offer").

## Open questions

- Which readiness probe shows that a bundle loaded from disk is active. To be tested on the pinned version.
- Whether OPA's issue on capabilities for `opa run` is resolved, which would add a run-time control.
- Decision latency under load, with the largest input (a full ledger of findings).

## References

- Open Policy Agent documentation: deployment, REST API, decision logs, security, built-in functions
- [0013](0013-delivery-one-image-one-chart-manual-helm.md), [0018](0018-assessment-graph.md), [0027](0027-policy-bundle-as-a-second-image.md), [0028](0028-prompts-and-guardrails-as-policy.md), [0029](0029-source-requirements-policy.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md)
