# policy

The rules that decide what a briefing says. Open Policy Agent (OPA) runs them as a sidecar in every `api` and `worker` pod, and the app asks at seven fixed points ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). The model never decides a verdict; these files do ([0030](../docs/adr/0030-verdict-thresholds.md)).

Built in phase 7. So far: the tooling, the level comparison, the shared vocabulary, and four of the seven decision points, with the tables they read: the source plan and the sufficiency check ([0029](../docs/adr/0029-source-requirements-policy.md)), the emergency plan check ([0031](../docs/adr/0031-emergency-planning-policy.md)), and the verdict ([0030](../docs/adr/0030-verdict-thresholds.md)). The documents policy reads, the plan and the finding, have their schemas in [app/schemas](../app/schemas/README.md). The other three decision points follow, one or two per change.

**The values in the tables are provisional.** The requirement rows, the lead-time horizons, the source registry, the emergency tables, the emergency numbers, the wording of the fixed sentences, and the verdict's thresholds, its rows of what always blocks and its caps are first drafts, written to be cautious. A person checks every emergency number against the country's own authority, and reads every fixed sentence, before the app is opened to the public ([0031](../docs/adr/0031-emergency-planning-policy.md)). They are the project owner's to set ([0030](../docs/adr/0030-verdict-thresholds.md)). The registry is written by hand until `sources/` exists in phase 8, and says so in `data.langchain_cloud.registry.provisional`.

Governed by [0026](../docs/adr/0026-policy-engine-opa-sidecar.md) to [0031](../docs/adr/0031-emergency-planning-policy.md). Tested as [0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md) asks. Read them before changing anything here. For how the parts fit together and what the app and the policy promise each other, see [docs/policy.md](../docs/policy.md).

## Layout

| Path | Holds |
| --- | --- |
| `bundle/` | The bundle: Rego and data, and nothing else. `scripts/build-policy.sh` builds it |
| `bundle/.manifest` | One root, `langchain_cloud`, and Rego version 1 |
| `bundle/langchain_cloud/<name>/<name>.rego` | A package, with `<name>_test.rego` beside it. Tests are left out of the built bundle |
| `bundle/langchain_cloud/<table>/data.yaml` | A data table, read as `data.langchain_cloud.<table>` |
| `bundle/langchain_cloud/sources/plan/`, `sources/sufficiency/` | Two decision points: which sources to ask, and whether enough answered |
| `bundle/langchain_cloud/emergency/` | A decision point: whether the emergency plan holds what the profile requires, and whether every way out is lost |
| `bundle/langchain_cloud/verdict/` | A decision point: the class of the verdict, what blocks, what is short, the conditions, and when it expires |
| `bundle/langchain_cloud/profiles/<profile>/<table>/data.yaml` | A profile's tables. So far `requirements`: what must answer, by domain and lead time. `emergency`: what the emergency plan must contain. And `thresholds`: what blocks a plan, and how long a verdict holds |
| `bundle/langchain_cloud/registry/`, `lead_time/` | The sources policy knows, and each domain's horizon in hours |
| `bundle/langchain_cloud/numbers/`, `text/` | Emergency telephone numbers by country, and the fixed sentences a briefing carries |
| `bundle/langchain_cloud/lib/requirements/` | Lead times and requirement rows, read the same way by both source decisions |
| `bundle/langchain_cloud/lib/phone/`, `lib/units/` | The lookup of emergency numbers, and the units written once: an hour, a kilometre |
| `bundle/langchain_cloud/lib/levels/` | The one place CAP levels are compared |
| `bundle/langchain_cloud/cells/` | The completeness check |
| `bundle/langchain_cloud/canary/` | Tests of OPA itself: the behaviours this design relies on |
| `testdata/fixtures/<point>/<case>/data.json` | Golden cases: an `input` and the `decision` expected for it. A second bundle, root `fixtures`, never shipped |
| `schemas/data/` | JSON Schemas for the data, checked against the data as OPA built it |
| `schemas/decisions/<point>/input.json`, `output.json` | What a decision point is asked, and what it answers. OPA reads the first when it compiles the package |
| `capabilities.allow` | The built-in functions policy may call, each with its reason |
| `capabilities.json` | Generated from the list above. Do not edit |
| `.regal/config.yaml` | Lint settings |

## Rules for writing policy

**Decisions are repeatable.** The time comes in as `input.now`. Policy cannot read the clock, the network or a random source, and cannot print: those built-ins are not in `capabilities.allow`, so a rule that calls one does not compile. To use a new built-in, add a line with its reason and run `scripts/policy-capabilities.sh --write`. The script refuses the forbidden ones.

**Every decision has a cautious default.** Each decision point is one package with one rule, `decision`, and a `default` that is the safe answer ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). The positive branch of a decision states every one of its own conditions. It never relies on the branches above it having stayed silent.

**A decision reads only what its input schema declares.** Each decision package names its input schema in a `# METADATA` comment, and the compile step rejects a read of any other field. The schemas are closed: the app sends each point the facts that point's schema lists, and nothing else.

**The cautious answer is the one that is left.** A status, a class or a pass is established by a positive test. What no test establishes falls to the cautious name: a source whose facts do not add up is `unreachable`, never `answered`.

**Compare levels only through `lib/levels`.** Severity, urgency and certainty are ordinal ([0019](../docs/adr/0019-findings-in-cap-vocabulary.md)). `Unknown`, a misspelt level and a missing level have no rank. They are never below a threshold and never at or above one.

**Do not negate a comparison.** In Rego, `not` over a call, a comparison or a membership test of a missing field is undefined, not true. A rule written `not low(finding)` silently drops a finding that has no level. So `lib/levels` returns sets of record indices, and rules combine sets. In a rule, `not` may only be written as `not <name> in <set>`. `scripts/check.sh` enforces this, and `canary_test.rego` shows the behaviour. Tests may negate freely.

**Names are spelt once.** Fixed lists (profiles, domains, verdict classes and the rest) live in `vocabulary/data.yaml`. Quote every value in YAML. The app's schemas repeat these lists, and `scripts/check.sh` fails when a schema's list differs from the one here. To add a name, change the list, `cells_test.rego` and the schema in the same commit.

**Durations and distances are integers** with the unit in the key: `max_age_hours`, `max_distance_km`. Convert only through `lib/units`.

**Fixed text is data, word for word.** A sentence a briefing shows comes from `text/data.yaml`, chosen by a rule. A rule never builds a sentence, and no model writes one ([0031](../docs/adr/0031-emergency-planning-policy.md)). The test types every sentence out again, so no word changes without being read twice.

**Quote country codes.** YAML 1.1 reads a bare `NO`, Norway's code, as false. The pinned OPA does not, and a canary says so, but the numbers table quotes its keys all the same.

## Rules for testing policy

| Rule | Why |
| --- | --- |
| Expected values are typed out in the test. A test does not read the table it tests | A test that reads the same data as the rule proves nothing. A change to a table must break a test, and the test changes in the same commit ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)) |
| Every table has a check in `cells_test.rego` | A table test with no cases passes in OPA. The check compares the cells in the data with the cells the tests name, both ways, and refuses an empty set |
| After the `some` lines, a table test holds assertions only | A condition that filters rows drops cases without a failure |
| Every line runs | `scripts/check.sh` requires 100% coverage. The canary directory is left out, because its rules are written to stay undefined |
| A filter that picks cases has its count stated | Cases picked out of a table by a condition can come to none. A test beside them states how many there are |
| Every decision point has golden cases, and both kinds | One generic test runs every case in `testdata/fixtures/<point>/`. `scripts/check-schemas.py` checks each case against the point's schemas: the default answer goes with an input the schema rejects, and with no other. Where the default lacks a key a judged answer has, as the verdict's lacks `valid_until`, the output schema must reject each with the other's shape |
| Tests of the shipped tables do not swap the data | A rule the shipped tables cannot show, such as a row that asks for more authority than its source has, is tested apart, with a table of its own (`sufficiency_rules_test.rego`) |
| A table that decides by comparison has a second implementation | The verdict compares levels by rank. Its tests type out, as plain sets, the levels and tiers that block for each profile, place every combination by those sets, and require the two to agree (`verdict_placement_test.rego`). How many fall in each class is worked out by hand and stated |
| Moving a cell must change an outcome | For each cell of a thresholds table a test moves it and shows the same finding placed differently (`verdict_rules_test.rego`) |
| Many decisions in one test are counted, not named | OPA's test runner is many times slower over a table test whose cases each make a decision. Make hundreds of decisions inside one comprehension that keeps the cases that agree, and state the count |
| Values are shown for one test at a time | `--var-values` prints the value of each variable beside a failure, and keeps every value of every step to do it. Over a decision on hundreds of findings that takes gigabytes. `scripts/check.sh` runs without it, and prints the command that shows the values for one test |

## Adding a data table

1. Add `bundle/langchain_cloud/<table>/data.yaml`, opening with a comment that says what it is and which ADR governs it.
2. Add its shape to `schemas/data/bundle-data.json`. That schema allows no extra keys, so the build fails until this is done.
3. Add the table's path to both lists in `.regal/config.yaml`. Regal does not read YAML.
4. Write its tests with expected values typed out, and add its check to `cells_test.rego`.

## Adding a decision point

1. Add `bundle/langchain_cloud/<point>/<point>.rego`: one package, one rule `decision` marked `entrypoint: true`, a `default` that is the cautious answer, and a rule id of `<point>.default` in it.
2. Add `schemas/decisions/<point>/input.json` and `output.json`. Each stands alone: no `$id`, and `$ref` only within the file, because OPA cannot follow a reference to another file. Name the input schema in the package's `# METADATA` comment. Put a condition (`if`, `then`) on the object itself, not under `allOf`: OPA's type checker cannot read a schema with no `type`.
3. Add golden cases under `testdata/fixtures/<point>/`, at least one judged and one that gets the default, and the generic test that runs them.
4. Write the tests. Where a table drives the decision, drive the tests from the table typed out in its test file, not from the data.
5. If the package builds its sets at package level and its functions read them, add its file to `external-reference` in `.regal/config.yaml`. The reason is written there.

## Running the checks

`scripts/check.sh` runs everything, with the pinned tools. It fetches them on first use into `.tools/bin`.

| Step | Command |
| --- | --- |
| The pinned OPA and Regal | `scripts/get-policy-tools.sh` |
| The allowed built-ins are up to date | `scripts/policy-capabilities.sh --check` |
| Format | `opa fmt --list --fail policy/bundle` |
| Strict compile | `opa check --strict --bundle --capabilities policy/capabilities.json --schema policy/schemas policy/bundle policy/testdata` |
| Lint | `regal lint bundle`, from `policy/` |
| Tests | `opa test --bundle --capabilities policy/capabilities.json --timeout 60s policy/bundle policy/testdata`. OPA's default of five seconds a test is too short for a table test over every row on a small CI runner |
| Build, and the policy digest | `scripts/build-policy.sh <out-dir>` |

Use `.tools/bin/opa`, not an `opa` from Homebrew or a shell alias. The version matters: one behaviour the first design relied on differed between OPA 1.10 and 1.23.

## The policy digest

`scripts/build-policy.sh` prints it. It is the SHA-256 of the bundle's source files, tests left out, and it names the policy on every decision and briefing ([0027](../docs/adr/0027-policy-bundle-as-a-second-image.md)). The script writes it into the built bundle twice: as the manifest's revision, which OPA reports with each decision, and at `data.langchain_cloud.build.digest`, which the app reads at start. It is not the image digest.

## Moving the OPA or Regal pin

Change the version and every checksum for that tool in [`platform/versions.yaml`](../platform/versions.yaml), run `scripts/policy-capabilities.sh --write`, then `scripts/check.sh`. A failing canary means an OPA behaviour this design relies on has changed. Read that test's comment before changing anything else.
