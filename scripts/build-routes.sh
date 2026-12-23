#!/usr/bin/env bash
#
# build-routes.sh: build the router's data for one state, for the app on this
# machine (ADR 0024, 0044).
#
# In the clouds each router loads one file built from the whole country. On
# one machine one state is enough, and builds in under a minute. This fetches
# the state's OpenStreetMap extract from Geofabrik, checks it against the MD5
# Geofabrik publishes beside it, and turns it into routing data with the tools
# of the pyvalhalla package, at the version in app/uv.lock.
#
# The data is written outside the repository. It is OpenStreetMap's, under the
# ODbL: a map or a file that shows a route credits its contributors. A state's
# roads end at its border, so a way that leaves the state is not found.
#
# The folder is replaced only once the new data is whole.
#
# Usage:
#   scripts/build-routes.sh [state] [folder]
#
#   state    as Geofabrik writes it, such as minnesota or new-mexico; default
#            minnesota
#   folder   default ~/.local/share/gonogo/routes. Refused inside the
#            repository
#
# Requires: uv, curl, python3, and md5sum or md5. Needs about 4 GB of memory
# and 1 GB of disk for Minnesota. Run by hand: it needs the network. Written
# for bash 3.2.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXTRACTS="https://download.geofabrik.de/north-america/us"

case "${1:-}" in
  -h | --help)
    sed -n '/^# Usage:/,/^# Requires:/p' "$0" | sed '$d; s/^# \{0,1\}//' >&2
    exit 2
    ;;
esac
state="${1:-minnesota}"
folder="${2:-$HOME/.local/share/gonogo/routes}"

if ! printf '%s' "$state" | grep -Eq '^[a-z]+(-[a-z]+)*$'; then
  echo "a state is written in small letters, such as minnesota or new-mexico" >&2
  exit 2
fi
parent="$(dirname "$folder")"
mkdir -p "$parent"
parent="$(cd "$parent" && pwd -P)"
folder="$parent/$(basename "$folder")"
case "$folder/" in
  "$(cd "$ROOT" && pwd -P)"/*)
    echo "write the data outside the repository, such as ~/.local/share/gonogo/routes" >&2
    exit 2
    ;;
esac
# Only a folder this script wrote is ever replaced.
if [ -e "$folder" ] && [ ! -f "$folder/routes.json" ]; then
  echo "$folder exists and holds no routes.json, so it is not replaced" >&2
  exit 2
fi

scratch="$(mktemp -d "$parent/.routes.XXXXXX")"
trap 'rm -rf "$scratch"' EXIT
extract="$scratch/extract.osm.pbf"
new="$scratch/new"
mkdir "$new"

router() {
  uv run --quiet --project "$ROOT/app" --locked --group router "$@"
}
tools="$(router python -c 'import importlib.util as u; print(list(u.find_spec("valhalla").submodule_search_locations)[0])')/bin"
version="$(router python -c 'import importlib.metadata as m; print(m.version("pyvalhalla"))')"

echo "fetching the $state extract"
curl --fail --silent --show-error --location --output "$extract" "$EXTRACTS/$state-latest.osm.pbf"
published="$(curl --fail --silent --show-error --location "$EXTRACTS/$state-latest.osm.pbf.md5" | awk '{ print $1 }')"
if command -v md5sum >/dev/null 2>&1; then
  found="$(md5sum "$extract" | awk '{ print $1 }')"
else
  found="$(md5 -q "$extract")"
fi
if [ "$found" != "$published" ]; then
  echo "the extract is not the one Geofabrik publishes: MD5 $found, not $published" >&2
  exit 1
fi

echo "building the roads"
settings="$scratch/build.json"
router valhalla_build_config \
  --mjolnir-tile-dir "$scratch/tiles" \
  --mjolnir-tile-extract "$new/tiles.tar" \
  --mjolnir-admin "$scratch/admins.sqlite" \
  --mjolnir-timezone "" >"$settings" 2>"$scratch/log"
run() {
  if ! "$@" >>"$scratch/log" 2>&1; then
    tail -20 "$scratch/log" >&2
    echo "$1 failed" >&2
    exit 1
  fi
}
run "$tools/valhalla_build_admins" -c "$settings" "$extract"
run "$tools/valhalla_build_tiles" -c "$settings" "$extract"
run router valhalla_build_extract -c "$settings" -O
[ -s "$new/tiles.tar" ] || {
  echo "no roads were built" >&2
  exit 1
}

cp "$settings" "$new/valhalla.json"
# The day of the data is the one the extract gives in its own first block, as
# the time of the last change to OpenStreetMap it holds. The server's date for
# the file is no guide: each mirror gives its own.
python3 -I - "$state" "$EXTRACTS/$state-latest.osm.pbf" "$version" "$found" "$extract" >"$new/routes.json" <<'PY'
import datetime
import json
import struct
import sys
import zlib


def fields(data):
    """The numbers and byte strings of one protocol buffer message."""
    at = 0

    def number():
        nonlocal at
        value = shift = 0
        while True:
            byte = data[at]
            at += 1
            value |= (byte & 0x7F) << shift
            shift += 7
            if byte < 0x80:
                return value

    while at < len(data):
        tag = number()
        if tag & 7 == 0:
            yield tag >> 3, number()
        elif tag & 7 == 2:
            size = number()
            yield tag >> 3, data[at : at + size]
            at += size
        else:
            raise SystemExit("the extract's first block is not understood")


state, source, version, md5, extract = sys.argv[1:]
with open(extract, "rb") as file:
    header = dict(fields(file.read(struct.unpack(">I", file.read(4))[0])))
    blob = dict(fields(file.read(header[3])))
if header[1] != b"OSMHeader" or 3 not in blob:
    raise SystemExit("the extract does not start with a header")
changed = dict(fields(zlib.decompress(blob[3]))).get(32)
if not changed:
    raise SystemExit("the extract does not say how new it is")
print(
    json.dumps(
        {
            "state": state,
            "source": source,
            "md5": md5,
            "data_date": datetime.datetime.fromtimestamp(changed, datetime.timezone.utc).date().isoformat(),
            "router": f"valhalla {version}",
            "attribution": "© OpenStreetMap contributors (ODbL), by Geofabrik",
        },
        indent=2,
        ensure_ascii=False,
    )
)
PY

rm -rf "$folder"
mv "$new" "$folder"
echo "wrote $folder"
cat "$folder/routes.json"
