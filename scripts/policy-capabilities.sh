#!/usr/bin/env bash
#
# policy-capabilities.sh: write or check policy/capabilities.json.
#
# Decisions must be repeatable (ADR 0026). Policy may not read the clock, the
# network or a random source, and may not print a plan into a log. The OPA
# server cannot switch built-in functions off, so the control is at build
# time: opa check, opa test and opa build are given a capabilities file that
# lists only the built-ins named in policy/capabilities.allow. A rule that
# calls anything else does not compile.
#
# The file is made from the capabilities of the pinned OPA release, which the
# binary carries, and not from "opa capabilities --current", whose output
# differs between builds of the same version.
#
# The script refuses an allowlist that names a built-in OPA marks as
# nondeterministic, or one on the forbidden list below, so adding the clock
# takes more than one line in one file.
#
# Usage:
#   scripts/policy-capabilities.sh --write   regenerate policy/capabilities.json
#   scripts/policy-capabilities.sh --check   fail if the committed file is stale
#
# Requires: python3, and the tools from scripts/get-policy-tools.sh.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

mode="${1:-}"
if [ "$mode" != "--write" ] && [ "$mode" != "--check" ]; then
  echo "usage: scripts/policy-capabilities.sh --write | --check" >&2
  exit 2
fi

scripts/get-policy-tools.sh
opa="$ROOT/.tools/bin/opa"
version="$(awk '$1 == "opa:" { print $2; exit }' platform/versions.yaml)"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

"$opa" capabilities --version "v$version" >"$work/full.json"

python3 - "$work/full.json" policy/capabilities.allow "$work/capabilities.json" <<'PY'
# Keep only the allowed built-ins, refuse the forbidden ones, and write the
# result in a stable order so the committed file changes only when the
# allowlist or the pinned release does.
import json
import sys

full_path, allow_path, out_path = sys.argv[1:4]

# Forbidden whatever OPA says about them. The first group reads the clock
# without being marked nondeterministic. The second can write a plan into a
# log (ADR 0039). The third has no use in a decision.
FORBIDDEN = {
    "crypto.x509.parse_and_verify_certificates",
    "crypto.x509.parse_and_verify_certificates_with_options",
    "print",
    "internal.print",
    "trace",
    "providers.aws.sign_req",
    "rego.parse_module",
}

with open(full_path, encoding="utf-8") as f:
    full = json.load(f)
known = {b["name"]: b for b in full["builtins"]}
nondeterministic = {name for name, b in known.items() if b.get("nondeterministic")}

allowed = []
with open(allow_path, encoding="utf-8") as f:
    for number, line in enumerate(f, 1):
        name = line.split("#", 1)[0].strip()
        if not name:
            continue
        if "#" not in line:
            sys.exit(f"{allow_path}:{number}: {name} has no reason after a #")
        allowed.append(name)

problems = []
for name in sorted(set(allowed)):
    if allowed.count(name) > 1:
        problems.append(f"{name}: listed more than once")
    if name not in known:
        problems.append(f"{name}: not a built-in of this OPA release")
    elif name in nondeterministic:
        problems.append(f"{name}: OPA marks it nondeterministic")
    if name in FORBIDDEN:
        problems.append(f"{name}: forbidden by scripts/policy-capabilities.sh")
if problems:
    sys.exit("policy/capabilities.allow:\n  " + "\n  ".join(problems))

out = dict(full)
out["builtins"] = [known[name] for name in sorted(allowed)]
out["allow_net"] = []
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(out, f, indent=2, sort_keys=True)
    f.write("\n")
PY

if [ "$mode" = "--write" ]; then
  cp "$work/capabilities.json" policy/capabilities.json
  echo "wrote policy/capabilities.json for OPA $version"
elif ! cmp -s "$work/capabilities.json" policy/capabilities.json; then
  echo "policy/capabilities.json is out of date; run scripts/policy-capabilities.sh --write" >&2
  exit 1
else
  echo "capabilities ok"
fi
