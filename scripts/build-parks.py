# /// script
# requires-python = ">=3.11"
# dependencies = ["shapely==2.2.0"]
# ///
"""build-parks.py: write the outlines of the national parks.

A park alert names its park by a code and draws nothing (ADR 0049). The app
needs the parks' outlines before it asks, to know which of them a plan
touches, so they are kept in this repository, in sources/shapes/, as the
Weather Service's zones are.

The outlines come from the National Park Service's own boundary layer, of
its Land Resources Division, which needs no key. Each park is keyed as the
alerts name it, in lower case, after "park/": park/yell.

Usage:
  uv run --script scripts/build-parks.py              download and write
  uv run --script scripts/build-parks.py --from FILE  read a saved answer

It is run by hand, when the Park Service draws a park anew or adds one. It
needs the network, so scripts/check.sh does not run it; the app's tests check
the file it wrote. The layer is a live service and not a file with a name, so
there is no hash to check. The script refuses an answer that is cut off, or
has far fewer parks than it had when this was written. Read the diff.

What this script decides, and sources/shapes/README.md repeats for a reader:

  - The layer draws some parks under a code the alerts do not use, or in
    parts the alerts treat as one. DRAWN_AS says which. Codes the alerts
    never use are left out: NOT_ASKED.
  - Each outline is simplified to within 0.002 degrees, about 200 metres, and
    rounded to three decimal places. A park too small to survive that is
    drawn as a square of about 200 metres around a point inside it.
"""

import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import shapely
from shapely.geometry import MultiPolygon, Polygon, box, mapping, shape

LAYER = (
    "https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/"
    "NPS_Land_Resources_Division_Boundary_and_Tract_Data_Service/FeatureServer/2/query"
)
PARAMETERS = {
    "where": "1=1",
    "outFields": "UNIT_CODE,UNIT_NAME,UNIT_TYPE",
    "outSR": "4326",
    "maxAllowableOffset": "0.0005",
    "geometryPrecision": "5",
    "f": "geojson",
}
OUT = Path(__file__).resolve().parents[1] / "sources" / "shapes" / "nps-parks.geojson"
# How many records the layer had on 2026-12-17 was 437.
FEWEST = 420
TOLERANCE = 0.002
SMALL = 0.001

# A code the alerts use, the name to show, and the codes the layer draws it
# under. Compared on 2026-12-17 with the parks the alerts' own service lists.
DRAWN_AS = {
    "grte": ("Grand Teton National Park", ("GRTE", "JODR")),
    "nama": ("National Mall and Memorial Parks", ("MALL",)),
    "noca": ("North Cascades National Park", ("NOCA", "ROLA", "LACH")),
    "obed": ("Obed Wild and Scenic River", ("OBRI",)),
    "sacn": ("Saint Croix National Scenic Riverway", ("SACN", "LOSA")),
    "seki": ("Sequoia and Kings Canyon National Parks", ("SEQU", "KICA")),
    "thje": ("Thomas Jefferson Memorial", ("JEFM",)),
    "valr": ("Pearl Harbor National Memorial", ("PERL",)),
}
# Drawn in the layer, and no code of the alerts' service.
NOT_ASKED = frozenset({"CRMP", "DELA", "FOCA", "MABE", "NACA", "PIMA", "RRBH"})


def fail(message: str) -> None:
    sys.exit(f"build-parks: {message}")


def fetch(saved: Path | None) -> list[dict]:
    """The layer's records, each with its code and its outline."""
    if saved is not None:
        body = saved.read_bytes()
    else:
        address = f"{LAYER}?{urllib.parse.urlencode(PARAMETERS)}"
        request = urllib.request.Request(address, headers={"User-Agent": "source-adapter-build/0.1"})
        with urllib.request.urlopen(request, timeout=300) as response:  # noqa: S310 - a fixed https address
            body = response.read()
    answer = json.loads(body)
    features = answer.get("features")
    if not isinstance(features, list):
        fail("the answer is not a list of features")
    if answer.get("exceededTransferLimit") or (answer.get("properties") or {}).get("exceededTransferLimit"):
        fail("the answer was cut off")
    if len(features) < FEWEST:
        fail(f"the answer has {len(features)} records, and at least {FEWEST} are expected")
    return features


def polygonal(geometry: shapely.Geometry) -> MultiPolygon:
    """Only the areas of a geometry: lines and points left by cleaning go."""
    if isinstance(geometry, Polygon):
        return MultiPolygon([geometry]) if not geometry.is_empty else MultiPolygon()
    if isinstance(geometry, MultiPolygon):
        return geometry
    parts = [part for part in getattr(geometry, "geoms", []) if isinstance(part, Polygon | MultiPolygon)]
    return MultiPolygon([p for part in parts for p in (part.geoms if isinstance(part, MultiPolygon) else [part])])


def simplified(geometry: shapely.Geometry) -> MultiPolygon:
    made = shapely.set_precision(geometry.simplify(TOLERANCE, preserve_topology=True), 0.001)
    made = polygonal(shapely.make_valid(made))
    if made.is_empty:
        point = geometry.representative_point()
        x, y = round(point.x, 3), round(point.y, 3)
        made = MultiPolygon([box(x - SMALL, y - SMALL, x + SMALL, y + SMALL)])
        made = polygonal(shapely.set_precision(made, 0.001))
    return shapely.orient_polygons(made)


def build(saved: Path | None) -> str:
    drawn: dict[str, list[shapely.Geometry]] = {}
    names: dict[str, str] = {}
    for feature in fetch(saved):
        code, name = feature["properties"]["UNIT_CODE"], " ".join(feature["properties"]["UNIT_NAME"].split())
        if not code or len(code) != 4 or not code.isalnum() or not code.isupper() or feature["geometry"] is None:
            fail(f"{name}: {code!r} is not a park with a code and an outline")
        drawn.setdefault(code, []).append(shapely.make_valid(shape(feature["geometry"])))
        # A park and its preserve share a code. The park gives the name.
        if code not in names or feature["properties"]["UNIT_TYPE"] == "National Parks":
            names[code] = name
    for code in NOT_ASKED | {part for _, parts in DRAWN_AS.values() for part in parts}:
        if code not in drawn:
            fail(f"the layer no longer draws {code}: read DRAWN_AS and NOT_ASKED again")
    parks = dict(DRAWN_AS)
    used = NOT_ASKED | {part for _, parts in DRAWN_AS.values() for part in parts}
    for code in drawn.keys() - used:
        if code.lower() in parks:
            fail(f"the layer now draws {code} itself: take it out of DRAWN_AS")
        parks[code.lower()] = (names[code], (code,))
    lines = []
    for code in sorted(parks):
        name, parts = parks[code]
        made = simplified(shapely.union_all([one for part in parts for one in drawn[part]]))
        feature = {
            "type": "Feature",
            "properties": {"code": f"park/{code}", "name": name},
            "geometry": {"type": "MultiPolygon", "coordinates": mapping(made)["coordinates"]},
        }
        lines.append(json.dumps(feature, ensure_ascii=False, separators=(",", ":")))
    return '{"type":"FeatureCollection","features":[\n' + ",\n".join(lines) + "\n]}\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the national parks' outlines into sources/shapes.")
    parser.add_argument("--from", dest="saved", type=Path, help="a saved answer of the layer")
    text = build(parser.parse_args().saved)
    OUT.write_text(text, encoding="utf-8")
    sys.stdout.write(f"{text.count(chr(10)) - 2} outlines, {len(text.encode()):,} bytes: {OUT}\n")


if __name__ == "__main__":
    main()
