# policy

The rules that decide what a briefing says. Open Policy Agent (OPA) runs them as a sidecar in every `api` and `worker` pod, and the app asks at seven fixed points ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). The model never decides a verdict; these files do ([0030](../docs/adr/0030-verdict-thresholds.md)).

Built in phase 7: the tooling, the level comparison, the shared vocabulary, and all seven decision points with the tables they read. They are admission ([0028](../docs/adr/0028-prompts-and-guardrails-as-policy.md), [0034](../docs/adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)), the prompt ([0028](../docs/adr/0028-prompts-and-guardrails-as-policy.md)), the source plan and the sufficiency check ([0029](../docs/adr/0029-source-requirements-policy.md)), the emergency plan check ([0031](../docs/adr/0031-emergency-planning-policy.md)), the verdict ([0030](../docs/adr/0030-verdict-thresholds.md)) and release ([0028](../docs/adr/0028-prompts-and-guardrails-as-policy.md)). The documents policy reads, the plan and the finding, have their schemas in [app/schemas](../app/schemas/README.md). The app's client that asks them is in [`app/src/agents/policy`](../app/README.md#asking-policy). The sidecar in a pod comes in phase 4.

**The values in the tables are provisional.** The requirement rows, the lead-time horizons, the source registry, the baseline numbers, the emergency tables, the emergency numbers, the wording of the fixed sentences, the verdict's thresholds, its rows of what always blocks and its caps, the label thresholds, the quotas and sizes, the margins, the envelope limits, the sentence for each verdict, the standing notices and the prompts are first drafts, written to be cautious. The prompts have not been run against a model: only their selection and joining are tested here, and their wording waits for the model suite ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)). The quotas are small because each cloud's budget is 25 dollars a month; they wait for a measured briefing ([0034](../docs/adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)). A person checks every emergency number against the country's own authority, and reads every fixed sentence, before the app is opened to the public ([0031](../docs/adr/0031-emergency-planning-policy.md)). They are the project owner's to set ([0030](../docs/adr/0030-verdict-thresholds.md)). The registry is written by hand until `sources/` exists in phase 8, and says so in `data.gonogo.registry.provisional`.

Governed by [0026](../docs/adr/0026-policy-engine-opa-sidecar.md) to [0031](../docs/adr/0031-emergency-planning-policy.md). Tested as [0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md) asks. Read them before changing anything here. For how the parts fit together and what the app and the policy promise each other, see [docs/policy.md](../docs/policy.md).

## Layout

| Path | Holds |
| --- | --- |
| `bundle/` | The bundle: Rego and data, and nothing else. `scripts/build-policy.sh` builds it |
| `bundle/.manifest` | One root, `gonogo`, and Rego version 1 |
| `bundle/gonogo/<name>/<name>.rego` | A package, with `<name>_test.rego` beside it. Tests are left out of the built bundle |
| `bundle/gonogo/<table>/data.yaml` | A data table, read as `data.gonogo.<table>` |
| `bundle/gonogo/sources/plan/`, `sources/sufficiency/` | Two decision points: which sources to ask, and whether enough answered |
| `bundle/gonogo/emergency/` | A decision point: whether the emergency plan holds what the profile requires, and whether every way out is lost |
| `bundle/gonogo/verdict/` | A decision point: the class of the verdict, what blocks, what is short, the conditions, and when it expires |
| `bundle/gonogo/admission/` | A decision point, asked at three stages: whether a request is taken, and for a plan the margins and limits it is held to |
| `bundle/gonogo/prompt/` | A decision point: the prompt for a model role and a profile, joined from parts of the prompts table |
| `bundle/gonogo/release/` | A decision point: whether a finished briefing is shown, shown without its summary, has its summary written again, or is withheld |
| `bundle/gonogo/prompts/` | What each model role is told: one shared part, one part for each role, and additions by profile and role |
| `bundle/gonogo/profiles/<profile>/<table>/data.yaml` | A profile's tables. `requirements`: what must answer, by domain and lead time. `emergency`: what the emergency plan must contain. `thresholds`: what blocks a plan, and how long a verdict holds. `margins`: how much wider than the plan the envelope is, by travel mode, and the speed assumed on a route with no travel time. `limits`: the largest envelope that is assessed |
| `bundle/gonogo/labels/`, `limits/` | The guardrail labels, each with its owner, threshold and effect; and the quotas and sizes that apply whatever the profile |
| `bundle/gonogo/registry/`, `lead_time/` | The sources policy knows, and each domain's horizon in hours. The registry is generated from [`sources/`](../sources/README.md) by `scripts/build-registry.py`. Do not edit it |
| `bundle/gonogo/baselines/` | How the record of past years is counted, by category of event: the years asked, the weeks added to the plan's dates, the smallest event, and what a count means ([0025](../docs/adr/0025-seasonal-and-historical-baselines.md)). The source plan returns it |
| `bundle/gonogo/numbers/`, `text/` | Emergency telephone numbers by country, and the fixed sentences a briefing or a refusal carries: the emergency instructions, the refusals, the sentence for each class of verdict, and the standing notices |
| `bundle/gonogo/lib/requirements/` | Lead times and requirement rows, read the same way by both source decisions |
| `bundle/gonogo/lib/phone/`, `lib/units/` | The lookup of emergency numbers, and the units written once: an hour, a day, a kilometre |
| `bundle/gonogo/lib/levels/` | The one place CAP levels are compared |
| `bundle/gonogo/cells/` | The completeness check, in three files of one package. The last test of `cells_release_test.rego` names every table of the bundle |
| `bundle/gonogo/canary/` | Tests of OPA itself: the behaviours this design relies on |
| `system/` | A second bundle, root `system`, loaded beside the first wherever OPA serves: the decision log's mask, which erases the input ([0039](../docs/adr/0039-privacy-and-retention.md)), and the rule that keeps OPA's interface read-only ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). Tested with the rest. Not part of the policy digest: it decides nothing a briefing reads |
| `testdata/fixtures/<point>/<case>/data.json` | Golden cases: an `input` and the `decision` expected for it. A second bundle, root `fixtures`, never shipped |
| `schemas/data/` | JSON Schemas for the data, checked against the data as OPA built it |
| `schemas/decisions/<point>/input.json`, `output.json` | What a decision point is asked, and what it answers. OPA reads the first when it compiles the package |
| `capabilities.allow` | The built-in functions policy may call, each with its reason |
| `capabilities.json` | Generated from the list above. Do not edit |
| `.regal/config.yaml` | Lint settings |

## Rules for writing policy

**Decisions are repeatable.** The time comes in as `input.now`. Policy cannot read the clock, the network or a random source, and cannot print: those built-ins are not in `capabilities.allow`, so a rule that calls one does not compile. To use a new built-in, add a line with its reason and run `scripts/policy-capabilities.sh --write`. The script refuses the forbidden ones.

**Every decision has a cautious default.** Each decision point is one package with one rule, `decision`, and a `default` that is the safe answer ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). Where the safe answer carries text from a table, as admission's does, it is the last `else` of the chain with no condition: the pinned OPA counts a `default` that reads a table as a line no test ran. The positive branch of a decision states every one of its own conditions. It never relies on the branches above it having stayed silent.

**A decision reads only what its input schema declares.** Each decision package names its input schema in a `# METADATA` comment, and the compile step rejects a read of any other field. The schemas are closed: the app sends each point the facts that point's schema lists, and nothing else.

**The cautious answer is the one that is left.** A status, a class or a pass is established by a positive test. What no test establishes falls to the cautious name: a source whose facts do not add up is `unreachable`, never `answered`.

**Compare levels only through `lib/levels`.** Severity, urgency and certainty are ordinal ([0019](../docs/adr/0019-findings-in-cap-vocabulary.md)). `Unknown`, a misspelt level and a missing level have no rank. They are never below a threshold and never at or above one.

**Do not negate a comparison.** In Rego, `not` over a call, a comparison or a membership test of a missing field is undefined, not true. A rule written `not low(finding)` silently drops a finding that has no level. So `lib/levels` returns sets of record indices, and rules combine sets. In a rule, `not` may only be written as `not <name> in <set>`. `scripts/check.sh` enforces this, and `canary_test.rego` shows the behaviour. Tests may negate freely.

**Names are spelt once.** Fixed lists (profiles, domains, verdict classes and the rest) live in `vocabulary/data.yaml`. Quote every value in YAML. The app's schemas repeat these lists, and `scripts/check.sh` fails when a schema's list differs from the one here. To add a name, change the list, `cells_test.rego` and the schema in the same commit.

**Durations and distances are integers** with the unit in the key: `max_age_hours`, `max_distance_km`. Convert only through `lib/units`.

**A number from the app is tested on both sides.** In Rego a word, a list and an object sort above every number, so `count >= limit` is true of a count that is not a number. A rule that refuses on a number first asks `is_number`, and a rule that passes one tests both bounds (`admission.rego`).

**A model's suggestion is never read.** A suggested label has a place in the input so that it is recorded ([0028](../docs/adr/0028-prompts-and-guardrails-as-policy.md)). No rule reads it, and `admission_labels_test.rego` and `release_labels_test.rego` show the decision is the same with and without it.

**Fixed text is data, word for word.** A sentence a briefing shows comes from `text/data.yaml`, chosen by a rule. A rule never builds a sentence, and no model writes one ([0031](../docs/adr/0031-emergency-planning-policy.md)). The test types every sentence out again, so no word changes without being read twice.

**Words that state a decision come with the decision.** The verdict returns the sentence for its class in the same answer as the class ([0020](../docs/adr/0020-briefing-contract.md)). The app never picks a sentence for a class itself, so the two cannot differ.

**A prompt is data too, and is only ever joined.** The app holds no prompt text ([0028](../docs/adr/0028-prompts-and-guardrails-as-policy.md)). `prompts/data.yaml` holds the parts, and the prompt decision joins them with a blank line between. To change what a model is told, change the table, regenerate the golden cases that hold the wording a second time, and run the model suite ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)).

**Quote country codes.** YAML 1.1 reads a bare `NO`, Norway's code, as false. The pinned OPA does not, and a canary says so, but the numbers table quotes its keys all the same.

## Rules for testing policy

| Rule | Why |
| --- | --- |
| Expected values are typed out in the test. A test does not read the table it tests | A test that reads the same data as the rule proves nothing. A change to a table must break a test, and the test changes in the same commit ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)) |
| Every table has a check in `cells_test.rego` | A table test with no cases passes in OPA. The check compares the cells in the data with the cells the tests name, both ways, and refuses an empty set |
| After the `some` lines, a table test holds assertions only | A condition that filters rows drops cases without a failure |
| Every line runs | `scripts/check.sh` requires 100% coverage. The canary directory is left out, because its rules are written to stay undefined |
| A filter that picks cases has its count stated | Cases picked out of a table by a condition can come to none. A test beside them states how many there are |
| Every decision point has golden cases, and both kinds | One generic test runs every case in `testdata/fixtures/<point>/`. `scripts/check-schemas.py` checks each case against the point's schemas: the default answer goes with an input the schema rejects, and with no other. Each kind of answer has exactly its own keys: the verdict's default has no `valid_until`, and only an admitted plan has margins. The output schema must reject every golden answer with any one key taken away, and with any one key added that another answer of the point has |
| Tests of the shipped tables do not swap the data | A rule the shipped tables cannot show, such as a row that asks for more authority than its source has, is tested apart, with a table of its own (`sufficiency_rules_test.rego`, `admission_rules_test.rego`, `release_rules_test.rego`). The joining of a prompt is shown on a short table of the test's own, because the shipped wording is long |
| A decision over yes-or-no facts is tested over every combination | Release reads nine checks. Its test makes all 1,024 decisions and works out the outcome expected from the counts of failures alone (`release_test.rego`) |
| A table that decides by comparison has a second implementation | The verdict compares levels by rank. Its tests type out, as plain sets, the levels and tiers that block for each profile, place every combination by those sets, and require the two to agree (`verdict_placement_test.rego`). How many fall in each class is worked out by hand and stated |
| Moving a cell must change an outcome | For each cell of a thresholds table a test moves it and shows the same finding placed differently (`verdict_rules_test.rego`) |
| Many decisions in one test are counted, not named | OPA's test runner is many times slower over a table test whose cases each make a decision. Make hundreds of decisions inside one comprehension that keeps the cases that agree, and state the count |
| Values are shown for one test at a time | `--var-values` prints the value of each variable beside a failure, and keeps every value of every step to do it. Over a decision on hundreds of findings that takes gigabytes. `scripts/check.sh` runs without it, and prints the command that shows the values for one test |

## Adding a data table

1. Add `bundle/gonogo/<table>/data.yaml`, opening with a comment that says what it is and which ADR governs it.
2. Add its shape to `schemas/data/bundle-data.json`. That schema allows no extra keys, so the build fails until this is done.
3. Add the table's path to both lists in `.regal/config.yaml`. Regal does not read YAML.
4. Write its tests with expected values typed out, and add its check to `cells_test.rego`, or to one of the two files beside it when the first is near Regal's limit of 500 lines. Add its name to the list of tables at the end of `cells_release_test.rego`.

## Adding a decision point

The seven of [0026](../docs/adr/0026-policy-engine-opa-sidecar.md) exist. An eighth needs an ADR first. `scripts/check-schemas.py` requires rules and both schemas for every name in `vocabulary.decision_points`, and refuses schemas for any other.

1. Add its name to `vocabulary.decision_points`, and `bundle/gonogo/<point>/<point>.rego`: one package, one rule `decision` marked `entrypoint: true`, a `default` that is the cautious answer, and a rule id of `<point>.default` in it. If the cautious answer reads a table, make it the last `else` instead, as `admission.rego` does and explains.
2. Add `schemas/decisions/<point>/input.json` and `output.json`. Each stands alone: no `$id`, and `$ref` only within the file, because OPA cannot follow a reference to another file. Name the input schema in the package's `# METADATA` comment. Put a condition (`if`, `then`) on the object itself, not under `allOf`: OPA's type checker cannot read a schema with no `type`.
3. Add golden cases under `testdata/fixtures/<point>/`, at least one judged and one that gets the default, and the generic test that runs them.
4. Write the tests. Where a table drives the decision, drive the tests from the table typed out in its test file, not from the data.
5. If the package builds its sets at package level and its functions read them, add its file to `external-reference` in `.regal/config.yaml`. The reason is written there.

## Running the checks

`scripts/check.sh` runs everything, with the pinned tools. It fetches them on first use into `.tools/bin`.

| Step | Command |
| --- | --- |
| The pinned OPA and Regal | `scripts/get-policy-tools.sh` |
| The registry is what `sources/` gives | `uv run --locked --script scripts/build-registry.py --check` |
| The allowed built-ins are up to date | `scripts/policy-capabilities.sh --check` |
| Format | `opa fmt --list --fail policy/bundle` |
| Strict compile | `opa check --strict --bundle --capabilities policy/capabilities.json --schema policy/schemas policy/bundle policy/testdata` |
| Lint | `regal lint bundle`, from `policy/` |
| Tests | `opa test --bundle --capabilities policy/capabilities.json --timeout 60s policy/bundle policy/testdata`. OPA's default of five seconds a test is too short for a table test over every row on a small CI runner |
| Build, and the policy digest | `scripts/build-policy.sh <out-dir>` |

Use `.tools/bin/opa`, not an `opa` from Homebrew or a shell alias. The version matters: one behaviour the first design relied on differed between OPA 1.10 and 1.23.

## The policy digest

`scripts/build-policy.sh` prints it. It is the SHA-256 of the bundle's source files, tests left out, and it names the policy on every decision and briefing ([0027](../docs/adr/0027-policy-bundle-as-a-second-image.md)). The script writes it into the built bundle twice: as the manifest's revision, which OPA reports with each decision, and at `data.gonogo.build.digest`, which the app reads at start. It is not the image digest.

## Moving the OPA or Regal pin

Change the version and every checksum for that tool in [`platform/versions.yaml`](../platform/versions.yaml), run `scripts/policy-capabilities.sh --write`, then `scripts/check.sh`. A failing canary means an OPA behaviour this design relies on has changed. Read that test's comment before changing anything else.
