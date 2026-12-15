"""build.py: one download pack, as one zip (ADR 0037).

    READ-ME.txt      what the pack holds, when it stops being reliable, the
                     credits, and what was left out. First in the zip
    briefing.pdf     the briefing, tagged for screen readers (PDF/UA-1)
    briefing.json    the pack's copy of the briefing document
    routes.gpx       the routes and points, for outdoor devices
    routes.geojson   the same and the areas, for mapping software
    map.pmtiles      the basemap over the area assessed, when there is one

Everything comes from the briefing; nothing in the pack needs the service.
The files carry the briefing's time, so the same briefing packs the same.
"""

import datetime
import io
import json
import tempfile
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agents.pack.document import html, pdf
from agents.pack.drawing import positions, rings_of
from agents.pack.extract import Box, Cut, cut
from agents.pack.routes import geojson, gpx
from agents.pack.stamp import CHECK_AGAIN, OSM, OSM_LICENCE, Stamp, stamp
from agents.pack.withheld import Left, for_the_pack, may_pass_on
from agents.sources.registry import Registry

# The app's own words when neither the briefing nor the run gave numbers,
# as web/index.html says them.
FALLBACK_NUMBERS = (
    {"service": "Emergency services, from most mobile phones", "number": "112"},
    {"service": "Emergency services in North America", "number": "911"},
)


@dataclass(frozen=True, slots=True)
class Limits:
    """What admission's export stage gives (ADR 0034, 0037)."""

    max_zoom: int
    max_tiles: int


@dataclass(frozen=True, slots=True)
class Pack:
    name: str
    data: bytes
    left: tuple[Left, ...]
    map: Cut | None


def box(briefing: Mapping[str, Any]) -> Box | None:
    """The box around the envelope, or around the routes and places when
    there is no envelope."""
    points = [
        p for g in (briefing.get("envelope") or {}).values() if isinstance(g, Mapping) for r in rings_of(g) for p in r
    ]
    if not points:
        held = briefing.get("routes") or {}
        points = [
            p
            for leg in held.values()
            if isinstance(leg, list)
            for route in leg
            for p in positions(route["geometry"]["coordinates"])
        ]
        geometry = (briefing.get("place") or {}).get("geometry") or {}
        points += list(positions(geometry.get("coordinates", [])))
    if not points:
        return None
    return (min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points))


def attributions(briefing: Mapping[str, Any], registry: Registry) -> list[str]:
    """The credit each source in the pack asks for (ADR 0021)."""
    credited = []
    for line in briefing.get("sources", []):
        source = registry.get(line["id"])
        if source is None or not may_pass_on(line["id"], registry):
            continue
        reading = source.licence.reading if source.licence else None
        if reading is not None and reading.attribution:
            credited.append(f"{line['name']}: {reading.attribution}")
    return credited


def readme(
    s: Stamp,
    briefing: Mapping[str, Any],
    left: Sequence[Left],
    credited: Sequence[str],
    extract: Cut | None,
    expires: str,
) -> str:
    lines = [CHECK_AGAIN.upper(), "", *s.lines()[1:], "", "gonogo download pack", "====================", ""]
    lines += [
        "This pack holds one briefing: what official sources said about a plan when it was made.",
        "It is a planning aid. It does not predict what will happen, and an official order comes first.",
        "Nothing in it needs the service. The service deletes its own copy of the plan and the briefing,",
        f"and this pack, at {expires} (UTC). This copy is yours, and it holds your plan.",
        "",
        "Files",
        "-----",
        "READ-ME.txt      This file.",
        "briefing.pdf     The briefing. The emergency plan is on a page of its own, to print and carry.",
        f"briefing.json    The briefing document itself, schema {briefing.get('schema', 'briefing.v1')}.",
        "routes.gpx       The routes and points, for GPS devices.",
        "routes.geojson   The routes, points and areas, for mapping software.",
    ]
    if extract is not None:
        lines.append(
            f"map.pmtiles      The base map over the area assessed, to zoom level {extract.zoom}. "
            "Opens in the gonogo app."
        )
    else:
        lines.append(
            "                 No map extract: the service had no base map of this area when the pack was made."
        )
    if left:
        lines += [
            "",
            "Not in this pack",
            "----------------",
            "These sources do not allow their results to be passed on, so this pack leaves them out.",
            "The summary is left out with them. The verdict still counts them.",
            "Check each yourself before you go:",
        ]
        for each in left:
            counted = []
            if each.findings:
                counted.append(f"{each.findings} finding(s)")
            if each.facilities:
                counted.append(f"{each.facilities} emergency point(s)")
            if each.gaps:
                counted.append(f"{each.gaps} place(s) with no phone coverage")
            lines.append(f"- {each.name}: {', '.join(counted)}. {each.link}")
    lines += ["", "Credits", "-------", f"Base map, routes and places: {OSM}, {OSM_LICENCE}", *credited, ""]
    return "\n".join(lines)


def build(
    briefing: Mapping[str, Any],
    registry: Registry,
    limits: Limits,
    now: datetime.datetime,
    expires: datetime.datetime,
    basemap: Path | None = None,
    numbers: Sequence[Mapping[str, str]] | None = None,
) -> Pack:
    """The pack for a briefing, as the bytes of a zip."""
    kept, left = for_the_pack(briefing, registry)
    s = stamp(briefing, now)
    credited = attributions(kept, registry)
    extract: Cut | None = None
    map_bytes = b""
    area = box(kept)
    if basemap is not None and basemap.is_file() and area is not None:
        with tempfile.TemporaryDirectory() as scratch:
            into = Path(scratch) / "map.pmtiles"
            extract = cut(basemap, area, limits.max_zoom, limits.max_tiles, s, into)
            if extract is not None:
                map_bytes = into.read_bytes()
    document = html(kept, briefing, left, s, numbers or FALLBACK_NUMBERS, credited, extract is not None)
    when = datetime.datetime.fromisoformat(briefing["generated"].replace("Z", "+00:00"))
    stamped = (when.year, when.month, when.day, when.hour, when.minute, when.second)
    files: list[tuple[str, bytes]] = [
        (
            "READ-ME.txt",
            readme(s, kept, left, credited, extract, expires.strftime("%Y-%m-%dT%H:%M:%SZ")).encode("utf-8"),
        ),
        ("briefing.pdf", pdf(document)),
        ("briefing.json", (json.dumps(kept, ensure_ascii=False, indent=1) + "\n").encode("utf-8")),
        ("routes.gpx", gpx(kept, s).encode("utf-8")),
        ("routes.geojson", geojson(kept, s).encode("utf-8")),
    ]
    if extract is not None:
        files.append(("map.pmtiles", map_bytes))
    folder = f"gonogo-{when.strftime('%Y-%m-%d-%H%M')}"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files:
            info = zipfile.ZipInfo(f"{folder}/{name}", date_time=stamped)
            # PMTiles tiles are compressed already.
            info.compress_type = zipfile.ZIP_STORED if name.endswith(".pmtiles") else zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return Pack(name=folder, data=buffer.getvalue(), left=tuple(left), map=extract)
