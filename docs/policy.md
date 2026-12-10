# Policy: how it is built, and its contract with the app

The application turns a plan into a briefing with a verdict. Policy decides that verdict, not the model ([0030](adr/0030-verdict-thresholds.md)). This document explains how the policy is put together and what the app and the policy promise each other.

It is an explanation, not a decision. The decisions are in ADRs [0026](adr/0026-policy-engine-opa-sidecar.md) to [0031](adr/0031-emergency-planning-policy.md). The rules for working in `policy/` are in [policy/README.md](../policy/README.md).

## What exists

Policy is built in phase 7 ([PLAN.md](../PLAN.md)), one part at a time. This table is updated by each change.

| Part | State |
| --- | --- |
| Pinned OPA and Regal, the allowed built-ins, the checks in `scripts/check.sh` | Built |
| The level comparison, the level orders, the shared vocabulary | Built |
| The bundle build and the policy digest | Built |
| The contract version | Built, at 1 |
| The plan, finding, briefing and suggested-label schemas ([app/schemas](../app/schemas/README.md)) | Built |
| The check that the schemas' lists of names match the vocabulary | Built |
| The source plan and the sufficiency check, with their input and output schemas and golden cases | Built |
| The emergency plan check, with its schemas and golden cases | Built |
| The emergency tables for the five profiles, the emergency numbers, and the first fixed sentences | Built. The values and the wording are provisional |
| Source requirements for the five profiles, the lead-time horizons, and a registry of sources written by hand | Built. The values are provisional |
| The other four decision points: admission, prompt, verdict, release | To come |
| Thresholds, margins, prompts, and the rest of the fixed text | To come |
| The OPA sidecar in the pod, and the app code that asks it | To come, with the app |

## The parts

Open Policy Agent (OPA) evaluates rules written in Rego over data. The policy is one bundle of both.

| Part | What it is | Where |
| --- | --- | --- |
| Data tables | The numbers and names: level orders, thresholds, margins, required sources, prompts. One YAML file per table. The directory is the address: `scales/data.yaml` is read as `data.langchain_cloud.scales` | `policy/bundle/langchain_cloud/<table>/` |
| Rules | The logic that reads the tables and decides. One Rego package per decision point | `policy/bundle/langchain_cloud/<name>/` |
| Shared logic | Written once and used by every rule. So far: the comparison of CAP levels, the reading of lead times and requirement rows, the lookup of emergency numbers, and units | `policy/bundle/langchain_cloud/lib/` |
| Tests | Beside the code they test, in `_test.rego` files. Left out of the built bundle | The same directories |
| Fixtures | Recorded inputs and the decisions expected for them. A second bundle, never shipped | `policy/testdata/` |
| Schemas | The shape of the data, and of every question and answer | `policy/schemas/` |

A change to a threshold is a change to a data table. It needs no new rule and no app release.

## How a decision is written

Every decision point is one package with one rule, named `decision`. All seven follow the same pattern. This is the verdict's:

```rego
default decision := {"class": "insufficient-information", "rules": ["verdict.default"]}

decision := negative if {
	count(blockers) > 0
} else := insufficient if {
	count(shortfalls) > 0
} else := positive if {
	# every condition for a positive verdict, stated here
}
```

Three properties matter.

- **There is always an answer, and the fallback is the cautious one.** In Rego, a rule whose conditions do not match is not false. It is absent. Without the `default`, a gap in the rules would return nothing, and code that reads nothing as "no objection" would be a disaster.
- **The order is in the code.** The `else` chain tries negative first, then insufficient, then positive.
- **Nothing falls through to positive.** The positive branch states every one of its own conditions. It does not rely on the branches above it having stayed silent.

Levels are compared in one place, [`lib/levels`](../policy/bundle/langchain_cloud/lib/levels/levels.rego). Severity, urgency and certainty are ordinal: a level's rank is its position in a list, lowest first. `Unknown`, a misspelt level and a missing level have no rank. They are never below a threshold and never at or above one, so a finding that cannot be placed can never count as harmless.

## The seven decision points

The app asks policy at seven fixed points in a run ([0026](adr/0026-policy-engine-opa-sidecar.md)).

| Point | Package | Decides | Answer when no rule gives one |
| --- | --- | --- | --- |
| Admission | `langchain_cloud.admission` | Whether a request is taken: quotas, size, scope, the emergency check. Asked three times, as the request, the plan and the envelope become known | Refuse |
| Prompt | `langchain_cloud.prompt` | The prompt text for a model role and a profile | No prompt. The step fails |
| Source plan | `langchain_cloud.sources.plan` | Which sources to ask, and how each is required | No plan. The run fails |
| Sufficiency | `langchain_cloud.sources.sufficiency` | The status of each source, and whether each domain has enough | Not sufficient |
| Emergency plan | `langchain_cloud.emergency` | What the emergency plan must contain, and whether it does | Not complete |
| Verdict | `langchain_cloud.verdict` | The class, the conditions, and when the verdict expires | `insufficient-information` |
| Release | `langchain_cloud.release` | Whether a briefing may be shown | Withhold |

## What stops a bad policy from being built

`scripts/check.sh` runs these on every change, with no cloud credentials.

| Check | Stops |
| --- | --- |
| The built-in allowlist, [`capabilities.allow`](../policy/capabilities.allow) | A rule that reads the clock, the network or a random source, or that prints. It does not compile. The running OPA server cannot switch built-ins off, so this build-time check is the control |
| Strict compile, with each package's input schema | A rule that reads a field the schema does not have, such as a misspelt one. Each decision point brings its schema with it |
| The negation rule | `not` over a comparison of a missing field. Rego makes that undefined, not true, which would silently drop a finding with no level. Rules use set membership instead |
| Expected values typed out in tests | A table change that no test notices. A test never reads the table it tests |
| The completeness check, `cells_test.rego` | A table cell with no test. A table test with no cases passes in OPA |
| Full coverage | A line of a rule that no test runs |
| The data schema, applied to the built bundle | A table with no declared shape, or a YAML value that was read as something else |
| Golden cases, checked against each point's schemas | A gap in the rules. The default answer must go with an input the schema rejects, and with no other |
| Canary tests | A change in OPA's own behaviour when the pinned version moves |

## The contract with the app

The app and the policy are two images, built and deployed separately ([0027](adr/0027-policy-bundle-as-a-second-image.md)). They agree on five things.

| Agreement | What it says | Where it lives |
| --- | --- | --- |
| The question | The app asks for `data.langchain_cloud.<package>.decision` and gets one whole document back. It never asks for single rules and combines them | The seven packages |
| The shapes | Each decision point has one input schema and one output schema | `policy/schemas/decisions/` |
| The names | Profiles, verdict classes, source statuses and the rest are spelt once. The schemas' lists of names must match them, and [`scripts/check-schemas.py`](../scripts/check-schemas.py) fails when one does not | [`vocabulary/data.yaml`](../policy/bundle/langchain_cloud/vocabulary/data.yaml) |
| The contract version | A number, raised when a schema changes in a way that breaks a caller | `data.langchain_cloud.contract.version` |
| The policy digest | A hash that names exactly which policy is loaded | `data.langchain_cloud.build.digest`, and the bundle's revision |

**The shapes are enforced from both sides.** The app validates its input against the schema before it asks, and the answer after. On the policy side, each package names its input schema, and the compile step then rejects a rule that reads a field the schema does not declare. A missing or misspelt field is the commonest way to get a wrong answer from a correct policy; this closes it at both ends.

**The app passes facts, never earlier decisions.** It keeps one set of facts that grows through the run, and sends each decision point the part that point's schema declares. The schemas are closed, so nothing else goes. The verdict reads the sufficiency and emergency decisions inside policy, so its schema includes the facts those two read. A field lost between two calls cannot change a verdict.

**The current time is an input.** The app passes `input.now`. Policy has no clock, so the same input always gives the same decision, and a decision can be replayed later.

**The digest and the contract version answer different questions.**

| | Policy digest | Contract version |
| --- | --- | --- |
| Changes when | Anything in the policy changes, even one threshold | A schema changes in a way that breaks a caller |
| Answers | Which policy produced this briefing? | Can this app talk to this bundle at all? |
| Recorded on | Every decision, briefing and run event | Checked at start only |

The digest is the SHA-256 of the bundle's source files, with tests left out. [`scripts/build-policy.sh`](../scripts/build-policy.sh) computes it and writes it into the bundle twice: as the manifest's revision, which OPA reports with each decision, and as a data document the app reads. It is not the image digest.

**At start, the app checks both.** If the digest is not the one the chart names, or the contract version is not the one the app was built for, the pod does not become ready. A new policy arrives as a new image and a rollout, never under a running pod, so a run finishes on the policy it started with.

## How the source decisions work

Two decision points share one table ([0029](adr/0029-source-requirements-policy.md)). For each profile, domain and lead time it lists rows: a requirement, the sources it names, the lowest authority that counts and the oldest result that counts.

**Lead time is per domain.** Each domain has a horizon in hours. A plan that starts at or inside it is `near` for that domain; beyond it, `far`. A plan five days ahead is near for weather and far for hazards and roads.

**The source plan** returns every source of every current row, in the table's order, with how it is required and how old its result may be. It also lists the link-only sources, which are shown to the user and never asked.

**The sufficiency check** is sent facts about each source and names its status from them.

| Status | When |
| --- | --- |
| `link-only` | The registry says so. Nothing reported of it matters |
| `not-covered` | The app says its coverage does not include the envelope |
| `stale` | It was reached, and its result is older than the strictest maximum age that applies: the registry's, and that of every current row that names it |
| `answered` | It was reached, the result is within age, and it reported findings |
| `empty` | The same, and it reported that there is nothing for the area |
| `unreachable` | Everything else: not reported, reported twice, not reached, a time that does not parse or lies after `now`, a source the registry does not have |

A source counts when it is `answered` or `empty` and has the authority its row asks for. A `required` row needs every source it names to count. A `one-of` row needs one. An `expected` source that does not count is listed as absent and fails nothing. The check walks the table, not the app's list, so a required source the app never mentions fails its domain.

The answer names each domain as sufficient or not, the rows that failed with the sources they are short of, every source's status for the briefing's ledger, and the sources relied on, whose ages bound how long the briefing is valid ([0020](adr/0020-briefing-contract.md)).

The default, not sufficient with no detail, is the answer when the input cannot be judged at all: a time that does not parse, or a profile the table does not have.

## How the emergency plan check works

Every briefing carries an emergency plan, whatever its verdict ([0031](adr/0031-emergency-planning-policy.md)). Code builds it. The emergency decision checks the parts that do not depend on the verdict, and the verdict then reads that answer. Each profile has a table of what its plan must contain.

| Part | The app reports | It is there when |
| --- | --- | --- |
| `egress-primary` | Each way out, as open or lost | A primary way out is open |
| `egress-alternate` | The same, and for an alternate whether it avoids the stretch of the primary most likely to close | An alternate is open and marked independent. A profile's table may not require one |
| `hospital`, `shelter`, `station` | Each facility found: its kind, distance, source and when its list was retrieved | One is within the row's distance, from a registry source that lists that kind with the authority the row asks for, retrieved within that source's maximum age. A kind the table does not require is still looked for |
| `numbers` | The destination's country, if known | Always, from the bundle's table: the country's own numbers, or those for an unknown place |
| `check-ins` | The check-in times, and the window | No stretch is longer than the profile's gap: from the window's start to the first, and between each, up to a last one at or after the window's end |

**A part is missing unless a rule establishes it.** A way out that is not said to be open is not open. A distance that is not a number is not near. A part the vocabulary names and no rule knows is always missing.

**Every way out lost is its own answer.** `egress_lost` is true when at least one way out was reported and all are lost. That makes the verdict negative ([0030](adr/0030-verdict-thresholds.md)). With no way out reported, none is known to be lost: the primary is missing, which makes the verdict insufficient.

**The answer carries the plan's fixed content.** It returns the emergency numbers and the fixed sentences that apply, word for word from the bundle. Coverage is said to be unknown unless a source reports gaps; no report is never read as good coverage. An incomplete plan carries its numbers and sentences all the same.

The default, not complete with no detail, is the answer when the input cannot be judged at all: a profile the table does not have, or a time that does not parse.

## A run, in order

| Step | Asked | With |
| --- | --- | --- |
| 1 | Admission, stage `request` | The size of the request, the quota counts, and the guardrail signals |
| 2 | Prompt | The model role and the profile. Asked before each model step |
| 3 | Admission, stage `plan` | The plan's profile and travel modes. Returns the limits and margins |
| 4 | Admission, stage `envelope` | The envelope's size |
| 5 | Source plan | The profile and the time until the plan starts |
| 6 | Sufficiency | The facts about each source asked: covered, reached, when fetched, what it reported |
| 7 | Emergency plan | Each way out as open or lost, the facilities found, the country, and the check-in times |
| 8 | Verdict | The findings. It reads decisions 6 and 7 itself |
| 9 | Release | The checks made on the finished briefing, and the guardrail signals |

## When the contract is broken

Policy fails closed ([0026](adr/0026-policy-engine-opa-sidecar.md), [0030](adr/0030-verdict-thresholds.md)).

| Failure | Result |
| --- | --- |
| The wrong digest or contract version at start | The pod is not ready. No run starts on it |
| OPA does not answer, or answers too slowly | The call fails. There is no retry with a different answer, and no cached decision |
| No result, or one that does not match the output schema | Treated as a failure |
| Any of these during a run | The run ends as `do-not-proceed` with the reason `policy-unavailable`. It is the one verdict the app sets itself, and it can only be negative. The briefing says no source is behind it, and still carries the evidence gathered ([0020](adr/0020-briefing-contract.md)) |

There is no fallback to the model's judgement.
