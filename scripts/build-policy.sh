#!/usr/bin/env bash
#
# build-policy.sh: build the policy bundle and compute the policy digest.
#
# Every decision, briefing and run event names the policy that produced it
# (ADR 0027). That name is the policy digest: the SHA-256 of the bundle's
# source files, tests left out. This script is the one place it is computed,
# so check.sh, CI and the image build (a later phase) agree on it.
#
# Steps:
#   1. Copy policy/bundle to a staging directory, without *_test.rego.
#   2. Hash it: one line per file, "<sha256 of the bytes>  <path>", paths in
#      byte order; the digest is the SHA-256 of those lines.
#   3. Write the digest into the staged data, at data.langchain_cloud.build.
#   4. opa build, with the allowed built-ins only and the digest as the
#      bundle's revision.
#   5. Read the bundle back: no test file inside, and the revision and the
#      data agree with the digest. A second staging must give the same digest.
#
# Usage:
#   scripts/build-policy.sh <out-dir>
#
# Writes <out-dir>/bundle.tar.gz, <out-dir>/data.json (the data as OPA built
# it, for the schema checks) and <out-dir>/digest. Prints the digest.
#
# Requires: python3, and the tools from scripts/get-policy-tools.sh.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

out="${1:-}"
if [ -z "$out" ]; then
  echo "usage: scripts/build-policy.sh <out-dir>" >&2
  exit 2
fi
mkdir -p "$out"
out="$(cd "$out" && pwd)"

scripts/get-policy-tools.sh
opa="$ROOT/.tools/bin/opa"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# sha256 <file>, or with no argument the SHA-256 of standard input.
sha256() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$@" | awk '{ print $1 }'
  else
    shasum -a 256 "$@" | awk '{ print $1 }'
  fi
}

# stage <dir>: copy the bundle sources without tests, and print their digest.
stage() {
  local dir="$1" file
  mkdir -p "$dir"
  cp -R policy/bundle/. "$dir/"
  find "$dir" -name '*_test.rego' -type f -exec rm -f {} +
  find "$dir" -depth -type d -empty -exec rmdir {} +
  (
    cd "$dir"
    find . -type f | LC_ALL=C sort | while IFS= read -r file; do
      printf '%s  %s\n' "$(sha256 "$file")" "${file#./}"
    done
  ) | sha256
}

digest="$(stage "$work/stage")"
again="$(stage "$work/again")"
if [ "$digest" != "$again" ]; then
  echo "two stagings of the same sources gave different digests" >&2
  exit 1
fi

mkdir -p "$work/stage/langchain_cloud/build"
printf '{"digest": "sha256:%s"}\n' "$digest" >"$work/stage/langchain_cloud/build/data.json"

"$opa" build --bundle "$work/stage" \
  --capabilities policy/capabilities.json \
  --revision "sha256:$digest" \
  --output "$out/bundle.tar.gz"

python3 - "$out/bundle.tar.gz" "$out/data.json" "sha256:$digest" <<'PY'
# Read the built bundle back and check it. The digest must be in two places
# and the same in both: the manifest's revision, which OPA reports with each
# decision, and the data document the app reads at start (ADR 0027).
import json
import sys
import tarfile

bundle_path, data_path, want = sys.argv[1:4]
with tarfile.open(bundle_path) as bundle:
    members = {m.name.lstrip("/"): m for m in bundle.getmembers() if m.isfile()}
    tests = sorted(name for name in members if name.endswith("_test.rego"))
    if tests:
        sys.exit("built bundle contains test files: " + ", ".join(tests))
    for needed in (".manifest", "data.json"):
        if needed not in members:
            sys.exit(f"built bundle has no {needed}")
    manifest = json.load(bundle.extractfile(members[".manifest"]))
    data_bytes = bundle.extractfile(members["data.json"]).read()

data = json.loads(data_bytes)
problems = []
if manifest.get("revision") != want:
    problems.append(f"manifest revision is {manifest.get('revision')}, not {want}")
if manifest.get("roots") != ["langchain_cloud"]:
    problems.append(f"manifest roots are {manifest.get('roots')}")
if manifest.get("rego_version") != 1:
    problems.append(f"manifest rego_version is {manifest.get('rego_version')}")
if data.get("langchain_cloud", {}).get("build", {}).get("digest") != want:
    problems.append("data.langchain_cloud.build.digest does not match")
if problems:
    sys.exit("built bundle: " + "; ".join(problems))

with open(data_path, "wb") as f:
    f.write(data_bytes)
PY

printf 'sha256:%s\n' "$digest" >"$out/digest"
echo "sha256:$digest"
