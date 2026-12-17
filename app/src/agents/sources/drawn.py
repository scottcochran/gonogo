"""drawn.py: the area a source draws for one record, in an answer of its own.

Some sources list their records as points and draw each one's real area
elsewhere (ADR 0021, "the source's own geometry service"). A drought over
six countries is one point in the list. Placed there, it would be nowhere
near most of the people it is about.

This module reads such an answer: a feature collection in which each feature
is one shape, some of them areas. The area is every area drawn, as one,
except those the entry says are something else. Lines and points in it are
left out.

An answer that draws no area is not understood, and the source is not
reached. Falling back to the point would place the record where the source
did not.

A source may draw past the 180th meridian, with a longitude above 180. Such a
part is moved to where it is on the globe, and the area is in two pieces.
"""

from collections.abc import Mapping
from typing import Any

import shapely
from shapely.affinity import translate
from shapely.errors import ShapelyError
from shapely.geometry import box, shape
from shapely.geometry.base import BaseGeometry

from agents.sources.reached import NotUnderstood
from agents.sources.registry import Values

# About ten metres, in degrees: finer than any outline drawn here.
_DECIMALS = 4


def area(features: list[Any], without: Values | None, asked: Mapping[str, str]) -> dict[str, Any]:
    """The area the features draw, as a MultiPolygon.

    `asked` is the parameters the outline was asked for with. Where a
    feature has a property of the same name it must be the same: an outline
    of another event would place this one wrongly, and look right.
    """
    shapes: list[BaseGeometry] = []
    for number, feature in enumerate(features, 1):
        properties = feature.get("properties") if isinstance(feature, Mapping) else None
        if not isinstance(properties, Mapping):
            raise NotUnderstood(f"shape {number} of the outline is not a feature with properties")
        for name, value in asked.items():
            if name in properties and str(properties[name]) != value:
                raise NotUnderstood(f"the outline asked for {name}={value} is about {properties[name]!r}")
        geometry = feature.get("geometry")
        kind = geometry.get("type") if isinstance(geometry, Mapping) else None
        if kind not in ("Polygon", "MultiPolygon") or (without is not None and without.holds(properties)):
            continue
        try:
            drawn = shape(dict(geometry))
            shapes.append(drawn if drawn.is_valid else shapely.make_valid(drawn))
        except (ShapelyError, TypeError, ValueError, IndexError, AttributeError) as error:
            raise NotUnderstood(f"shape {number} of the outline cannot be drawn") from error
    parts = [part for part in _polygons(_on_the_globe(shapely.union_all(shapes))) if part.area > 0]
    if not parts:
        raise NotUnderstood("the outline draws no area")
    return {"type": "MultiPolygon", "coordinates": [_rings(part) for part in parts]}


def _on_the_globe(geometry: BaseGeometry) -> BaseGeometry:
    west, _, east, _ = geometry.bounds if not geometry.is_empty else (0, 0, 0, 0)
    if west >= -180 and east <= 180:
        return geometry
    return shapely.union_all(
        [translate(geometry.intersection(box(turn - 180, -90, turn + 180, 90)), -turn) for turn in (-360, 0, 360)]
    )


def _polygons(geometry: BaseGeometry) -> list[Any]:
    if geometry.geom_type == "Polygon":
        return [geometry]
    return [one for part in getattr(geometry, "geoms", ()) for one in _polygons(part)]


def _rings(polygon: Any) -> list[list[list[float]]]:
    return [
        [[round(x, _DECIMALS), round(y, _DECIMALS)] for x, y in shapely.get_coordinates(ring).tolist()]
        for ring in (polygon.exterior, *polygon.interiors)
    ]
