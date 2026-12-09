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
#   4. Topic specs against schema/topic.schema.json (ADR 0005)
#   5. GitHub Actions workflows (actionlint)
#   6. Diagrams: the committed SVGs match what their sources generate
#   7. Relative links in Markdown files resolve
#   8. Shell script syntax, and shellcheck when it is installed
#
# A step whose inputs do not exist yet says so and passes. Helm, kubeconform
# and event schema checks join when charts/ and schema/ have content.
#
# Requires: tofu, uv (for uvx) and python3. Written for bash 3.2, the version
# macOS ships.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

step() { printf '\n== %s ==\n' "$1"; }

for tool in tofu uv uvx python3; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "$tool is required but not installed" >&2
    exit 1
  fi
done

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
  uvx --quiet check-jsonschema==0.33.0 --schemafile schema/topic.schema.json topics/*.yaml
else
  echo "no topic schema or specs yet"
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
scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT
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
import pathlib, re, subprocess, sys
files = subprocess.run(["git", "ls-files", "*.md"], capture_output=True, text=True, check=True).stdout.split()
link = re.compile(r"\]\(([^)\s]+)\)")
broken = []
for f in files:
    base = pathlib.Path(f).parent
    text = re.sub(r"```.*?```", "", pathlib.Path(f).read_text(encoding="utf-8"), flags=re.S)
    for target in link.findall(text):
        if re.match(r"[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
            continue
        path = target.split("#", 1)[0]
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
