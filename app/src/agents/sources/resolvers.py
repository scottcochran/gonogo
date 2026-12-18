"""resolvers.py: give a record its area (ADR 0021).

Every record gets an area before it is a finding. A statement that cannot be
placed cannot be said to concern a plan, or not to. The entry names the way.
The ways so far:

  geometry   the record's own geometry: the source draws the area
  country    the outline kept in this repository for the country the
             record names, by a code or by the source's own name for it
  coverage   the whole of the source's coverage: every outline it lists
  zones      the record's own geometry if it draws one, and otherwise every
             Weather Service zone it names, as one area (ADR 0043)
  outlines   the area the source draws for the record in an answer of its
             own, which the adapter fetches first
  tile       the square of the grid that the point asked about stands for,
             which the adapter gives (ADR 0047)
  site       the whole of the site the record is about, such as a park,
             from its outline, which the adapter gives (ADR 0049)

A zone is looked up in the outlines kept in this repository. One that is not
kept is fetched by the adapter before the records are placed, and added to
the outlines for that answer: the fetch is the source's own geometry
service, and resolving here stays the same for both.

A record whose area cannot be resolved is not dropped. The answer would look
whole, and the record dropped might be the warning. Unresolved is raised, and
the adapter reports the source as not reached (ADR 0022).

A finding's geometry is a point, a line, a polygon or several polygons, and
each position is longitude then latitude with no altitude (the common
schema). A source may give more: an earthquake has a depth as its third
number. Anything after the first two is left off here. A shape of any other
type is not resolved: turning it into one of the four would be a guess about
what the source meant.
"""

import math
from collections.abc import Mapping
from typing import Any

from agents.sources.outlines import ISO, Outlines
from agents.sources.reached import Unresolved
from agents.sources.registry import Coverage, FieldMap

# How deep the lists of each type nest before a position is reached.
_DEPTH = {"Point": 0, "LineString": 1, "Polygon": 2, "MultiPolygon": 3}


def resolve(way: str, feature: Mapping[str, Any]) -> dict[str, Any]:
    """The area of one GeoJSON feature, resolved the way the entry names."""
    if way == "geometry":
        return _own(feature.get("geometry"))
    raise ValueError(f"no resolver is named {way}")


def place(
    mapping: FieldMap,
    fields: Mapping[str, Any],
    geometry: Any,
    outlines: Outlines | None,
    coverage: Coverage | None = None,
) -> Mapping[str, Any]:
    """The area of one record, the way its entry names: its own geometry,
    the outline kept for the country its code names, or the whole of the
    source's coverage.

    Raises Unresolved if the record cannot be placed. Raises ValueError if
    the entry asks for outlines and the caller gave none, or for a coverage
    that cannot be drawn: a fault in the caller or the registry, not in the
    source.
    """
    if mapping.area == "coverage":
        return _whole(coverage, outlines)
    if mapping.area == "zones":
        return _zones(mapping, fields, geometry, outlines)
    if mapping.area in ("outlines", "tile", "site"):
        return resolve("geometry", {"geometry": geometry})
    if mapping.area != "country":
        return resolve(mapping.area, {"geometry": geometry})
    if mapping.code is None:
        raise ValueError("a record placed by a country needs the field that holds its code")
    if outlines is None:
        raise ValueError("a record placed by a country needs the outlines, and none were given")
    code = fields.get(mapping.code)
    if not isinstance(code, str) or not code:
        raise Unresolved("the record names no country")
    outline = outlines.named(mapping.code_list or ISO, code)
    if outline is None:
        raise Unresolved(f"no outline is kept for {code}")
    return outline


def _whole(coverage: Coverage | None, outlines: Outlines | None) -> Mapping[str, Any]:
    """Every country a source covers, as one area. So far for a coverage
    that lists its countries: the rest of the world, or a list of states,
    is drawn when a source first needs it."""
    if outlines is None:
        raise ValueError("a record placed by the source's coverage needs the outlines, and none were given")
    if coverage is None or coverage.kind != "countries":
        raise ValueError("a record can be placed by the source's coverage only where it lists countries")
    parts: list[Any] = []
    for code in coverage.codes:
        outline = outlines.get(code)
        if outline is None:
            raise ValueError(f"no outline is kept for {code}, which the source covers")
        parts.extend(outline["coordinates"])
    return {"type": "MultiPolygon", "coordinates": parts}


def zones_named(mapping: FieldMap, fields: Mapping[str, Any], geometry: Any) -> tuple[str, ...]:
    """The zones a record is placed on: none if it draws its own area.
    Raises Unresolved if it does neither."""
    if mapping.zones is None:
        raise ValueError("a record placed by zones needs the field that holds them")
    if geometry is not None:
        return ()
    named = fields.get(mapping.zones)
    if not isinstance(named, list | tuple) or not named or not all(isinstance(one, str) for one in named):
        raise Unresolved("the record draws no area and names no zone")
    return tuple(named)


def _zones(mapping: FieldMap, fields: Mapping[str, Any], geometry: Any, outlines: Outlines | None) -> dict[str, Any]:
    named = zones_named(mapping, fields, geometry)
    if not named:
        return _own(geometry)
    if outlines is None:
        raise ValueError("a record placed by zones needs the outlines, and none were given")
    parts: list[Any] = []
    for zone in named:
        outline = outlines.get(zone)
        if outline is None:
            raise Unresolved(f"no outline is kept or was fetched for {zone}")
        parts.extend(part for part in outline["coordinates"] if part not in parts)
    return {"type": "MultiPolygon", "coordinates": parts}


def _own(geometry: Any) -> dict[str, Any]:
    if not isinstance(geometry, Mapping):
        raise Unresolved("the record has no geometry")
    shape = geometry.get("type")
    if shape not in _DEPTH:
        raise Unresolved(f"the record's geometry is a {shape}, which a finding cannot hold")
    return {"type": shape, "coordinates": _trim(geometry.get("coordinates"), _DEPTH[shape])}


def _trim(coordinates: Any, depth: int) -> list[Any]:
    """The coordinates with every position cut to longitude and latitude."""
    if not isinstance(coordinates, list) or not coordinates:
        raise Unresolved("the record's geometry has no coordinates")
    if depth > 0:
        return [_trim(inner, depth - 1) for inner in coordinates]
    if len(coordinates) < 2:
        raise Unresolved(f"{coordinates!r} is not a position")
    longitude, latitude = coordinates[0], coordinates[1]
    for value, limit in ((longitude, 180), (latitude, 90)):
        if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
            raise Unresolved(f"{coordinates!r} is not a position")
        if abs(value) > limit:
            raise Unresolved(f"{coordinates!r} is not on the globe")
    return [longitude, latitude]
