#!/usr/bin/env bash
#
# check.sh: run every check that needs no cloud credentials. CI runs exactly
# this script (.github/workflows/check.yml), so a clean run here means a clean
# run there. CLAUDE.md requires it to pass before a change is done.
#
# Usage:
#   scripts/check.sh
#
# Checks, in order:
#   1. OpenTofu formatting
#   2. tofu validate for every bootstrap layer and stack
#   3. Module tests (*.tftest.hcl)
#   4. Topic specs (ADR 0005): each file in topics/ against
#      schema/topic.schema.json and named after its topic, and every case in
#      schema/tests/topic rejected
#   5. Charts (ADR 0013): the pinned upstream charts with platform/operators'
#      values, and each chart in platform/ and charts/ with each cloud's
#      values, are linted, rendered by the pinned Helm and checked by
#      kubeconform against Kubernetes' schemas and the operators' own
#      (Strimzi, External Secrets, the AWS Load Balancer Controller), read
#      from their CRDs, with no unknown field allowed
#   6. Source specs (ADR 0021): every file in sources/ against
#      schema/source.schema.json, and the policy bundle's registry is what
#      those files give
#   7. Policy (ADR 0027): the allowed built-ins, format, strict compile,
#      the negation rule, lint, tests, full coverage, the bundle build and
#      the built data against its schema
#   8. Schemas (ADR 0017, 0019, 0020): the plan, finding, briefing and label
#      schemas are strict, their lists of names match the policy vocabulary,
#      their valid examples pass and every invalid case is rejected by the
#      rule it names. The schemas of each policy decision (ADR 0026) are
#      held to the same, and the golden cases are checked against them.
#      Every source an example names is in the registry
#   9. App (ADR 0009): the Python project in app/ is formatted, passes the
#      linter and the type checker in strict mode, and its tests pass
#  10. Web (ADR 0032, 0038): the web app in web/ carries the policy bundle's
#      emergency text unchanged and the plan and briefing types app/schemas give,
#      with the code that checks an opened pack's briefing against them,
#      passes the type and accessibility checks of
#      svelte-check and its unit tests, builds, and passes the interface
#      checks in Chromium and WebKit
#  11. GitHub Actions workflows (actionlint)
#  12. Diagrams: the committed SVGs match what their sources generate
#  13. Relative links in Markdown files resolve
#  14. Shell script syntax, and shellcheck when it is installed
#
# A step whose inputs do not exist yet says so and passes. Event schema
# checks join when schema/ has them.
#
# Requires: tofu, uv (for uvx), python3, curl and tar. OPA and Regal are
# fetched at their pinned versions by scripts/get-policy-tools.sh, and Helm,
# kubeconform and the upstream charts by scripts/get-chart-tools.sh. The Python packages of
# the schema check and the registry build are pinned in the .lock file beside
# each script, and the app's in app/uv.lock. uv fetches the app's Python when
# it is not installed. The App step makes the download pack's PDF, which needs
# pango (brew install pango; on Debian and Ubuntu, the packages
# .github/workflows/check.yml installs). The web step needs Node at the version in web/.nvmrc,
# switched to through nvm when it is installed, and Playwright's Chromium and
# WebKit (npx playwright install chromium webkit, once). Written for bash 3.2,
# the version macOS ships.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

step() { printf '\n== %s ==\n' "$1"; }

for tool in tofu uv uvx python3 curl tar; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "$tool is required but not installed" >&2
    exit 1
  fi
done

# One scratch directory for every step that writes files. The working tree is
# never touched.
scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT

# In CI every directory starts uninitialised; share one provider download
# between them.
if [ -n "${CI:-}" ] && [ -z "${TF_PLUGIN_CACHE_DIR:-}" ]; then
  export TF_PLUGIN_CACHE_DIR="${RUNNER_TEMP:-/tmp}/tofu-plugin-cache"
  mkdir -p "$TF_PLUGIN_CACHE_DIR"
fi

step "Formatting"
tofu fmt -check -recursive -diff
echo "ok"

step "Validate"
for dir in bootstrap/* stacks/*; do
  [ -d "$dir" ] || continue
  ls "$dir"/*.tf >/dev/null 2>&1 || continue
  # A directory already initialised is left as it is; otherwise initialise
  # without a backend, which needs no credentials.
  if [ ! -d "$dir/.terraform" ]; then
    tofu -chdir="$dir" init -backend=false -input=false >/dev/null
  fi
  printf '%-18s ' "$dir"
  tofu -chdir="$dir" validate -no-color | head -n 1
done

step "Module tests"
found=0
for dir in modules/*; do
  [ -d "$dir/tests" ] || continue
  found=1
  echo "$dir"
  tofu -chdir="$dir" init -backend=false -input=false >/dev/null
  tofu -chdir="$dir" test -no-color
done
[ "$found" -eq 1 ] || echo "no module tests yet"

step "Topic specs"
if [ -f schema/topic.schema.json ] && ls topics/*.yaml >/dev/null 2>&1; then
  uvx --quiet check-jsonschema==0.33.0 --check-metaschema schema/topic.schema.json
  uvx --quiet check-jsonschema==0.33.0 --schemafile schema/topic.schema.json topics/*.yaml
  # A topic's file is named after it, so two files cannot name one topic.
  for spec in topics/*.yaml; do
    name="$(awk '$1 == "name:" { print $2; exit }' "$spec")"
    if [ "$spec" != "topics/$name.yaml" ]; then
      echo "$spec names the topic $name; the file must be topics/$name.yaml" >&2
      exit 1
    fi
  done
  # Each rule rejects what it should: every case here must fail.
  cases=0
  for case in schema/tests/topic/*.yaml; do
    cases=$((cases + 1))
    if uvx --quiet check-jsonschema==0.33.0 --schemafile schema/topic.schema.json "$case" >/dev/null 2>&1; then
      echo "$case was accepted; the topic schema should reject it" >&2
      exit 1
    fi
  done
  echo "$cases invalid cases rejected"
else
  echo "no topic schema or specs yet"
fi

step "Charts"
# The pinned Helm and kubeconform, and the upstream charts at their pins
# (platform/versions.yaml). Helm keeps its cache and settings in the scratch
# directory, so nothing from the user's own Helm takes part.
scripts/get-chart-tools.sh
helm="$ROOT/.tools/bin/helm"
kubeconform="$ROOT/.tools/bin/kubeconform"
export HELM_CACHE_HOME="$scratch/helm/cache" HELM_CONFIG_HOME="$scratch/helm/config" HELM_DATA_HOME="$scratch/helm/data"
pin() { awk -v key="$1:" '$1 == key { print $2; exit }' platform/versions.yaml; }
strimzi_chart=".tools/charts/strimzi-kafka-operator-helm-3-chart-$(pin strimzi).tgz"
eso_chart=".tools/charts/external-secrets-$(pin external-secrets).tgz"
lbc_chart=".tools/charts/aws-load-balancer-controller-$(pin aws-load-balancer-controller).tgz"

# Render everything first: the upstream chart, then each chart of our own
# with each cloud's values. CRDs are not rendered: Helm installs a chart's
# crds/ as they are, and they are where the operators' schemas come from.
rendered="$scratch/rendered"
mkdir -p "$rendered"
"$helm" template strimzi "$strimzi_chart" --namespace kafka >"$rendered/strimzi.yaml"
# External Secrets renders its CRDs from templates; the render is also where
# their schemas are read from. Both operators get the values deploy.sh gives
# them (platform/operators), with a stand-in for the VPC.
"$helm" template external-secrets "$eso_chart" --namespace external-secrets \
  -f platform/operators/external-secrets.yaml >"$rendered/external-secrets.yaml"
"$helm" template aws-load-balancer-controller "$lbc_chart" --namespace kube-system \
  -f platform/operators/aws-load-balancer-controller.yaml --set vpcId=vpc-0123456789abcdef0 \
  >"$rendered/aws-load-balancer-controller.yaml"
found=0
for chart in platform/*/Chart.yaml charts/*/Chart.yaml; do
  [ -f "$chart" ] || continue
  found=1
  dir="$(dirname "$chart")"
  name="$(basename "$dir")"
  # What deploy.sh sets from bootstrap's outputs has stand-ins in
  # values-check.yaml, where a chart needs any.
  check_values=()
  if [ -f "$dir/values-check.yaml" ]; then
    check_values=(-f "$dir/values-check.yaml")
  fi
  for cloud in aws gcp azure; do
    values="$dir/values-$cloud.yaml"
    if [ ! -f "$values" ]; then
      echo "$dir has no values-$cloud.yaml" >&2
      exit 1
    fi
    if ! "$helm" lint --strict --quiet "$dir" -f "$values" ${check_values[@]+"${check_values[@]}"} >"$scratch/lint.log" 2>&1; then
      cat "$scratch/lint.log"
      exit 1
    fi
    # Helm notes each link it follows, such as platform/kafka/topics.
    "$helm" template "$name" "$dir" -f "$values" ${check_values[@]+"${check_values[@]}"} 2>"$scratch/template.log" >"$rendered/$name-$cloud.yaml" || {
      cat "$scratch/template.log"
      exit 1
    }
  done
  # A local overlay is laid over the AWS values on the local cluster
  # (scripts/deploy.sh local), so it is checked the same way.
  if [ -f "$dir/values-local.yaml" ]; then
    "$helm" lint --strict --quiet "$dir" -f "$dir/values-aws.yaml" -f "$dir/values-local.yaml" >"$scratch/lint.log" 2>&1 || {
      cat "$scratch/lint.log"
      exit 1
    }
    "$helm" template "$name" "$dir" -f "$dir/values-aws.yaml" -f "$dir/values-local.yaml" \
      2>"$scratch/template.log" >"$rendered/$name-local.yaml" || {
      cat "$scratch/template.log"
      exit 1
    }
  fi
done

# The Kafka chart runs the Kafka version that is pinned, and makes one topic
# for each file in topics/ (ADR 0005).
if [ -f platform/kafka/Chart.yaml ]; then
  chart_kafka="$(awk '$1 == "kafka:" { inside = 1; next } inside && $1 == "version:" { print $2; exit }' platform/kafka/values.yaml)"
  if [ "$chart_kafka" != "$(pin kafka)" ]; then
    echo "platform/kafka/values.yaml runs Kafka $chart_kafka; platform/versions.yaml pins $(pin kafka)" >&2
    exit 1
  fi
  specs=0
  for spec in topics/*.yaml; do
    [ -f "$spec" ] && specs=$((specs + 1))
  done
  for cloud in aws gcp azure; do
    made="$(grep -c '^kind: KafkaTopic$' "$rendered/kafka-$cloud.yaml" || true)"
    if [ "$made" != "$specs" ]; then
      echo "the Kafka chart makes $made topics for $cloud; topics/ has $specs" >&2
      exit 1
    fi
  done
  echo "Kafka $chart_kafka, $specs topics in each cloud"

  # The mesh, from values-check.yaml, which lists all three clouds: each
  # cloud reads the other two and never itself (ADR 0006, 0007).
  for cloud in aws gcp azure; do
    file="$rendered/kafka-$cloud.yaml"
    own="$(awk -v c="$cloud:" '$1 == c { inside = 1; next } inside && $1 == "egressIP:" { print $2; exit }' platform/kafka/values-check.yaml)"
    mirrors="$(grep -c '^    - source:$' "$file" || true)"
    secrets="$(grep -c '^kind: ExternalSecret$' "$file" || true)"
    users="$(grep -Ec '^  name: mm2-(aws|gcp|azure)$' "$file" || true)"
    if [ "$mirrors" != 2 ] || [ "$secrets" != 2 ] || [ "$users" != 2 ]; then
      echo "the mesh in $cloud has $mirrors mirrors, $secrets external secrets and $users mm2 users; each should be 2" >&2
      exit 1
    fi
    if grep -q "^  name: mm2-$cloud\$" "$file" || grep -q "alias: $cloud\$" <(sed -n '/^  mirrors:/,$p' "$file") || grep -qF -- "- $own/32" "$file"; then
      echo "the mesh in $cloud reads from or admits $cloud itself" >&2
      exit 1
    fi
  done
  echo "the mesh: each cloud reads the other two"

  # The local clusters' mesh: node ports and the Kubernetes store, rendered
  # for kubeconform below.
  "$helm" template kafka platform/kafka -f platform/kafka/values-aws.yaml -f platform/kafka/values-local.yaml \
    -f platform/kafka/values-check.yaml 2>"$scratch/template.log" >"$rendered/kafka-local-mesh.yaml" || {
    cat "$scratch/template.log"
    exit 1
  }
fi

# The operators' kinds are checked against their own CRDs, Kubernetes' kinds
# against kubeconform's catalogue at a pinned commit, for the clusters'
# version. Both are gathered into one folder first, so kubeconform reads no
# network (scripts/kube-schemas.py).
schemas="$scratch/kube-schemas"
uv run --quiet --locked --script scripts/kube-schemas.py crds "$schemas" \
  "$strimzi_chart" "$lbc_chart" "$rendered/external-secrets.yaml"
uv run --quiet --locked --script scripts/kube-schemas.py kubernetes "$schemas" \
  "$(pin kubernetes)" "$(pin kubernetes-json-schema)" "$rendered"/*.yaml
for file in "$rendered"/*.yaml; do
  printf '%-18s ' "$(basename "$file" .yaml)"
  "$kubeconform" -strict -summary -skip CustomResourceDefinition \
    -schema-location "$schemas/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json" \
    -schema-location "$schemas/{{.ResourceKind}}{{.KindSuffix}}.json" \
    "$file"
done
[ "$found" -eq 1 ] || echo "no charts of our own yet"

step "Source specs"
if [ -f schema/source.schema.json ] && ls sources/*.yaml >/dev/null 2>&1; then
  # One script checks the files and compares the registry policy reads with
  # what they give. It runs before the Policy step, so policy is never tested
  # against a registry that sources/ no longer describes.
  uv run --quiet --locked --script scripts/build-registry.py --check
else
  echo "no source schema or specs yet"
fi

step "Policy"
if [ -d policy/bundle ]; then
  # The pinned OPA and Regal, never whatever is on PATH: policy is tested on
  # the version that serves it (platform/versions.yaml, ADR 0026).
  scripts/get-policy-tools.sh
  opa="$ROOT/.tools/bin/opa"
  regal="$ROOT/.tools/bin/regal"
  caps=policy/capabilities.json

  scripts/policy-capabilities.sh --check

  "$opa" fmt --list --fail policy/bundle policy/system
  echo "format ok"

  # Strict mode, only the allowed built-ins, and only input fields that the
  # package's schema declares.
  "$opa" check --strict --bundle --capabilities "$caps" --schema policy/schemas \
    policy/bundle policy/testdata policy/system
  echo "check ok"

  python3 - <<'PY'
# In policy rules, "not" may only be written as "not <name> in <set>". Rego
# makes "not" over a call or a comparison of a missing field undefined, not
# true, so a finding with no level would drop out of a rule without a sound
# (policy/README.md, canary_test.rego). Tests are free to negate.
import pathlib
import re
import sys

allowed = re.compile(r"not [a-z_][a-z0-9_]* in [a-z_][a-z0-9_.]*")
strings = re.compile(r'"(?:\\.|[^"\\])*"|`[^`]*`')
bad = []
for path in sorted([*pathlib.Path("policy/bundle").rglob("*.rego"), *pathlib.Path("policy/system").rglob("*.rego")]):
    if path.name.endswith("_test.rego"):
        continue
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        code = strings.sub('""', line).split("#", 1)[0].strip()
        if re.search(r"\bnot\b", code) and not allowed.fullmatch(code):
            bad.append(f"{path}:{number}: {line.strip()}")
for b in bad:
    print("negation:", b)
if bad:
    sys.exit('write these as set membership: "not <name> in <set>"')
print("negation ok")
PY

  (cd policy && "$regal" lint bundle system)

  # OPA gives each test five seconds unless told otherwise. A table test over
  # every row of the requirement tables is one test, and tests run side by
  # side, so on a small CI runner it can pass that with nothing wrong. A
  # minute still stops a rule that never finishes.
  limit=60s

  # The tests run without --var-values. That flag makes the runner keep the
  # value of every variable at every step, to print beside a failure. The
  # verdict's tests place hundreds of findings in one decision, and with the
  # flag they take gigabytes of memory and minutes. So a failure prints the
  # command that shows the values for one test.
  if ! "$opa" test --bundle --capabilities "$caps" --schema policy/schemas \
    --fail-on-empty --timeout "$limit" policy/bundle policy/testdata policy/system; then
    echo "to see the values behind a failure, run that test alone:"
    echo "  .tools/bin/opa test --bundle --capabilities $caps --schema policy/schemas \\"
    echo "    --var-values --timeout $limit --run '<test name>' policy/bundle policy/testdata"
    exit 1
  fi

  # Every line of every rule and test must run. The canary directory is left
  # out: its rules are written to stay undefined.
  if ! "$opa" test --bundle --capabilities "$caps" --coverage --threshold 100 \
    --timeout "$limit" --ignore canary policy/bundle policy/testdata policy/system \
    >/dev/null 2>"$scratch/coverage.err"; then
    cat "$scratch/coverage.err"
    "$opa" test --bundle --capabilities "$caps" --coverage --format=json \
      --timeout "$limit" --ignore canary policy/bundle policy/testdata policy/system >"$scratch/coverage.json" || true
    python3 - "$scratch/coverage.json" <<'PY'
# Name the lines that no test ran.
import json
import sys

with open(sys.argv[1], encoding="utf-8") as f:
    files = json.load(f).get("files", {})
for name, report in sorted(files.items()):
    for gap in report.get("not_covered") or []:
        print(f"not covered: {name}:{gap['start']['row']}-{gap['end']['row']}")
PY
    exit 1
  fi
  echo "coverage 100%"

  # Build the bundle, then check the data as OPA merged it, not as it was
  # typed (ADR 0027).
  digest="$(scripts/build-policy.sh "$scratch/policy")"
  echo "bundle builds: $digest"
  uvx --quiet check-jsonschema==0.33.0 --check-metaschema policy/schemas/data/*.json
  uvx --quiet check-jsonschema==0.33.0 --schemafile policy/schemas/data/bundle-data.json \
    "$scratch/policy/data.json"
else
  echo "no policy yet"
fi

step "Schemas"
if ls app/schemas/*/*.schema.json >/dev/null 2>&1; then
  # The schemas' lists of names are compared with the policy data as OPA
  # built it, so this step needs the bundle the Policy step made.
  if [ ! -f "$scratch/policy/data.json" ]; then
    echo "the schema check needs the built policy data, and policy/bundle is missing" >&2
    exit 1
  fi
  uv run --quiet --locked --script scripts/check-schemas.py --data "$scratch/policy/data.json"
else
  echo "no schemas yet"
fi

step "App"
if [ -f app/pyproject.toml ]; then
  # The app's own tools, at the versions in app/uv.lock: --locked fails when
  # the lock no longer matches pyproject.toml, and never rewrites it. The
  # environment and every cache go in the scratch directory, so the working
  # tree is never touched and nothing an earlier run left can pass a check.
  (
    cd app
    export UV_PROJECT_ENVIRONMENT="$scratch/app/venv"
    export RUFF_CACHE_DIR="$scratch/app/ruff"
    export MYPY_CACHE_DIR="$scratch/app/mypy"
    export PYTHONDONTWRITEBYTECODE=1
    # The policy tests ask the bundle the Policy step built, so they test the
    # bundle this run checked (app/README.md).
    export GONOGO_POLICY_BUILT="$scratch/policy"
    uv run --quiet --locked ruff format --check .
    uv run --quiet --locked ruff check .
    uv run --quiet --locked mypy
    uv run --quiet --locked pytest -p no:cacheprovider
  )
else
  echo "no app yet"
fi

step "Web"
if [ -f web/package.json ]; then
  # The Node the web app is pinned to. nvm is a shell function, so it is
  # loaded here when the Node on PATH is another major version.
  wanted="$(cut -d. -f1 web/.nvmrc)"
  have="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo none)"
  if [ "$have" != "$wanted" ] && [ -s "${NVM_DIR:-$HOME/.nvm}/nvm.sh" ]; then
    set +u
    # shellcheck disable=SC1091
    . "${NVM_DIR:-$HOME/.nvm}/nvm.sh"
    nvm use --silent "$(cat web/.nvmrc)" >/dev/null
    set -u
    have="$(node -p 'process.versions.node.split(".")[0]')"
  fi
  if [ "$have" != "$wanted" ]; then
    echo "the web app needs Node $(cat web/.nvmrc) (web/.nvmrc); this is Node $have" >&2
    exit 1
  fi
  # A copy in the scratch directory, so npm, the build and the browsers'
  # results never touch the working tree. npm's own cache makes it quick.
  mkdir -p "$scratch/web"
  tar -C web --exclude=./node_modules --exclude=./dist --exclude=./test-results -cf - . | tar -C "$scratch/web" -xf -
  (
    cd "$scratch/web"
    npm ci --prefer-offline --no-audit --no-fund --loglevel=error
    # The emergency text the app carries is the bundle's, word for word.
    node scripts/policy.mjs "$scratch/policy/data.json" "$scratch/web-policy.json"
    if ! cmp -s src/generated/policy.json "$scratch/web-policy.json"; then
      echo "web/src/generated/policy.json differs from the policy bundle; run in web/:" >&2
      echo "  node scripts/policy.mjs <the built bundle's data.json>" >&2
      diff src/generated/policy.json "$scratch/web-policy.json" >&2 || true
      exit 1
    fi
    echo "policy text ok"
    mkdir -p "$scratch/web-types"
    node scripts/types.mjs "$ROOT/app/schemas" "$scratch/web-types/"
    for typed in plan briefing; do
      if ! cmp -s "src/generated/$typed.ts" "$scratch/web-types/$typed.ts"; then
        echo "web/src/generated/$typed.ts differs from app/schemas; run in web/:" >&2
        echo "  node scripts/types.mjs ../app/schemas" >&2
        diff "src/generated/$typed.ts" "$scratch/web-types/$typed.ts" >&2 || true
        exit 1
      fi
    done
    echo "plan and briefing types ok"
    # The code that checks a briefing read from a pack is the schemas'.
    node scripts/checker.mjs "$ROOT/app/schemas" "$scratch/web-types/"
    for written in checker.js checker.d.ts; do
      if ! cmp -s "src/generated/$written" "$scratch/web-types/$written"; then
        echo "web/src/generated/$written differs from app/schemas; run in web/:" >&2
        echo "  node scripts/checker.mjs ../app/schemas" >&2
        exit 1
      fi
    done
    echo "briefing checker ok"
    npm run --silent check
    export GONOGO_SCHEMAS="$ROOT/app/schemas"
    npm run --silent test
    npm run --silent build
    PLAYWRIGHT_OUTPUT="$scratch/web-results" npx playwright test --reporter=dot
  )
else
  echo "no web app yet"
fi

step "Workflows"
if ls .github/workflows/*.yml >/dev/null 2>&1; then
  # actionlint runs shellcheck on each run: block when shellcheck is
  # installed.
  uvx --quiet --from actionlint-py==1.7.12.25 actionlint .github/workflows/*.yml
  echo "ok"
else
  echo "no workflows"
fi

step "Diagrams"
# Regenerate into a scratch copy, so the working tree is never touched, and
# compare with what is committed. The pinned interpreter keeps coordinates
# stable (diagrams/README.md).
cp -R diagrams "$scratch/diagrams"
uv run --quiet --no-project --python 3.9 python "$scratch/diagrams/gen-diagrams.py" >"$scratch/gen.log"
if grep -q 'WARNING\|ERROR' "$scratch/gen.log"; then
  cat "$scratch/gen.log"
  echo "diagram generation reported problems" >&2
  exit 1
fi
stale=0
for svg in "$scratch"/diagrams/*.svg; do
  name="$(basename "$svg")"
  if ! cmp -s "$svg" "diagrams/$name"; then
    echo "out of date: diagrams/$name (run: uv run --no-project --python 3.9 python diagrams/gen-diagrams.py)"
    stale=1
  fi
done
[ "$stale" -eq 0 ] || exit 1
echo "ok"

step "Markdown links"
python3 - <<'PY'
# Every relative link in a tracked Markdown file must point at a file or
# directory that exists. Web links and in-page anchors are not checked.
# Names are read apart by NUL and link targets are decoded, so a file with a
# space in its name is checked, and a link to it written with %20 is found.
import pathlib, re, subprocess, sys, urllib.parse
listed = subprocess.run(["git", "ls-files", "-z", "*.md"], capture_output=True, text=True, check=True).stdout
files = [name for name in listed.split("\0") if name]
link = re.compile(r"\]\(([^)\s]+)\)")
broken = []
for f in files:
    base = pathlib.Path(f).parent
    text = re.sub(r"```.*?```", "", pathlib.Path(f).read_text(encoding="utf-8"), flags=re.S)
    for target in link.findall(text):
        if re.match(r"[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
            continue
        path = urllib.parse.unquote(target.split("#", 1)[0])
        if path and not (base / path).exists():
            broken.append(f"{f}: {target}")
for b in broken:
    print("broken link:", b)
print(f"{len(files)} files checked")
sys.exit(1 if broken else 0)
PY

step "Shell scripts"
for script in scripts/*.sh; do
  bash -n "$script"
done
echo "syntax ok"
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck scripts/*.sh
  echo "shellcheck ok"
else
  echo "shellcheck not installed; skipped"
fi

printf '\nAll checks passed.\n'
