"""resolvers.py: give a record its area (ADR 0021).

Every record gets an area before it is a finding. A statement that cannot be
placed cannot be said to concern a plan, or not to. The entry names the way.
One way exists so far:

  geometry   the record's own geometry: the source draws the area

The others join with the first source that needs each: the source's own
geometry service, an outline kept in this repository, the source's whole
coverage.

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

from agents.sources.outlines import Outlines
from agents.sources.reached import Unresolved
from agents.sources.registry import FieldMap

# How deep the lists of each type nest before a position is reached.
_DEPTH = {"Point": 0, "LineString": 1, "Polygon": 2, "MultiPolygon": 3}


def resolve(way: str, feature: Mapping[str, Any]) -> dict[str, Any]:
    """The area of one GeoJSON feature, resolved the way the entry names."""
    if way == "geometry":
        return _own(feature.get("geometry"))
    raise ValueError(f"no resolver is named {way}")


def place(mapping: FieldMap, fields: Mapping[str, Any], geometry: Any, outlines: Outlines | None) -> Mapping[str, Any]:
    """The area of one record, the way its entry names: its own geometry,
    or the outline kept for the country its code names.

    Raises Unresolved if the record cannot be placed. Raises ValueError if
    the entry asks for outlines and the caller gave none: a fault in the
    caller, not in the source.
    """
    if mapping.area != "country":
        return resolve(mapping.area, {"geometry": geometry})
    if mapping.code is None:
        raise ValueError("a record placed by a country needs the field that holds its code")
    if outlines is None:
        raise ValueError("a record placed by a country needs the outlines, and none were given")
    code = fields.get(mapping.code)
    if not isinstance(code, str) or not code:
        raise Unresolved("the record names no country")
    outline = outlines.get(code)
    if outline is None:
        raise Unresolved(f"no outline is kept for {code}")
    return outline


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
