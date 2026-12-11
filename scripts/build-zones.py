# /// script
# requires-python = ">=3.11"
# dependencies = ["shapely==2.2.0"]
# ///
"""build-zones.py: write the outlines of the Weather Service's zones.

Most of the Weather Service's alerts name zones and draw nothing (ADR 0043).
A finding needs an area, and fetching each zone's outline does not fit an
answer's time, so the outlines are kept in this repository, in
sources/shapes/, and the app looks a zone up there.

The outlines come from the Weather Service's own files, which are in the
public domain. Five are read, each checked against the SHA-256 written below
before a byte of it is used:

  z_16ap26     public forecast zones           forecast/MNZ060
  mz16ap26     coastal marine zones            forecast/ANZ535
  oz16ap26     offshore marine zones           forecast/PZZ900
  fz16ap26     fire weather zones              fire/WAZ658
  c_16ap26     counties                        county/MEC029

Each zone is keyed as the alerts name it: its kind, then its code. A county
is named by its state, the letter C and the last three digits of its FIPS
code. The high seas file has no codes, so it is not read: an alert that
names a high seas area has it fetched like any zone that is not kept.

Usage:
  uv run --script scripts/build-zones.py            download, check, write
  uv run --script scripts/build-zones.py --from DIR read the five zip files from DIR

It is run by hand, when the Weather Service publishes a new set of zones:
the file names below change with it. It needs the network, so
scripts/check.sh does not run it; the app's tests check the files it wrote.

What this script decides, and sources/shapes/README.md repeats for a reader:

  - A zone drawn in several records, as some counties are, is one outline.
  - Each outline is simplified to within 0.01 degrees, about a kilometre,
    keeping its shape whole, and its positions are rounded to three decimal
    places. A zone too small to survive that is kept at 0.001 degrees.
  - Neighbouring zones are simplified apart, so their borders may part or
    overlap by up to about a kilometre. A plan there may be given both
    zones' alerts.

Each file is written line by line, one zone to a line in the order of the
codes, so that a change to it shows as the lines that changed.
"""

import argparse
import hashlib
import io
import json
import struct
import sys
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path

import shapely
from shapely.geometry import MultiPolygon, Polygon, mapping

SITE = "https://www.weather.gov/source/gis/Shapefiles"
# Each file: where it is, its SHA-256, the kind of zone, and how a record
# gives its code and its name.
FILES: dict[str, tuple[str, str, str, Callable[[dict[str, str]], str], str]] = {
    "z_16ap26": (
        "WSOM",
        "010dc5eab64b6e326c969e252bd016f56a037b0444df8303658707bca4cc7fd8",
        "forecast",
        lambda record: record["STATE"] + "Z" + record["ZONE"],
        "NAME",
    ),
    "mz16ap26": (
        "WSOM",
        "97f6317f4ebef4994940b3851e9f889a71b06914eb41d77dd6edbebd46b5184d",
        "forecast",
        lambda record: record["ID"],
        "NAME",
    ),
    "oz16ap26": (
        "WSOM",
        "07d1514e9bf4b434b2d1f14f803751cd2a3a1dc8119507ec88edcb5c99b4932f",
        "forecast",
        lambda record: record["ID"],
        "NAME",
    ),
    "fz16ap26": (
        "WSOM",
        "daeb5cf94f8cd9ee850d6d142f1d98c77e6a7234f021a6b4c7aeba5763fd7486",
        "fire",
        lambda record: record["STATE"] + "Z" + record["ZONE"],
        "NAME",
    ),
    "c_16ap26": (
        "County",
        "503f9d697a97bdbfd8a7cfe6b3b666801f43392fa220294987a68cac0bd3f03b",
        "county",
        lambda record: record["STATE"] + "C" + record["FIPS"][2:],
        "COUNTYNAME",
    ),
}
# One file for each kind of zone.
OUT = {
    "forecast": "nws-forecast-zones.geojson",
    "fire": "nws-fire-zones.geojson",
    "county": "nws-counties.geojson",
}
SHAPES = Path(__file__).resolve().parents[1] / "sources" / "shapes"
TOLERANCE = 0.01
SMALL = 0.001
CODE = 6  # two letters, a letter, three digits


def fail(message: str) -> None:
    sys.exit(f"build-zones: {message}")


def fetch(name: str, folder: str, directory: Path | None) -> zipfile.ZipFile:
    """One zip file, after its hash is checked."""
    if directory is not None:
        body = (directory / f"{name}.zip").read_bytes()
    else:
        request = urllib.request.Request(f"{SITE}/{folder}/{name}.zip", headers={"User-Agent": "gonogo-build-zones/0.1"})
        with urllib.request.urlopen(request, timeout=300) as response:  # noqa: S310 - a fixed https address
            body = response.read()
    digest = hashlib.sha256(body).hexdigest()
    if digest != FILES[name][1]:
        fail(f"{name}.zip has SHA-256 {digest}, and {FILES[name][1]} is expected")
    return zipfile.ZipFile(io.BytesIO(body))


def member(archive: zipfile.ZipFile, name: str, ending: str) -> bytes:
    found = [one for one in archive.namelist() if one.lower() == f"{name}{ending}"]
    if len(found) != 1:
        fail(f"{name}.zip holds no single {name}{ending}")
    return archive.read(found[0])


def records(table: bytes) -> list[dict[str, str] | None]:
    """The rows of a dBASE table. A row marked deleted is None."""
    count, header, width = struct.unpack("<IHH", table[4:12])
    fields = []
    at = 32
    while table[at] != 0x0D:
        fields.append((table[at : at + 11].split(b"\0")[0].decode("ascii"), table[at + 16]))
        at += 32
    rows: list[dict[str, str] | None] = []
    for number in range(count):
        start = header + number * width
        if table[start] == 0x2A:
            rows.append(None)
            continue
        row, at = {}, start + 1
        for field, size in fields:
            row[field] = table[at : at + size].decode("latin-1").strip()
            at += size
        rows.append(row)
    return rows


def shapes(body: bytes) -> list[list[list[tuple[float, float]]] | None]:
    """The rings of each record of a polygon shapefile. A null shape is None."""
    out: list[list[list[tuple[float, float]]] | None] = []
    at = 100
    while at < len(body):
        _, length = struct.unpack(">II", body[at : at + 8])
        content = body[at + 8 : at + 8 + length * 2]
        at += 8 + length * 2
        kind = struct.unpack("<i", content[:4])[0]
        if kind == 0:
            out.append(None)
            continue
        if kind not in (5, 15, 25):
            fail(f"a shape of type {kind} is not a polygon")
        parts, points = struct.unpack("<ii", content[36:44])
        starts = [*struct.unpack(f"<{parts}i", content[44 : 44 + 4 * parts]), points]
        flat = struct.unpack(f"<{2 * points}d", content[44 + 4 * parts : 44 + 4 * parts + 16 * points])
        out.append(
            [[(flat[2 * k], flat[2 * k + 1]) for k in range(starts[j], starts[j + 1])] for j in range(parts)]
        )
    return out


def outline(rings: list[list[tuple[float, float]]]) -> shapely.Geometry:
    """A shapefile's rings as one area. An outer ring runs clockwise and a
    hole the other way; a hole belongs to the outer ring that holds it."""
    outers: list[list[tuple[float, float]]] = []
    holes: list[list[tuple[float, float]]] = []
    for ring in rings:
        if len(ring) < 4:
            continue
        area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False))
        (outers if area < 0 else holes).append(ring)
    held: list[list[list[tuple[float, float]]]] = [[] for _ in outers]
    shells = [Polygon(ring) for ring in outers]
    for hole in holes:
        point = Polygon(hole).representative_point()
        for number, shell in enumerate(shells):
            if shell.contains(point):
                held[number].append(hole)
                break
    parts = [shapely.make_valid(Polygon(ring, held[number])) for number, ring in enumerate(outers)]
    return shapely.union_all(parts)


def polygonal(geometry: shapely.Geometry) -> MultiPolygon:
    """Only the areas of a geometry: lines and points left by cleaning go."""
    if isinstance(geometry, Polygon):
        return MultiPolygon([geometry])
    if isinstance(geometry, MultiPolygon):
        return geometry
    parts = [part for part in getattr(geometry, "geoms", []) if isinstance(part, Polygon | MultiPolygon)]
    flat = [p for part in parts for p in (part.geoms if isinstance(part, MultiPolygon) else [part])]
    return MultiPolygon(flat)


def simplified(geometry: shapely.Geometry) -> MultiPolygon | None:
    for tolerance in (TOLERANCE, SMALL):
        made = shapely.set_precision(geometry.simplify(tolerance, preserve_topology=True), 0.001)
        made = polygonal(shapely.make_valid(made))
        if not made.is_empty:
            return shapely.orient_polygons(made)
    return None


def build(directory: Path | None) -> dict[str, str]:
    zones: dict[str, list[shapely.Geometry]] = {}
    names: dict[str, str] = {}
    for name, (folder, _, kind, code_of, name_field) in FILES.items():
        archive = fetch(name, folder, directory)
        if "GEOGCS" not in member(archive, name, ".prj").decode("latin-1"):
            fail(f"{name} is not in degrees of longitude and latitude")
        rows = records(member(archive, name, ".dbf"))
        drawn = shapes(member(archive, name, ".shp"))
        if len(rows) != len(drawn):
            fail(f"{name} has {len(rows)} records and {len(drawn)} shapes")
        for row, rings in zip(rows, drawn, strict=True):
            if row is None or rings is None:
                continue
            code = code_of(row)
            if len(code) != CODE or not code[:3].isalpha() or not code[3:].isdigit():
                fail(f"{name}: {code!r} is not a zone code")
            key = f"{kind}/{code}"
            zones.setdefault(key, []).append(outline(rings))
            names.setdefault(key, row[name_field])
    texts = {}
    for kind, file in OUT.items():
        lines = []
        for key in sorted(code for code in zones if code.startswith(f"{kind}/")):
            made = simplified(shapely.union_all(zones[key]))
            if made is None:
                fail(f"{key} has no outline left after simplifying")
            feature = {
                "type": "Feature",
                "properties": {"code": key, "name": names[key]},
                "geometry": {"type": "MultiPolygon", "coordinates": mapping(made)["coordinates"]},
            }
            lines.append(json.dumps(feature, ensure_ascii=False, separators=(",", ":")))
        if not lines:
            fail(f"no {kind} zone was read")
        texts[file] = '{"type":"FeatureCollection","features":[\n' + ",\n".join(lines) + "\n]}\n"
    return texts


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the Weather Service's zone outlines into sources/shapes.")
    parser.add_argument("--from", dest="directory", type=Path, help="a directory that holds the five zip files")
    arguments = parser.parse_args()
    for file, text in build(arguments.directory).items():
        path = SHAPES / file
        path.write_text(text, encoding="utf-8")
        count = text.count('"type":"Feature"')
        sys.stdout.write(f"{count} outlines, {len(text.encode()):,} bytes: {path}\n")


if __name__ == "__main__":
    main()
