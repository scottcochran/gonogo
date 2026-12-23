# app/schemas

The shapes of the documents the app passes around: the plan, the finding and the briefing, the list of labels a model role may suggest, and the answer of each model role. JSON Schema, draft 2020-12.

They are contracts. The app validates a document against its schema before policy sees it, and the web app renders a briefing from nothing else. A schema that quietly accepts too much is worse than none, so the schemas are strict and are themselves checked.

Governed by [0017](../../docs/adr/0017-plan-model-and-assessment-envelope.md) (the plan), [0019](../../docs/adr/0019-findings-in-cap-vocabulary.md) (the finding), [0020](../../docs/adr/0020-briefing-contract.md) (the briefing), [0028](../../docs/adr/0028-prompts-and-guardrails-as-policy.md) (suggested labels) and [0018](../../docs/adr/0018-assessment-graph.md) (the roles' answers). Read them before changing a schema.

## What is here

| Schema | Describes | Identifier |
| --- | --- | --- |
| [`plan/plan.v1.schema.json`](plan/plan.v1.schema.json) | What the user means to do: profile, destination, way in, way out, time window. Its `confirmed` definition is the plan once every place is located and both routes are drawn | `urn:gonogo:schema:plan:v1` |
| [`finding/finding.v1.schema.json`](finding/finding.v1.schema.json) | One thing a source said, with CAP levels. Its `candidate` definition is the finding before it is placed in the envelope: what an adapter returns | `urn:gonogo:schema:finding:v1` |
| [`briefing/briefing.v1.schema.json`](briefing/briefing.v1.schema.json) | The one document a run produces. Its `outcome` says which sections are present | `urn:gonogo:schema:briefing:v1` |
| [`labels/suggested-labels.v1.schema.json`](labels/suggested-labels.v1.schema.json) | The negative labels a model role may suggest | `urn:gonogo:schema:suggested-labels:v1` |
| [`roles/intake/intake-answer.v1.schema.json`](roles/intake/intake-answer.v1.schema.json) | What intake returns: the plan as far as the request states it, places by name only, and suggested labels | `urn:gonogo:schema:intake-answer:v1` |
| [`roles/extract/extract-answer.v1.schema.json`](roles/extract/extract-answer.v1.schema.json) | What extract returns: what one document states, each with its quote and levels, and suggested labels. Code adds the source, the area, the times and the link, and checks the quote | `urn:gonogo:schema:extract-answer:v1` |
| [`roles/classify/classify-answer.v1.schema.json`](roles/classify/classify-answer.v1.schema.json) | What classify returns: a confidence for each label asked | `urn:gonogo:schema:classify-answer:v1` |
| [`roles/narrate/narrate-answer.v1.schema.json`](roles/narrate/narrate-answer.v1.schema.json) | What narrate returns: the summary as sentences with the findings each cites, the verdict it states, and suggested labels | `urn:gonogo:schema:narrate-answer:v1` |
| [`common/common.v1.schema.json`](common/common.v1.schema.json) | Shared types: times, identifiers, GeoJSON geometry. Not a document type | `urn:gonogo:schema:common:v1` |
| [`events/run-started/run-started.v1.schema.json`](events/run-started/run-started.v1.schema.json) | The event `agent.run.started.v1`: a run began, or resumed after an interrupt | `urn:gonogo:schema:run-started:v1` |
| [`events/step-completed/step-completed.v1.schema.json`](events/step-completed/step-completed.v1.schema.json) | `agent.step.completed.v1`: one stage of the graph finished, with its time, its tokens and the roles it asked | `urn:gonogo:schema:step-completed:v1` |
| [`events/run-interrupted/run-interrupted.v1.schema.json`](events/run-interrupted/run-interrupted.v1.schema.json) | `agent.run.interrupted.v1`: the run stopped to ask the user. Not what it asked | `urn:gonogo:schema:run-interrupted:v1` |
| [`events/run-completed/run-completed.v1.schema.json`](events/run-completed/run-completed.v1.schema.json) | `agent.run.completed.v1`: how the run ended, its verdict class and profile, the policy digest and the ids of the sources asked | `urn:gonogo:schema:run-completed:v1` |
| [`events/run-failed/run-failed.v1.schema.json`](events/run-failed/run-failed.v1.schema.json) | `agent.run.failed.v1`: a fault in the app ended the run, at the stage named | `urn:gonogo:schema:run-failed:v1` |
| [`events/event/event.v1.schema.json`](events/event/event.v1.schema.json) | What every event shares: the CloudEvents attributes and the counts. Not a document type | `urn:gonogo:schema:event:v1` |

The run events are CloudEvents, one schema for each type ([0008](../../docs/adr/0008-event-envelope-cloudevents-json.md), [0009](../../docs/adr/0009-langgraph-app-shape.md)). An event crosses clouds, so it never holds anything a user wrote or anything that says where they will be ([0039](../../docs/adr/0039-privacy-and-retention.md)). The questions and answers of each policy decision have their own schemas, in [`policy/schemas/`](../../policy/README.md).

## Layout

| Path | Holds |
| --- | --- |
| `<name>/<name>.v<N>.schema.json` | The schema. The version is in the file name and in the identifier |
| `<name>/examples/v<N>/valid/*.json` | Whole documents that must pass |
| `<name>/examples/v<N>/invalid.json` | Cases that must be rejected. Each is one valid example with one change |
| `<name>/examples/v<N>/<definition>/` | The same two, for a definition inside the schema: `valid/*.json` and `invalid.json`, checked against that definition alone. The finding's `candidate` has them |

The examples are invented. No source said these things. Every source an example names is in the registry ([sources/](../../sources/README.md)), and the schema check fails one that is not.

## The briefing, by outcome

| Section | `assessed` | `emergency` | `not-assessed` |
| --- | --- | --- | --- |
| `outcome.reason` | Absent | `phrase-matched` or `label-confirmed` | `policy-unavailable` |
| `verdict` | The verdict policy reached | Absent | `do-not-proceed`, reason `policy-unavailable` |
| `verdict.sentence` | The fixed sentence for the class | No verdict | Absent: the web app holds the words |
| `summary` | Present, unless release withheld it | Absent | Absent |
| `notices` | The standing notices, one before them when the plan is more than two weeks away, and one after when the summary was withheld | Absent | Absent |
| `findings`, `sources` | Present | Present | Present |
| A source's `status` | On every source | Only `link-only` | Only `link-only` |
| `plan` | Present, and confirmed | Optional | Optional |
| `place` | Absent | Optional | Absent |
| `envelope`, `routes`, `emergency_plan` | Present | Optional | Optional |
| `valid_until` | Present | Absent | Absent |
| `schema`, `generated`, `provenance` | Present | Present | Present |

Policy names a source's status from the facts the app reports ([0029](../../docs/adr/0029-source-requirements-policy.md)). Where policy did not answer, a source has facts and no status.

## Rules for writing a schema

**Objects are closed.** Every object sets `"additionalProperties": false`. A misspelt field is rejected, not ignored. To add a field, add it to the schema.

**Names are spelt once.** Every `enum`, and every `const` that is text, carries one of two marks. `"x-vocabulary": "vocabulary.kinds"` names the list in the policy data that it must equal, in the same order. `"x-fixed-by": "RFC 7946"` names the outside standard that fixes it. This covers the conditions of `if` rules too, where a misspelt name would switch a rule off without a sound. To add a name, add it to [`vocabulary/data.yaml`](../../policy/bundle/gonogo/vocabulary/data.yaml) and its test first.

**Times are UTC, to the second, written with `Z`.** One spelling per instant, so two times sort as text in clock order. A local time zone is its own field.

**Levels are required.** A finding states its severity, urgency, certainty and response. `Unknown` and `None` are written out. A missing level is invalid, never low ([0019](../../docs/adr/0019-findings-in-cap-vocabulary.md)).

**A list that may be empty is still present.** A positive verdict says that nothing blocks with an empty list, not by leaving the question out.

**Size is not the schema's to limit.** Admission refuses a plan that is too large, with the reason ([0034](../../docs/adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)). A source's own words have no maximum length, so a finding is never lost for a long headline.

**One schema refers to another by its identifier,** such as `urn:gonogo:schema:common:v1#/$defs/time`. Nothing is fetched from the network.

**Only `date` and `date-time` formats are used.** A validator ignores a format it has no checker for. Anything else is a `pattern`.

**To forbid a property, point it at `absent`** in the common schema.

**An event has no room for free text** ([0039](../../docs/adr/0039-privacy-and-retention.md)). Every string in an event schema, and every string one refers to, is a fixed name or a pattern anchored at both ends. Common's `text` is refused there. The schema check enforces it.

**A role's answer is also sent to the model** as structured output (`app/src/agents/models/roles.py`). It uses no `if`, `not` or recursion. It refers to another schema only where the target refers to nothing further, so the target can be copied in. A range or a pattern is allowed: the model is told it, and the answer is checked against it when it arrives.

**A second form of a document is a definition in its schema, built from the first by reference.** The confirmed plan is the plan with more required. The candidate finding is the finding with less: each of its properties points at the finding's own, and both share their rules by name. A form with keys of its own to require has examples of its own (above).

## What a schema cannot check

Code checks these, in phase 9:

- Ids are unique among their kind, and every id cited exists: a condition's finding, a trigger's route.
- A polygon's ring closes. A window ends after it starts.
- Every condition on the verdict has a turn-back trigger ([0031](../../docs/adr/0031-emergency-planning-policy.md)).
- Findings are in the order of the domains.

## Invalid cases

`invalid.json` is a list. Each case names a valid example, makes one change to it, and names the rule that must reject the result.

```json
{"name": "no-severity", "base": "alert-mapped.json", "remove": ["/severity"],
 "rejects": ["required"], "at": "",
 "why": "A level left out must never be read as low (ADR 0019)."}
```

| Key | Holds |
| --- | --- |
| `name` | What is wrong. Unique in the file |
| `base` | The valid example to start from |
| `remove` | JSON pointers to delete |
| `set` | JSON pointers and the values to put there. A pointer ending in `/-` appends to a list |
| `rejects` | The schema keywords that must reject it |
| `at` | The JSON pointer where they must reject it |
| `why` | Optional. The reason the rule exists |

A case fails the check if the document is accepted, or if it is rejected by any other keyword or at any other place. So a case cannot pass for the wrong reason, and cannot go stale when the schema gains a rule: its base is a valid example, which must be kept valid.

**Every required key has a case that removes it.** A key that stops being required then fails its case. A new required key fails the check until it has one.

## Running the checks

`scripts/check.sh` runs them in its Schemas step. By hand:

```sh
scripts/build-policy.sh /tmp/policy
uv run --locked --script scripts/check-schemas.py --data /tmp/policy/data.json
```

The first command builds the policy data that the lists of names are compared with. [`scripts/check-schemas.py`](../../scripts/check-schemas.py) explains each check in its opening comment.

## Where the schemas say more than the ADRs

The ADRs name the sections and fields. Writing the schemas settled details they leave open. Each is a reading of the ADR named, not a new decision. If one is wrong, it is changed here; if it is disputed, it needs an ADR.

| Detail | Reading of |
| --- | --- |
| A finding has an `id`, so a condition, a trigger or the summary can cite it | 0020, 0028 |
| `response` is required, and `None` is written out | 0019 |
| `findings` is one list in domain order, not an object keyed by domain. Each finding names its domain | 0020 |
| A plan is valid before it is located; `confirmed` is the located, routed plan | 0017, 0018 |
| An emergency briefing has a `place` and no plan. Its findings are placed against the place alone | 0031 |
| A verdict lists `blockers`, `shortfalls` and `conditions`, each naming the policy rule behind it | 0030 |
| `proceed` allows no blocker and no shortfall; `insufficient-information` allows no blocker; `do-not-proceed` from policy needs one | 0030 |
| A shortfall for a missing part of the emergency plan names the part in `element` | 0030, 0031 |
| A ledger line holds the app's `facts` beside policy's `status` | 0029 |
| A ledger line counts the records that can tell nothing about a risk | 0048 |
| An alternate way out carries `independent`: whether it avoids the stretch of the primary most likely to close. No other route does | 0031 |
| The emergency plan carries `instructions`: the fixed sentences the emergency decision chose, each with its name in the text table | 0020, 0031 |
| The emergency plan carries `lists`: each facility source that was asked, with its name and whether it answered. A facility source is not a ledger line, so its name is nowhere else. Optional, so that a briefing made before it still opens. In a pack, a list whose places were left out is marked `withheld` | 0021, 0037, 0050 |
| A facility's distance is in a straight line | 0050 |
| The briefing names its own schema and version | 0020 |
| A policy verdict carries `sentence`: the fixed sentence for its class, returned by the verdict decision with the class | 0020 |
| An assessed briefing carries `notices`: the notices the verdict decision returned, each with its name in the text table. They are the standing ones, with `far-ahead` before them when the plan is more than two weeks away. One shown without its summary also carries `summary-withheld`, from the release decision, and the schema requires it exactly then | 0020, 0028, 0055 |
| An emergency or not-assessed briefing has no `notices`. Its fixed text is in the web app | 0020, 0031 |
| The envelope carries the `margins` it was built with: the radius, the slack, and for each leg its mode, corridor width, delay and assumed speed, as the admission decision returned them | 0017 |
| A finding that is not yet placed is the `candidate`: every part of a finding but `relation` and `meets`, and closed, so a candidate that says where it stands against a plan is refused. It has an `id`, its evidence and its fetch time already | 0022, 0023 |
| A baseline's certainty is `Unlikely` or `Possible`. `Unknown` is refused with `Likely` and `Observed`: it has no place in the order, so it is not at most `Possible` | 0019, 0025 |

## Not in version 1 yet

| Missing | Arrives with |
| --- | --- |
| How the summary cites findings | Phase 9, with the narrate role's output schema |

Nothing writes or reads these documents yet. A test in [`app/tests`](../README.md) holds the candidate to the finding: the same parts, the same required keys and the same rules, less the placement. The decision points that fill the verdict, the notices, the ledger, the emergency plan and the envelope's margins now exist ([docs/policy.md](../../docs/policy.md)); the verdict's lists, its sentence, the notices and `valid_until` are copied from the verdict decision as they stand, and the margins from the admission decision. The envelope's window in the examples is one reading of how the margins widen the plan's times. The module that computes it is phase 9's, and the examples follow it when it exists. Phase 7 is done ([PLAN.md](../../PLAN.md)). The phases that build the app may still reshape version 1. [0020](../../docs/adr/0020-briefing-contract.md)'s rule, additive changes within a version and a new version for a breaking one, binds from the first briefing the app stores.
