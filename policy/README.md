# policy

The rules that decide what a briefing says. Open Policy Agent (OPA) runs them as a sidecar in every `api` and `worker` pod, and the app asks at seven fixed points ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). The model never decides a verdict; these files do ([0030](../docs/adr/0030-verdict-thresholds.md)).

Built in phase 7. So far: the tooling, the level comparison and the shared vocabulary. The documents policy reads, the plan and the finding, have their schemas in [app/schemas](../app/schemas/README.md). The seven decision points follow, one or two per change.

Governed by [0026](../docs/adr/0026-policy-engine-opa-sidecar.md) to [0031](../docs/adr/0031-emergency-planning-policy.md). Tested as [0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md) asks. Read them before changing anything here. For how the parts fit together and what the app and the policy promise each other, see [docs/policy.md](../docs/policy.md).

## Layout

| Path | Holds |
| --- | --- |
| `bundle/` | The bundle: Rego and data, and nothing else. `scripts/build-policy.sh` builds it |
| `bundle/.manifest` | One root, `langchain_cloud`, and Rego version 1 |
| `bundle/langchain_cloud/<name>/<name>.rego` | A package, with `<name>_test.rego` beside it. Tests are left out of the built bundle |
| `bundle/langchain_cloud/<table>/data.yaml` | A data table, read as `data.langchain_cloud.<table>` |
| `bundle/langchain_cloud/lib/levels/` | The one place CAP levels are compared |
| `bundle/langchain_cloud/cells/` | The completeness check |
| `bundle/langchain_cloud/canary/` | Tests of OPA itself: the behaviours this design relies on |
| `testdata/` | A second bundle, root `fixtures`: recorded inputs and the decisions expected for them |
| `schemas/data/` | JSON Schemas for the data, checked against the data as OPA built it |
| `schemas/decisions/` | To come: one input and one output schema per decision point |
| `capabilities.allow` | The built-in functions policy may call, each with its reason |
| `capabilities.json` | Generated from the list above. Do not edit |
| `.regal/config.yaml` | Lint settings |

## Rules for writing policy

**Decisions are repeatable.** The time comes in as `input.now`. Policy cannot read the clock, the network or a random source, and cannot print: those built-ins are not in `capabilities.allow`, so a rule that calls one does not compile. To use a new built-in, add a line with its reason and run `scripts/policy-capabilities.sh --write`. The script refuses the forbidden ones.

**Every decision has a cautious default.** Each decision point is one package with one rule, `decision`, and a `default` that is the safe answer ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). The positive branch of a decision states every one of its own conditions. It never relies on the branches above it having stayed silent.

**Compare levels only through `lib/levels`.** Severity, urgency and certainty are ordinal ([0019](../docs/adr/0019-findings-in-cap-vocabulary.md)). `Unknown`, a misspelt level and a missing level have no rank. They are never below a threshold and never at or above one.

**Do not negate a comparison.** In Rego, `not` over a call, a comparison or a membership test of a missing field is undefined, not true. A rule written `not low(finding)` silently drops a finding that has no level. So `lib/levels` returns sets of record indices, and rules combine sets. In a rule, `not` may only be written as `not <name> in <set>`. `scripts/check.sh` enforces this, and `canary_test.rego` shows the behaviour. Tests may negate freely.

**Names are spelt once.** Fixed lists (profiles, domains, verdict classes and the rest) live in `vocabulary/data.yaml`. Quote every value in YAML. The app's schemas repeat these lists, and `scripts/check.sh` fails when a schema's list differs from the one here. To add a name, change the list, `cells_test.rego` and the schema in the same commit.

**Durations and distances are integers** with the unit in the key: `max_age_hours`, `radius_km`.

## Rules for testing policy

| Rule | Why |
| --- | --- |
| Expected values are typed out in the test. A test does not read the table it tests | A test that reads the same data as the rule proves nothing. A change to a table must break a test, and the test changes in the same commit ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)) |
| Every table has a check in `cells_test.rego` | A table test with no cases passes in OPA. The check compares the cells in the data with the cells the tests name, both ways, and refuses an empty set |
| After the `some` lines, a table test holds assertions only | A condition that filters rows drops cases without a failure |
| Every line runs | `scripts/check.sh` requires 100% coverage. The canary directory is left out, because its rules are written to stay undefined |

## Adding a data table

1. Add `bundle/langchain_cloud/<table>/data.yaml`, opening with a comment that says what it is and which ADR governs it.
2. Add its shape to `schemas/data/bundle-data.json`. That schema allows no extra keys, so the build fails until this is done.
3. Add the table's path to both lists in `.regal/config.yaml`. Regal does not read YAML.
4. Write its tests with expected values typed out, and add its check to `cells_test.rego`.

## Running the checks

`scripts/check.sh` runs everything, with the pinned tools. It fetches them on first use into `.tools/bin`.

| Step | Command |
| --- | --- |
| The pinned OPA and Regal | `scripts/get-policy-tools.sh` |
| The allowed built-ins are up to date | `scripts/policy-capabilities.sh --check` |
| Format | `opa fmt --list --fail policy/bundle` |
| Strict compile | `opa check --strict --bundle --capabilities policy/capabilities.json --schema policy/schemas policy/bundle policy/testdata` |
| Lint | `regal lint bundle`, from `policy/` |
| Tests | `opa test --bundle --capabilities policy/capabilities.json policy/bundle policy/testdata` |
| Build, and the policy digest | `scripts/build-policy.sh <out-dir>` |

Use `.tools/bin/opa`, not an `opa` from Homebrew or a shell alias. The version matters: one behaviour the first design relied on differed between OPA 1.10 and 1.23.

## The policy digest

`scripts/build-policy.sh` prints it. It is the SHA-256 of the bundle's source files, tests left out, and it names the policy on every decision and briefing ([0027](../docs/adr/0027-policy-bundle-as-a-second-image.md)). The script writes it into the built bundle twice: as the manifest's revision, which OPA reports with each decision, and at `data.langchain_cloud.build.digest`, which the app reads at start. It is not the image digest.

## Moving the OPA or Regal pin

Change the version and every checksum for that tool in [`platform/versions.yaml`](../platform/versions.yaml), run `scripts/policy-capabilities.sh --write`, then `scripts/check.sh`. A failing canary means an OPA behaviour this design relies on has changed. Read that test's comment before changing anything else.
