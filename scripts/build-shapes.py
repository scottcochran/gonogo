# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""build-shapes.py: write the outlines of the countries, from Natural Earth.

Some sources name a country by a code and draw nothing (ADR 0021): a
government's travel advice is about Albania, not about a polygon. A finding
needs an area, so the outline of each country is kept in this repository, in
sources/shapes/countries.geojson, and the app looks a code up there.

The outlines come from Natural Earth, which is in the public domain. Two of
its files are read, both from release v5.1.2, each checked against the
SHA-256 written below before a byte of it is used:

  1:50m map units    every outline but one
  1:10m map units    Gibraltar, which the 1:50m file is too coarse to hold

Map units, and not countries, because a source's code list has French Guiana
and Réunion as places of their own, and Natural Earth's countries fold them
into France.

Usage:
  uv run --script scripts/build-shapes.py            download, check, write
  uv run --script scripts/build-shapes.py --from DIR read the two files from DIR

It is run by hand, when the release or a rule below changes. It needs the
network, so scripts/check.sh does not run it; the app's tests check the file
it wrote.

What this script decides, and sources/shapes/README.md repeats for a reader:

  - The code is ISO 3166-1 alpha-2. Units that share a code are one outline:
    England, Scotland, Wales and Northern Ireland are GB.
  - A place a source lists under a code of its own, and Natural Earth draws
    inside another, is written twice: once in its country, and once alone.
    The Azores are in PT and are PT-20. The Canary Islands are in ES and
    are IC.
  - Two units have no code. Somaliland is drawn in SO and Northern Cyprus in
    CY, because a government's advice for Somalia and for Cyprus is the
    advice that applies there. That says whose advice applies. It takes no
    view on a border. The Siachen Glacier is not drawn.
  - Positions are rounded to three decimal places, about a hundred metres.
    The outlines are for telling which country a plan is in, at the scale of
    a country.

The file is written by this script line by line, one country to a line in
the order of the codes, so that a change to it shows as the lines that
changed.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

RELEASE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson"
FILES = {
    "ne_50m_admin_0_map_units.geojson": "b8d421aca6e9e08e8cdf09cc26af111cc3e0deba4fe915611d58ade71e8a4db0",
    "ne_10m_admin_0_map_units.geojson": "57da82be755f4afccd8f3b14251bb2752f5df1395f47d2d86f817470c4a48862",
}
COARSE, FINE = FILES

# Units with no code of their own, by Natural Earth's name, and the code
# whose outline they join. None: not drawn.
NO_CODE = {"Somaliland": "SO", "N. Cyprus": "CY", "Siachen Glacier": None}
# Taken from the 1:10m file: the 1:50m file does not hold them.
FINE_ONLY = {"GI": "Gibraltar"}
# Units written a second time, alone, under the code a source uses for them.
ALSO_ALONE = {"Azores": ("PT-20", "Azores")}
# A place cut out of its country by a box: west, south, east, north.
CUT_OUT = {"IC": ("ES", "Canary Islands", (-18.5, 27.0, -13.0, 29.6))}

OUT = Path(__file__).resolve().parents[1] / "sources" / "shapes" / "countries.geojson"


def fail(message: str) -> None:
    sys.exit(f"build-shapes: {message}")


def read(name: str, directory: Path | None) -> list[dict]:
    """One Natural Earth file's features, after its hash is checked."""
    if directory is not None:
        body = (directory / name).read_bytes()
    else:
        request = urllib.request.Request(f"{RELEASE}/{name}", headers={"User-Agent": "gonogo-build-shapes/0.1"})
        with urllib.request.urlopen(request, timeout=300) as response:  # noqa: S310 - a fixed https address
            body = response.read()
    digest = hashlib.sha256(body).hexdigest()
    if digest != FILES[name]:
        fail(f"{name} has SHA-256 {digest}, and {FILES[name]} is expected")
    return json.loads(body)["features"]


def code_of(properties: dict) -> str | None:
    for key in ("ISO_A2_EH", "ISO_A2"):
        code = properties.get(key)
        if isinstance(code, str) and code != "-99":
            return code
    return None


def polygons(geometry: dict) -> list[list[list[list[float]]]]:
    """A geometry as a list of polygons, each ring rounded and cleaned."""
    if geometry["type"] == "Polygon":
        parts = [geometry["coordinates"]]
    elif geometry["type"] == "MultiPolygon":
        parts = geometry["coordinates"]
    else:
        fail(f"a {geometry['type']} is not an outline")
    kept = []
    for part in parts:
        rings = []
        for ring in part:
            rounded: list[list[float]] = []
            for position in ring:
                point = [round(position[0], 3), round(position[1], 3)]
                if not rounded or rounded[-1] != point:
                    rounded.append(point)
            # A ring is closed and has an area: four positions at least.
            if len(rounded) >= 4 and rounded[0] == rounded[-1]:
                rings.append(rounded)
            elif not rings:
                break  # the outer ring rounded away: the island is too small to keep
        if rings:
            kept.append(rings)
    return kept


def inside(polygon: list[list[list[float]]], box: tuple[float, float, float, float]) -> bool:
    west, south, east, north = box
    return all(west <= x <= east and south <= y <= north for x, y in polygon[0])


def build(directory: Path | None) -> str:
    outlines: dict[str, list] = {}
    units: dict[str, list[tuple[str, str]]] = {}
    names: dict[str, str] = {}
    for feature in read(COARSE, directory):
        properties = feature["properties"]
        name = properties["NAME"]
        code = code_of(properties)
        if code is None:
            if name not in NO_CODE:
                fail(f"{name} has no code, and no rule here says where it is drawn")
            code = NO_CODE[name]
            if code is None:
                continue
        else:
            units.setdefault(code, []).append((properties["NAME_LONG"], properties["ADMIN"]))
        parts = polygons(feature["geometry"])
        outlines.setdefault(code, []).extend(parts)
        if name in ALSO_ALONE:
            alone, title = ALSO_ALONE[name]
            outlines[alone] = list(parts)
            names[alone] = title
    # A code with one unit has that unit's name. A code with several has the
    # name of the country they make up.
    for code, held in units.items():
        names[code] = held[0][0] if len(held) == 1 else held[0][1]
    for feature in read(FINE, directory):
        code = code_of(feature["properties"])
        if code in FINE_ONLY:
            if code in outlines:
                fail(f"{code} is in the 1:50m file after all; take it from there")
            outlines[code] = polygons(feature["geometry"])
            names[code] = FINE_ONLY[code]
    for code, (country, title, box) in CUT_OUT.items():
        outlines[code] = [polygon for polygon in outlines[country] if inside(polygon, box)]
        names[code] = title
    for code in (*FINE_ONLY, *(alone for alone, _ in ALSO_ALONE.values()), *CUT_OUT):
        if not outlines.get(code):
            fail(f"{code} has no outline")

    lines = []
    for code in sorted(outlines):
        if not outlines[code]:
            fail(f"{code} has no outline left after rounding")
        feature = {
            "type": "Feature",
            "properties": {"code": code, "name": names[code]},
            "geometry": {"type": "MultiPolygon", "coordinates": outlines[code]},
        }
        lines.append(json.dumps(feature, ensure_ascii=False, separators=(",", ":")))
    return '{"type":"FeatureCollection","features":[\n' + ",\n".join(lines) + "\n]}\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Write sources/shapes/countries.geojson from Natural Earth.")
    parser.add_argument("--from", dest="directory", type=Path, help="a directory that holds the two files")
    arguments = parser.parse_args()
    text = build(arguments.directory)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    count = text.count('"type":"Feature"')
    sys.stdout.write(f"{count} outlines, {len(text.encode()):,} bytes: {OUT}\n")


if __name__ == "__main__":
    main()
