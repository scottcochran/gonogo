"""tiles.py: the points a forecast is asked at (ADR 0047).

A forecast is asked for one point at a time, and a plan is an area. One
point in the middle of a long way would speak for both its ends. So the
envelope is covered by the squares of a grid fixed on the globe, and each
square it touches is asked about once, at one point. What the source says of
the point is taken to hold for the square.

  - Only land is asked about: the outlines given, which are those of the
    counties the Weather Service forecasts for (ADR 0043). It has no
    forecast here for a point at sea, or in another country.
  - The squares start at a quarter of a degree, and grow by as much until
    there are no more of them than may be asked about. So a long way is
    sampled more coarsely than a short one, and none is refused for its
    length.
  - The point is the one farthest from the edges of what the square and the
    envelope share, on land. A point near a shore or a border may fall in a
    cell the source calls sea, or another country's.

The grid is fixed on the globe and not on the plan, and the point is written
to four decimals, as the service wants it.
"""

import itertools
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import shapely
from shapely.geometry import Polygon, box, shape
from shapely.geometry.base import BaseGeometry

# The side of the smallest square, in degrees, and the step it grows by.
SMALLEST = 0.25


@dataclass(frozen=True, slots=True)
class Tile:
    """One square, and the point asked about in it."""

    west: float
    south: float
    side: float
    longitude: float
    latitude: float

    @property
    def point(self) -> str:
        """The point as a part of an address: latitude, then longitude."""
        return f"{_written(self.latitude)},{_written(self.longitude)}"

    def geometry(self) -> dict[str, Any]:
        west, south, east, north = self.west, self.south, self.west + self.side, self.south + self.side
        ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
        return {"type": "Polygon", "coordinates": [ring]}


def _written(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _valid(geometry: BaseGeometry) -> BaseGeometry:
    return geometry if geometry.is_valid else shapely.make_valid(geometry)


def _polygons(geometry: BaseGeometry) -> list[Polygon]:
    if isinstance(geometry, Polygon):
        return [geometry]
    return [one for part in getattr(geometry, "geoms", ()) for one in _polygons(part)]


def _largest(geometry: BaseGeometry) -> Polygon | None:
    """The largest polygon in a shape, or None: a shared edge is no area."""
    areas = [part for part in _polygons(geometry) if part.area > 0]
    return max(areas, key=lambda part: part.area) if areas else None


def covering(envelope: Mapping[str, Any], land: Iterable[Mapping[str, Any]], most: int) -> tuple[Tile, ...]:
    """The squares that cover what an envelope and the land share, no more
    than `most` of them, from the south-west. None, if they share nothing.

    `most` is four or more: however large the squares, an envelope can lie
    over the corner where four of them meet."""
    if most < 4:
        raise ValueError("an envelope can touch four squares of any size, so at least four may be asked about")
    area = _valid(shape(dict(envelope)))
    pieces = [piece for piece in (_valid(shape(dict(one))).intersection(area) for one in land) if not piece.is_empty]
    shared = shapely.union_all(pieces)
    if _largest(shared) is None:
        return ()
    side = SMALLEST
    while len(found := _squares(shared, side)) > most:
        side += SMALLEST
    return found


def _squares(shared: BaseGeometry, side: float) -> tuple[Tile, ...]:
    west, south, east, north = shared.bounds
    columns = range(math.floor(west / side), math.floor(east / side) + 1)
    rows = range(math.floor(south / side), math.floor(north / side) + 1)
    found = []
    for row, column in itertools.product(rows, columns):
        left, low = column * side, row * side
        piece = _largest(shared.intersection(box(left, low, left + side, low + side)))
        if piece is None:
            continue
        middle = shapely.get_coordinates(shapely.maximum_inscribed_circle(piece))[0]
        found.append(Tile(west=left, south=low, side=side, longitude=float(middle[0]), latitude=float(middle[1])))
    return tuple(found)
