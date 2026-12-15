#!/usr/bin/env bash
#
# get-basemap.sh: cut the map's basemap for one region from a Protomaps daily
# build of OpenStreetMap, for the app on this machine (ADR 0036, 0044).
#
# In the clouds the basemap is a PMTiles file in each cloud's tile bucket. On
# one machine it is a file outside the repository, named by GONOGO_BASEMAP,
# which the api serves in byte ranges. The whole planet is about 140 GB, so
# one region is cut from it. The cut reads only the parts it needs, over HTTP
# range requests; nothing near the whole build is downloaded.
#
# Run it with --dry-run first. That reads the build's directory and says how
# many tiles and bytes the region would take, and writes nothing.
#
# The pmtiles tool is pinned in platform/versions.yaml, with the SHA-256 of
# each release archive, and put in .tools/bin like OPA. A file the tool cuts
# keeps the build's attribution to OpenStreetMap (ODbL). Beside it a .json
# file records the build, the region and the zoom it was cut from.
#
# Usage:
#   scripts/get-basemap.sh [--dry-run] [--build YYYYMMDD] [--maxzoom N] \
#     <west,south,east,north> [output]
#   scripts/get-basemap.sh --test-fixture [--build YYYYMMDD]
#
#   output          default ~/.local/share/gonogo/basemap.pmtiles. Refused
#                   inside the repository
#   --build         a daily build; default the newest one listed
#   --maxzoom       the most detailed zoom; default 15, the build's own
#   --test-fixture  cuts the tiny extract the web app's tests use, a few
#                   kilometres around Leadville, Colorado, to zoom 12, into
#                   web/tests/fixtures/basemap.pmtiles. It is the one cut kept
#                   in the repository
#
# Requires: curl, python3, unzip or tar, and sha256sum or shasum. Written for
# bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSIONS="$ROOT/platform/versions.yaml"
BIN="$ROOT/.tools/bin"
BUILDS="https://build.protomaps.com"
LISTING="https://build-metadata.protomaps.dev/builds.json"
FIXTURE="$ROOT/web/tests/fixtures/basemap.pmtiles"
FIXTURE_BBOX="-106.36,39.21,-106.22,39.30"
FIXTURE_ZOOM=12

usage() {
  sed -n '/^# Usage:/,/^# Requires:/p' "$0" | sed '$d; s/^# \{0,1\}//' >&2
  exit 2
}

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

dry_run=false
fixture=false
build=""
maxzoom=15
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry_run=true ;;
    --test-fixture) fixture=true ;;
    --build)
      build="${2:-}"
      shift
      ;;
    --maxzoom)
      maxzoom="${2:-}"
      shift
      ;;
    -h | --help) usage ;;
    # A box in the western hemisphere starts with a minus sign.
    -[0-9]*) break ;;
    --)
      shift
      break
      ;;
    -*) usage ;;
    *) break ;;
  esac
  shift
done

if $fixture; then
  bbox="$FIXTURE_BBOX"
  maxzoom="$FIXTURE_ZOOM"
  output="$FIXTURE"
else
  bbox="${1:-}"
  output="${2:-$HOME/.local/share/gonogo/basemap.pmtiles}"
  [ -n "$bbox" ] || usage
fi

if ! printf '%s' "$bbox" | grep -Eq '^-?[0-9]+(\.[0-9]+)?(,-?[0-9]+(\.[0-9]+)?){3}$'; then
  echo "the region is west,south,east,north in degrees, such as $FIXTURE_BBOX" >&2
  exit 2
fi
if ! printf '%s' "$maxzoom" | grep -Eq '^([0-9]|1[0-5])$'; then
  echo "--maxzoom is a whole number from 0 to 15" >&2
  exit 2
fi
if [ -n "$build" ] && ! printf '%s' "$build" | grep -Eq '^[0-9]{8}$'; then
  echo "--build is a date written YYYYMMDD" >&2
  exit 2
fi

# The basemap is data for this machine, not source: only the test fixture may
# be written inside the repository.
folder="$(dirname "$output")"
if [ -d "$folder" ]; then
  folder="$(cd "$folder" && pwd)"
fi
case "$folder/" in
  "$ROOT"/*)
    if ! $fixture; then
      echo "write the basemap outside the repository, such as ~/.local/share/gonogo/basemap.pmtiles" >&2
      exit 2
    fi
    ;;
esac

# ---- The pinned pmtiles tool ----------------------------------------------------

version="$(pin pmtiles)"
case "$(uname -s)/$(uname -m)" in
  Darwin/arm64) archive="go-pmtiles-${version}_Darwin_arm64.zip" ;;
  Darwin/x86_64) archive="go-pmtiles-${version}_Darwin_x86_64.zip" ;;
  Linux/x86_64) archive="go-pmtiles_${version}_Linux_x86_64.tar.gz" ;;
  Linux/aarch64 | Linux/arm64) archive="go-pmtiles_${version}_Linux_arm64.tar.gz" ;;
  *)
    echo "no pinned pmtiles build for $(uname -s)/$(uname -m)" >&2
    exit 1
    ;;
esac
want="$(pin "$archive")"
if [ -z "$version" ] || [ -z "$want" ]; then
  echo "platform/versions.yaml must pin pmtiles and the checksum of $archive" >&2
  exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# The tool is kept beside a note of the archive it came from, so moving the
# pin replaces it.
if [ ! -x "$BIN/pmtiles" ] || [ "$(cat "$BIN/pmtiles.from" 2>/dev/null)" != "$want" ]; then
  curl -fsSL --retry 3 -o "$work/$archive" \
    "https://github.com/protomaps/go-pmtiles/releases/download/v$version/$archive"
  got="$(sha256 "$work/$archive")"
  if [ "$got" != "$want" ]; then
    echo "$archive: SHA-256 is $got, platform/versions.yaml says $want" >&2
    exit 1
  fi
  mkdir -p "$work/unpacked" "$BIN"
  case "$archive" in
    *.zip) unzip -q "$work/$archive" -d "$work/unpacked" ;;
    *) tar -xzf "$work/$archive" -C "$work/unpacked" ;;
  esac
  mv "$work/unpacked/pmtiles" "$BIN/pmtiles"
  chmod +x "$BIN/pmtiles"
  printf '%s\n' "$want" >"$BIN/pmtiles.from"
  echo "installed pmtiles $version from $archive"
fi

# ---- The build ------------------------------------------------------------------

if [ -z "$build" ]; then
  build="$(curl -fsSL --retry 3 "$LISTING" | python3 -I -c '
import json, sys
keys = sorted(entry["key"] for entry in json.load(sys.stdin) if entry["key"].endswith(".pmtiles"))
print(keys[-1].removesuffix(".pmtiles"))
')"
fi
source_url="$BUILDS/$build.pmtiles"
echo "build $build, region $bbox, to zoom $maxzoom"

if $dry_run; then
  "$BIN/pmtiles" extract "$source_url" "$work/dry.pmtiles" --bbox="$bbox" --maxzoom="$maxzoom" --dry-run
  exit 0
fi

mkdir -p "$(dirname "$output")"
"$BIN/pmtiles" extract "$source_url" "$output.partial" --bbox="$bbox" --maxzoom="$maxzoom"
mv "$output.partial" "$output"
cat >"$output.json" <<EOF
{
  "build": "$build",
  "source": "$source_url",
  "bbox": [$bbox],
  "maxzoom": $maxzoom,
  "attribution": "© OpenStreetMap contributors (ODbL), by Protomaps"
}
EOF
echo "wrote $output ($(wc -c <"$output" | tr -d ' ') bytes)"
if ! $fixture; then
  echo "serve it with: GONOGO_BASEMAP=$output"
fi
