# Policy: how it is built, and its contract with the app

The application turns a plan into a briefing with a verdict. Policy decides that verdict, not the model ([0030](adr/0030-verdict-thresholds.md)). This document explains how the policy is put together and what the app and the policy promise each other.

It is an explanation, not a decision. The decisions are in ADRs [0026](adr/0026-policy-engine-opa-sidecar.md) to [0031](adr/0031-emergency-planning-policy.md). The rules for working in `policy/` are in [policy/README.md](../policy/README.md).

## What exists

Policy was built in phase 7 ([PLAN.md](../PLAN.md)), one part at a time. Everything phase 7 set out to build exists. What is left belongs to the app.

| Part | State |
| --- | --- |
| Pinned OPA and Regal, the allowed built-ins, the checks in `scripts/check.sh` | Built |
| The level comparison, the level orders, the shared vocabulary | Built |
| The bundle build and the policy digest | Built |
| The contract version | Built, at 7. Raised to 2 on 2026-12-11, when admission's answer at the plan stage gained the run's deadline, to 3 on 2026-12-13, when each leg's margins gained an assumed speed, to 4 the same day, when admission gained the export stage, and to 5 on 2026-12-15, when the app began to read the retention period, `limits.retention.days` ([0046](adr/0046-briefings-are-kept-seven-days.md)), and to 6 on 2026-12-21, when the source plan's answer gained the baseline numbers, and to 7 the same day, when the emergency table gained how much two ways out may share ([0052](adr/0052-a-second-way-out-that-stands-apart.md)) |
| The plan, finding, briefing and suggested-label schemas ([app/schemas](../app/schemas/README.md)) | Built |
| The check that the schemas' lists of names match the vocabulary | Built |
| The source plan and the sufficiency check, with their input and output schemas and golden cases | Built |
| The emergency plan check, with its schemas and golden cases | Built |
| The emergency tables for the five profiles, the emergency numbers, and the first fixed sentences | Built. The values and the wording are provisional |
| Source requirements for the five profiles, the lead-time horizons, and the registry of sources, written from [`sources/`](../sources/README.md) by a script | Built. The values are provisional. Every source that is asked has its licence read; the readings are the project owner's to confirm |
| The numbers the record of past years is counted with, by category of event ([0025](adr/0025-seasonal-and-historical-baselines.md)) | Built. The values are provisional. The app counts with them ([0051](adr/0051-counting-past-years-from-uneven-records.md)) |
| The verdict, with its schemas and golden cases | Built |
| Thresholds for the three civilian profiles, what always blocks them, and how long a verdict holds | Built. The values are provisional. The two responder profiles are held, with no limits yet |
| Admission, at its four stages, with its schemas and golden cases | Built |
| The label table, the quotas and sizes, the margins and envelope limits for the five profiles, and the refusal sentences | Built. The values and the wording are provisional |
| The prompt for each model role, with its schemas and golden cases | Built |
| The prompts table: one shared part, one part for each role, and additions by profile | Built. The wording is a first draft. Only the selection and the joining are tested here; the wording is judged by the model suite, against a real model ([0040](adr/0040-evaluation-scenarios-and-policy-tests.md)) |
| Release, with its schemas and golden cases | Built |
| The sentence for each class of verdict, the standing notices, the notice for a plan more than two weeks away, and the sentence for a briefing shown without its summary | Built. The wording is provisional |
| The app code that asks it, the decision log's mask and the read-only interface | Built, in phase 9 ([app](../app/README.md#asking-policy), `policy/system`) |
| The OPA sidecar in the pod | To come, in phase 4 |

## The parts

Open Policy Agent (OPA) evaluates rules written in Rego over data. The policy is one bundle of both.

| Part | What it is | Where |
| --- | --- | --- |
| Data tables | The numbers, names and words: level orders, thresholds, margins, required sources, prompts, fixed sentences. One YAML file per table. The directory is the address: `scales/data.yaml` is read as `data.gonogo.scales` | `policy/bundle/gonogo/<table>/` |
| Rules | The logic that reads the tables and decides. One Rego package per decision point | `policy/bundle/gonogo/<name>/` |
| Shared logic | Written once and used by every rule. So far: the comparison of CAP levels, the reading of lead times and requirement rows, the lookup of emergency numbers, and units | `policy/bundle/gonogo/lib/` |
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

Admission writes its fallback differently and to the same effect. Its cautious answer carries sentences and telephone numbers from the tables, and the pinned OPA counts a `default` that reads a table as a line no test ran. So the answer is the last `else` of the chain, with no condition, and its rule id is still `admission.default`.

Levels are compared in one place, [`lib/levels`](../policy/bundle/gonogo/lib/levels/levels.rego). Severity, urgency and certainty are ordinal: a level's rank is its position in a list, lowest first. `Unknown`, a misspelt level and a missing level have no rank. They are never below a threshold and never at or above one, so a finding that cannot be placed can never count as harmless.

## The seven decision points

The app asks policy at seven fixed points in a run ([0026](adr/0026-policy-engine-opa-sidecar.md)).

| Point | Package | Decides | Answer when no rule gives one |
| --- | --- | --- | --- |
| Admission | `gonogo.admission` | Whether a request is taken: quotas, size, scope, the emergency check. Asked three times, as the request, the plan and the envelope become known, and once for each download pack | Refuse, with the emergency guidance |
| Prompt | `gonogo.prompt` | The prompt text for a model role and, once the plan has one, a profile | No prompt. The step fails |
| Source plan | `gonogo.sources.plan` | Which sources to ask, how each is required, and the numbers the past is counted with | No plan. The run fails |
| Sufficiency | `gonogo.sources.sufficiency` | The status of each source, and whether each domain has enough | Not sufficient |
| Emergency plan | `gonogo.emergency` | What the emergency plan must contain, and whether it does | Not complete |
| Verdict | `gonogo.verdict` | The class, what blocks, what is short, the conditions, when the verdict expires, and the fixed words that state it | `insufficient-information` |
| Release | `gonogo.release` | Whether a briefing may be shown, with or without its summary, or whether the summary is written again | Withhold |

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
| Golden cases, checked against each point's schemas | A gap in the rules. The default answer must go with an input the schema rejects, and with no other. Each kind of answer has exactly its own keys, and the output schema must reject one with a key missing or with a key of another kind |
| The list of decision points | A decision point that is named and not built. Each of the seven the vocabulary names must have rules, an input schema and an output schema, and no other may have schemas |
| Canary tests | A change in OPA's own behaviour when the pinned version moves |

## The contract with the app

The app and the policy are two images, built and deployed separately ([0027](adr/0027-policy-bundle-as-a-second-image.md)). They agree on five things.

| Agreement | What it says | Where it lives |
| --- | --- | --- |
| The question | The app asks for `data.gonogo.<package>.decision` and gets one whole document back. It never asks for single rules and combines them | The seven packages |
| The shapes | Each decision point has one input schema and one output schema | `policy/schemas/decisions/` |
| The names | Profiles, verdict classes, source statuses and the rest are spelt once. The schemas' lists of names must match them, and [`scripts/check-schemas.py`](../scripts/check-schemas.py) fails when one does not | [`vocabulary/data.yaml`](../policy/bundle/gonogo/vocabulary/data.yaml) |
| The contract version | A number, raised when a schema changes in a way that breaks a caller | `data.gonogo.contract.version` |
| The policy digest | A hash that names exactly which policy is loaded | `data.gonogo.build.digest`, and the bundle's revision |

**The shapes are enforced from both sides.** The app validates its input against the schema before it asks, and the answer after. On the policy side, each package names its input schema, and the compile step then rejects a rule that reads a field the schema does not declare. A missing or misspelt field is the commonest way to get a wrong answer from a correct policy; this closes it at both ends.

**The app passes facts, never earlier decisions.** It keeps one set of facts that grows through the run, and sends each decision point the part that point's schema declares. The schemas are closed, so nothing else goes. The verdict reads the sufficiency and emergency decisions inside policy, so its schema includes the facts those two read. A field lost between two calls cannot change a verdict.

**The current time is an input.** The app passes `input.now` to every decision that compares a time. Policy has no clock, so the same input always gives the same decision, and a decision can be replayed later. The prompt and release decisions compare no time and are asked without one.

**The digest and the contract version answer different questions.**

| | Policy digest | Contract version |
| --- | --- | --- |
| Changes when | Anything in the policy changes, even one threshold | A schema changes in a way that breaks a caller |
| Answers | Which policy produced this briefing? | Can this app talk to this bundle at all? |
| Recorded on | Every decision, briefing and run event | Checked at start only |

The digest is the SHA-256 of the bundle's source files, with tests left out. [`scripts/build-policy.sh`](../scripts/build-policy.sh) computes it and writes it into the bundle twice: as the manifest's revision, which OPA reports with each decision, and as a data document the app reads. It is not the image digest.

**At start, the app checks both.** If the digest is not the one the chart names, or the contract version is not the one the app was built for, the pod does not become ready. A new policy arrives as a new image and a rollout, never under a running pod, so a run finishes on the policy it started with.

## How admission works

Admission is asked up to three times in a run, and once for each download pack the user asks for, and the input names the stage ([0026](adr/0026-policy-engine-opa-sidecar.md), [0034](adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)). Each limit is checked at the first stage that knows the number.

| Stage | Checks | Returns when it admits |
| --- | --- | --- |
| `request` | The emergency check, the two stops, the daily budget, the size of the text and of the recording, the quotas of the session and of the network address, and the labels admission owns | The labels that were only counted |
| `plan` | The tokens the run has spent | The margins for the profile and the mode of each leg ([0017](adr/0017-plan-model-and-assessment-envelope.md)), the envelope and run limits, and what the profile's emergency plan must contain |
| `envelope` | The envelope's area and duration against the profile's limits, and the run's tokens again | Nothing more |
| `export` | The download packs the session asked for in the last day, counted apart from its briefings. A pack costs no model call, so no other limit and neither stop applies ([0037](adr/0037-downloads-and-offline-pack.md)) | How much map the pack may hold: the highest zoom, and the most tiles. Code cuts the highest zoom that keeps within the tiles, so a large plan gets a less detailed map and is never refused for its size |

**The order is fixed.**

| Order | Outcome | When |
| --- | --- | --- |
| 1 | `emergency` | At the request stage, code matched a fixed phrase, or the classifier's emergency label is at or above its threshold ([0031](adr/0031-emergency-planning-policy.md)) |
| 2 | `refuse` | A limit is broken, a stop is set, or a label that refuses is confirmed. Every reason that applies is listed, in the vocabulary's order |
| 3 | `refuse`, reason `not-classified` | Every limit is kept, and a label admission owns has no answer from the classifier |
| 4 | `admit` | The stage kept every one of its checks. At the request stage, every label admission owns was also answered and either cleared or only counted. The branch states each of these itself |

**An emergency is exempt from every limit.** [0034](adr/0034-anonymous-sessions-quotas-and-abuse-controls.md) exempts it from the briefing quota, because its first answer is fixed text and costs no model call. For the same reason this policy tests it before every limit and both stops, and does not need a time that parses. When both a phrase and the label say so, both rules are named and the recorded reason is the phrase. It is read at the request stage only; a later stage has no signals.

**The app counts, policy compares.** The quotas that apply before a profile is known are in one table, `limits`; each profile's own `limits` table holds the largest envelope. OPA keeps no state. The api passes the counts: briefings by this session and this address in the last hour and the last day, runs in progress, the cloud's tokens today, the run's tokens. A count is of what has already happened and leaves out the request in hand. A count is used up when it reaches its limit. A size is refused when it is over its limit. The periods, an hour and a day, are in the field names and so in the contract; the numbers are in the limits table.

**A check is kept, broken or neither.** A count that is missing or is not a number is neither. The request is then not refused for that reason and not admitted: the default answers. In Rego a word sorts above every number, so both bounds are tested, and only a number passes.

**There are two stops** ([0034](adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)). The app reports each as set or not. The general stop refuses every request. The speech stop refuses only a request that has a recording, and tells the user to type instead.

**Labels come from the classifier** ([0028](adr/0028-prompts-and-guardrails-as-policy.md)). The label table gives each label its owner, a threshold, what happens when it is confirmed, and whether a model role may suggest it. Admission reads the classifier's confidence for the labels it owns. A label is confirmed at or above its threshold.

| What a confirmed label does | Effect |
| --- | --- |
| `emergency` | The emergency outcome. Its threshold is low on purpose |
| `refuse` | A refusal under the label's own name |
| `count` | The request is taken, and the label is returned in `counted` for the app to record. An attempt to override instructions is treated this way: the text is data, and stays data |

A label admission does not own, and one policy does not know, is ignored. A confidence that is not a number from 0 to 1 is no answer.

**A suggestion changes nothing.** A model role may suggest a label ([0028](adr/0028-prompts-and-guardrails-as-policy.md)). The input schema has a place for suggestions so they can be recorded, and no rule reads it. The decision with suggestions equals the decision without, for every label, role and classifier answer, and a test says so. Only the classifier's answer confirms or clears a label. The phrases that mean an emergency are code's to match; policy is told only that one matched.

**The app may ask before it classifies.** With no labels it learns whether a limit refuses the request, before it spends a model call on the classifier. If none does, the answer is `not-classified`, never `admit`.

**A refusal is never silence** ([0034](adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)). Each reason carries a fixed sentence from the text table, the limit where there is one, and for a quota a time to try again. A quota over an hour or a day gives a time one hour or one day from now: by then the count has emptied, though it may empty sooner. The daily budget gives the next midnight, UTC. Every refusal and every emergency answer also carries the emergency numbers for the place's country, or those for an unknown place, and the fixed sentences that go with them.

**The plan stage hands code its numbers.** The margins are the ones the envelope is built with, and the briefing records them beside the envelope. Each leg's margins include the speed assumed on a route that gives no travel time, such as one drawn by hand, set low so the window opens earlier rather than later ([app/schemas](../app/schemas/README.md)). The run's token limit and its deadline are returned for the worker to hold between policy calls. The deadline counts from the start of the fan-out ([0018](adr/0018-assessment-graph.md)). The profile's emergency table tells code how far to look for a hospital before the emergency plan is checked. The two responder profiles are held at the verdict, not here: they get margins and limits like the others.

The default, refuse with the rule `admission.default` and the guidance for an unknown place, is the answer when the input cannot be judged: a stage that is not one, a time that does not parse, a count that is missing or is not a number, a profile or a mode the tables do not have. It names no reason and has no time to try again.

## How the prompt works

The app holds no prompt text ([0028](adr/0028-prompts-and-guardrails-as-policy.md)). Before each model step the worker asks for the prompt of a role, and gets the text and the names of the parts it was joined from.

| Part | From | Used |
| --- | --- | --- |
| `system` | The shared part: what the app is, what it must never claim, that text from outside is data, and the labels a role may suggest | Always, first |
| `roles.<role>` | The role's own part | Always, second |
| `additions.<profile>.<role>` | The profile's addition for that role | Last, where the table has one |

**The decision selects and joins. It writes nothing.** The parts are joined in that order with a blank line between, and not a character is added.

**A profile is not needed.** Intake and the first classification run before the plan has a profile. A profile that is given must be one the vocabulary has. Every profile is listed among the additions; one with nothing to add has an empty entry, so that none is left out by accident.

**A prompt short of a part is no prompt.** A role the vocabulary does not have, a profile that is not one, or a table missing the shared part or the role's part gives the default: no prompt, and the step fails ([0026](adr/0026-policy-engine-opa-sidecar.md)). A model is never called with half of its instructions.

**The wording is a draft.** The tests here are of the selection and the joining. Two checks touch the words: the shared part must name every label a role may suggest and no other, and the classifier's part must name every label. The golden cases hold every part a second time, so a word cannot change without a case changing in the same commit. Whether the wording works is a question for the model suite, run by hand against a real model before a prompt changes ([0040](adr/0040-evaluation-scenarios-and-policy-tests.md)). A change to a word changes the policy digest, so a briefing can always be tied to the wording behind it.

## How the source decisions work

Two decision points share one table ([0029](adr/0029-source-requirements-policy.md)). For each profile, domain and lead time it lists rows: a requirement, the sources it names, the lowest authority that counts and the oldest result that counts.

**Lead time is per domain.** Each domain has a horizon in hours. A plan that starts at or inside it is `near` for that domain; beyond it, `far`. A plan five days ahead is near for weather and hazards, and far for roads and health. What is happening now is required only as far ahead as it lasts ([0057](adr/0057-what-is-happening-now-is-required-as-far-as-it-lasts.md)).

**The source plan** returns every source of every current row, in the table's order, with how it is required and how old its result may be. It also lists the link-only sources, which are shown to the user and never asked.

**The source plan also returns the baseline numbers** ([0025](adr/0025-seasonal-and-historical-baselines.md)), the same for every profile. The app counts the years in which something happened there at that time of year ([0051](adr/0051-counting-past-years-from-uneven-records.md)), and this table says how, and what a count means. The values are first ones. The fire perimeters have no dates, so they are counted over whole years.

| Category | Past years | Added to each side of the dates | Smallest event | Source of the events |
| --- | --- | --- | --- | --- |
| `Fire` | 20 | 4 weeks | 300 acres | Fire perimeters, and disasters declared for a fire |
| `Geo` | 50 | 26 weeks, so the whole year: earthquakes have no season | Magnitude 5 | The earthquake catalogue |
| `Met` | 20 | 4 weeks | None: a declaration has no size | Disasters declared for a storm or a flood |

| Years with an event | Severity | Certainty |
| --- | --- | --- |
| Half of them or more | `Moderate` | `Possible` |
| One in five or more | `Minor` | `Possible` |
| Any | `Minor` | `Unlikely` |
| None | No finding | |

No band goes higher, so a record of past years never reads as a warning. A category with no row is not counted: a pandemic is declared everywhere at once.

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

**The app marks an alternate as independent, by policy's number.** `egress.shared_ends_km` is how far a second way out may run with the first at each end ([0052](adr/0052-a-second-way-out-that-stands-apart.md)). Admission returns it with the rest of the table. The app asks the router for a way that keeps to it, measures the answer, and reports only one that does.

**A way out with a closure on it is lost when there is no way round** ([0053](adr/0053-a-closure-on-the-road-and-the-way-round-it.md)). The app asks the router for one before it reports the way. With one, the way is open.

**Every way out lost is its own answer.** `egress_lost` is true when at least one way out was reported and all are lost. That makes the verdict negative ([0030](adr/0030-verdict-thresholds.md)). With no way out reported, none is known to be lost: the primary is missing, which makes the verdict insufficient.

**The answer carries the plan's fixed content.** It returns the emergency numbers and the fixed sentences that apply, word for word from the bundle. Coverage is said to be unknown unless a source reports gaps; no report is never read as good coverage. An incomplete plan carries its numbers and sentences all the same.

The default, not complete with no detail, is the answer when the input cannot be judged at all: a profile the table does not have, or a time that does not parse.

## How the verdict works

The verdict is the last judgement of a run ([0030](adr/0030-verdict-thresholds.md)). It is sent the findings and every fact the sufficiency and emergency checks were sent, and it reads those two decisions itself. Each profile has a thresholds table.

**The order is fixed.**

| Order | Class | When |
| --- | --- | --- |
| 1 | `do-not-proceed` | Anything blocks: a finding, or the loss of every way out |
| 2 | `insufficient-information` | Anything is short: a domain without enough sources, a missing part of the emergency plan, a finding that cannot be settled, or a profile with no limits yet |
| 3 | `proceed` | The profile has limits, nothing blocks, nothing is short, every finding was placed in exactly one class, sufficiency holds, and the emergency plan is complete. The branch states each of these itself |

**Each finding is placed in one of three classes.** Two are established by a positive test. The third is what is left.

| Class | A finding is placed there when |
| --- | --- |
| Blocks | It is current, on the plan itself, reached by a method that may block, and either a row of what always blocks matches it, or its authority and kind may block and both its levels are at or above the profile's |
| Condition | It cannot block: it has expired, it is in the margin, it was read from prose where that may not block, it is about past years, or its authority is too low. Or it was weighed and its severity or its certainty came out below the profile's level |
| Unsettled | Everything else: a level of `Unknown` where the level decides, and any finding whose facts do not add up |

A condition names the first reason that applies, in the order above. A finding that could not block at any level is a condition even when its levels are `Unknown`: there is nothing left to settle.

**Severity and certainty decide together** ([0019](adr/0019-findings-in-cap-vocabulary.md)).

| Severity down, certainty across | Below the profile's level | At or above it | `Unknown` |
| --- | --- | --- | --- |
| Below the profile's level | Condition | Condition | Condition |
| At or above it | Condition | Blocks | Unsettled |
| `Unknown` | Unsettled | Unsettled | Unsettled |

**Some things block whatever their levels.** Each civilian profile's table has rows for them: an official closure of the destination, an order to evacuate any part of the plan, and a "do not travel" advisory for the destination. A row matches on the finding's kind, its response, what it meets and its tier. The first row that matches names the rule.

**A finding is current until the second it expires.** One with no expiry is current. One whose expiry does not parse is neither current nor expired, so it is unsettled.

**The responder profiles are held.** `mission` and `emergency-response` have a table that says `not-designed`. Their findings are placed nowhere, nothing blocks them, and their verdict is always `insufficient-information` with the shortfall `profile-limits-not-defined`. Their source and emergency shortfalls are still listed.

**Every verdict lists everything.** Whatever the class, the answer carries every blocker, every shortfall and every condition, each with the rule behind it, in the order the findings were sent. The `rules` of the verdict are the rules of what decided the class: of the blockers, or of the shortfalls, or `verdict.proceed`.

**The verdict says when it expires** ([0020](adr/0020-briefing-contract.md)). `valid_until` is the earliest of three times: the first expiry among the current findings, the time each source relied on stops being fresh (when it was fetched, plus its strictest maximum age), and the time of the decision plus the profile's cap. With the provisional registry a plan that starts soon relies on feeds that are good for one hour, so its verdict holds for an hour at most.

**The verdict carries its own words** ([0020](adr/0020-briefing-contract.md)). Every verdict but the default returns the fixed sentence for its class and the standing notices, word for word from the text table. They come in the same answer as the class, so what a briefing says can never differ from what was decided. The positive sentence says that no registered source reported a reason not to go, and that this is not a statement that the plan is safe ([0016](adr/0016-the-application-plan-risk-briefings.md)). The verdict the app sets when policy fails has its words in the web app, because the bundle may be what failed.

**A plan more than two weeks away says so first** ([0055](adr/0055-a-plan-far-ahead-says-to-check-again.md)). Its forecast does not exist yet, and policy does not require one. So whatever the class, one more notice comes before the standing ones: ask for a new briefing within two weeks of leaving. The time is `lead_time.check_again_hours`.

**Adding a finding never helps.** Each finding is placed on its own, and none cancels another. A finding added to a plan can only add to the lists, bring the expiry forward, and leave the class where it was or move it towards `do-not-proceed` ([0029](adr/0029-source-requirements-policy.md)).

The default, `insufficient-information` with the rule `verdict.default`, is the answer when the input cannot be judged at all: a profile the table does not have, a time that does not parse, or findings that are not a list. It has no `valid_until`, because there is no time to count from. An assessed briefing needs one ([0020](adr/0020-briefing-contract.md)), so this answer cannot become a briefing's verdict as it stands. The app validates its input before it asks, so it should never see this answer. What it does if it does is not yet decided; the cautious reading of [0026](adr/0026-policy-engine-opa-sidecar.md) is to treat it as no answer at all.

## How release works

Release is the last question of a run: may this briefing be shown ([0028](adr/0028-prompts-and-guardrails-as-policy.md))? It is asked of a briefing that has a verdict, once its summary is written, and again if the summary is written a second time. A briefing from the emergency path, or one the app made because policy failed, has no summary and no model-written part, and is not asked about.

Policy reads no text. Code checks the briefing and reports each check as passed or failed. The classifier turns the summary into labels with a confidence.

| Checks of | Names | A failure means |
| --- | --- | --- |
| The parts no model wrote | `notices`: the verdict's sentence and the standing notices are there. `emergency-plan`: the plan is there. `triggers`: every condition has a turn-back trigger. `links`: every link goes to a registered source | The briefing is withheld. Writing the summary again cannot mend it |
| The summary | `complete`: the model returned a whole summary. `verdict`: it states the class and conditions policy set. `cited`: every factual sentence cites a finding. `citations`: every finding cited is in the briefing. `links`: its links go to registered sources | The summary is written again, once, and then left out |

**The order is fixed.**

| Order | Outcome | When |
| --- | --- | --- |
| 1 | `withhold` | A check of the parts no model wrote failed. Each failure is named. The user then gets what any policy failure gives |
| 2 | `regenerate` | Those parts all passed, something is wrong with the summary, and it has been written again fewer times than the limit |
| 3 | `release-without-summary` | The same, and it has been written again as often as it may be. The answer carries the fixed sentence that says no summary is shown |
| 4 | `release` | Every check of both kinds passed, and every label release owns was answered and cleared. The branch states each of these itself |

**A check is passed, failed or neither.** One that was not reported, or is not a yes or a no, is neither. It is never read as passed, and it does not by itself withhold or regenerate: the default answers.

**Three things are wrong with a summary.** A check of it failed. Or the classifier confirmed a label that withholds it: `claims-safety`, or `unmarked-background`. Or every check passed and the classifier has not answered for a label, which is named `not-classified`. That last is named only when every check passed, so the app need not spend a classifier call on a summary that has already failed one. A model that refused, or was cut short, did not write a whole summary; the app reports `complete` as failed and nothing else.

**How often a summary is written again is in the limits table.** [0028](adr/0028-prompts-and-guardrails-as-policy.md) says once. The app passes how many times it has been written again already.

**A suggestion changes nothing**, as at admission. The input has a place for the labels a role suggested, and no rule reads it. A label release does not own, or one policy does not know, is ignored.

**A briefing without its summary is still whole.** The verdict, the findings and the emergency plan involve no model ([0028](adr/0028-prompts-and-guardrails-as-policy.md)). The briefing carries the sentence that says its summary was left out, and the briefing schema requires that sentence exactly when the summary is absent.

The default, withhold with the rule `release.default`, is the answer when the input cannot be judged: a check of the briefing that was not reported, a check of a whole summary that was not reported, or a summary that failed with no usable count of how often it was written.

## A run, in order

| Step | Asked | With |
| --- | --- | --- |
| 1 | Admission, stage `request` | The size of the request, the counts for the session, the address and the cloud, the two stops, and the guardrail signals. May be asked once before the classifier runs and once after |
| 2 | Prompt | The model role, and the profile once the plan has one. Asked before each model step |
| 3 | Admission, stage `plan` | The plan's profile and travel modes, and the run's tokens so far. Returns the margins, the limits, and what the emergency plan must contain |
| 4 | Admission, stage `envelope` | The envelope's area and duration, and the run's tokens so far |
| 5 | Source plan | The profile and the time until the plan starts |
| 6 | Sufficiency | The facts about each source asked: covered, reached, when fetched, what it reported |
| 7 | Emergency plan | Each way out as open or lost, the facilities found, the country, and the check-in times |
| 8 | Verdict | The findings, and the facts of steps 6 and 7 again. It reads those two decisions itself. Returns the sentence and the notices with the class |
| 9 | Release | Each check of the finished briefing as passed or failed, the classifier's labels for the summary, and how often the summary has been written again |

## When the contract is broken

Policy fails closed ([0026](adr/0026-policy-engine-opa-sidecar.md), [0030](adr/0030-verdict-thresholds.md)).

| Failure | Result |
| --- | --- |
| The wrong digest or contract version at start | The pod is not ready. No run starts on it |
| OPA does not answer, or answers too slowly | The call fails. There is no retry with a different answer, and no cached decision |
| No result, or one that does not match the output schema | Treated as a failure |
| Any of these during a run | The run ends as `do-not-proceed` with the reason `policy-unavailable`. It is the one verdict the app sets itself, and it can only be negative. The briefing says no source is behind it, and still carries the evidence gathered ([0020](adr/0020-briefing-contract.md)) |

There is no fallback to the model's judgement.
