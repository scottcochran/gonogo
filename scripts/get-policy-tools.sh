#!/usr/bin/env bash
#
# get-policy-tools.sh: put the pinned OPA and Regal binaries in .tools/bin.
#
# Policy decides the verdict (ADR 0030), so it is tested on the same OPA
# version that serves it (ADR 0026). Homebrew and apt cannot pin a version.
# This script downloads the release files named in platform/versions.yaml and
# refuses any whose SHA-256 differs from the one recorded there. check.sh
# calls it, and CI runs check.sh, so local and CI runs use the same binaries.
#
# A binary already in .tools/bin is kept only if its SHA-256 still matches the
# pin, so moving a pin replaces it on the next run.
#
# Usage:
#   scripts/get-policy-tools.sh
#
# Requires: curl, and sha256sum or shasum. Written for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSIONS="$ROOT/platform/versions.yaml"
BIN="$ROOT/.tools/bin"

# The value of one "key: value" line in versions.yaml.
pin() {
  awk -v key="$1:" '$1 == key { print $2; exit }' "$VERSIONS"
}

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{ print $1 }'
  else
    shasum -a 256 "$1" | awk '{ print $1 }'
  fi
}

case "$(uname -s)/$(uname -m)" in
  Darwin/arm64)
    opa_file=opa_darwin_arm64_static
    regal_file=regal_Darwin_arm64
    ;;
  Darwin/x86_64)
    opa_file=opa_darwin_amd64
    regal_file=regal_Darwin_x86_64
    ;;
  Linux/x86_64)
    opa_file=opa_linux_amd64_static
    regal_file=regal_Linux_x86_64
    ;;
  Linux/aarch64 | Linux/arm64)
    opa_file=opa_linux_arm64_static
    regal_file=regal_Linux_arm64
    ;;
  *)
    echo "no pinned OPA and Regal build for $(uname -s)/$(uname -m)" >&2
    exit 1
    ;;
esac

tmp=""
cleanup() {
  if [ -n "$tmp" ]; then
    rm -f "$tmp"
  fi
}
trap cleanup EXIT

# install <name> <release file> <url>
install() {
  local name="$1" file="$2" url="$3" want got
  want="$(pin "$file")"
  if [ -z "$want" ]; then
    echo "platform/versions.yaml has no checksum for $file" >&2
    exit 1
  fi
  if [ -x "$BIN/$name" ] && [ "$(sha256 "$BIN/$name")" = "$want" ]; then
    return 0
  fi
  mkdir -p "$BIN"
  tmp="$(mktemp "$BIN/.$name.XXXXXX")"
  curl -fsSL --retry 3 -o "$tmp" "$url"
  got="$(sha256 "$tmp")"
  if [ "$got" != "$want" ]; then
    echo "$file: SHA-256 is $got, platform/versions.yaml says $want" >&2
    exit 1
  fi
  chmod +x "$tmp"
  mv "$tmp" "$BIN/$name"
  tmp=""
  echo "installed $name from $file"
}

opa_version="$(pin opa)"
regal_version="$(pin regal)"
if [ -z "$opa_version" ] || [ -z "$regal_version" ]; then
  echo "platform/versions.yaml must pin opa and regal under tools" >&2
  exit 1
fi

install opa "$opa_file" \
  "https://github.com/open-policy-agent/opa/releases/download/v$opa_version/$opa_file"
install regal "$regal_file" \
  "https://github.com/open-policy-agent/regal/releases/download/v$regal_version/$regal_file"
