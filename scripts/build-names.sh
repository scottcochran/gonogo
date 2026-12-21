#!/usr/bin/env bash
#
# build-names.sh: build the list of place names for one state, for the app on
# this machine (ADR 0024, 0054).
#
# With it the Confirm screen can find a place by its name, and nobody outside
# this machine is told which. This fetches two open lists, GeoNames and the
# USGS's Domestic Names, and joins them into one SQLite file with
# app/src/agents/names/build.py.
#
# The file is written outside the repository. GeoNames is under CC BY 4.0 and
# is credited where its names are offered. The USGS's names are in the public
# domain. Neither publishes a checksum, so the lists are trusted as HTTPS
# gives them, and read as data only.
#
# The file is replaced only once the new one is whole.
#
# Usage:
#   scripts/build-names.sh [state] [file]
#
#   state    in small letters, such as minnesota or new-mexico; default
#            minnesota
#   file     default ~/.local/share/gonogo/names.sqlite. Refused inside the
#            repository
#
# Requires: uv, curl. Downloads about 75 MB. Run by hand: it needs the network.
# Written for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
USGS="https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames"
GEONAMES="https://download.geonames.org/export/dump"

case "${1:-}" in
  -h | --help)
    sed -n '/^# Usage:/,/^# Requires:/p' "$0" | sed '$d; s/^# \{0,1\}//' >&2
    exit 2
    ;;
esac
state="${1:-minnesota}"
file="${2:-$HOME/.local/share/gonogo/names.sqlite}"

parent="$(dirname "$file")"
mkdir -p "$parent"
parent="$(cd "$parent" && pwd -P)"
file="$parent/$(basename "$file")"
case "$file" in
  "$(cd "$ROOT" && pwd -P)"/*)
    echo "write the file outside the repository, such as ~/.local/share/gonogo/names.sqlite" >&2
    exit 2
    ;;
esac
if [ -d "$file" ]; then
  echo "$file is a folder" >&2
  exit 2
fi
if [ -s "$file" ] && [ "$(head -c 15 "$file")" != "SQLite format 3" ]; then
  echo "$file exists and is not a SQLite file, so it is not replaced" >&2
  exit 2
fi

build() {
  uv run --quiet --project "$ROOT/app" --locked python -m agents.names.build "$@"
}
code="$(build code "$state")"

scratch="$(mktemp -d "$parent/.names.XXXXXX")"
trap 'rm -rf "$scratch"' EXIT
fetch() {
  curl --fail --silent --show-error --location --output "$scratch/$1" "$2"
}
echo "fetching the names of $state"
fetch usgs.zip "$USGS/DomesticNames_${code}_Text.zip"
fetch geonames.zip "$GEONAMES/US.zip"
fetch counties.txt "$GEONAMES/admin2Codes.txt"

echo "joining the lists"
build make "$state" "$scratch/usgs.zip" "$scratch/geonames.zip" "$scratch/counties.txt" "$scratch/names.sqlite"
mv "$scratch/names.sqlite" "$file"
echo "wrote $file"
