"""question.py: what a source is asked about: an area and a span of time.

An adapter is asked about an envelope (ADR 0022): the plan, widened by
margins, as GeoJSON (ADR 0017). A source that is asked by a box needs the
box around that geometry. A source that takes a span of time needs its start
and its end.

The box is the smallest one that holds every position of the geometry. It
always holds the envelope and usually more, so a source asked by a box
answers with records outside the envelope too. Placing each finding in the
envelope, or setting it aside, is done afterwards, by the same code for
every source (ADR 0017).

A geometry that crosses the 180th meridian has positions near both +180 and
-180. The smallest box that holds those numbers runs the long way round the
world. That is refused here, not asked: the answer would be about the wrong
half of the planet. Envelopes that cross the meridian arrive with the code
that builds envelopes.
"""

import datetime
import math
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Box:
    """A box in degrees, WGS 84. West is less than or equal to east."""

    west: float
    south: float
    east: float
    north: float


@dataclass(frozen=True, slots=True)
class Window:
    """A span of time, in UTC. The start is not after the end."""

    start: datetime.datetime
    end: datetime.datetime

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("a window's times each have a zone")
        if self.start > self.end:
            raise ValueError("a window starts before it ends")


def _positions(coordinates: Any) -> Iterator[tuple[float, float]]:
    """Every position in the coordinates of a GeoJSON geometry, whatever its
    type: a position is a list that starts with two numbers."""
    if not isinstance(coordinates, list) or not coordinates:
        raise ValueError("a geometry's coordinates are lists of positions")
    if isinstance(coordinates[0], list):
        for inner in coordinates:
            yield from _positions(inner)
        return
    if len(coordinates) < 2 or not all(_is_number(value) for value in coordinates[:2]):
        raise ValueError(f"{coordinates!r} is not a position")
    yield float(coordinates[0]), float(coordinates[1])


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def box_around(geometry: Mapping[str, Any]) -> Box:
    """The smallest box that holds every position of a GeoJSON geometry.

    Raises ValueError for a geometry with no positions, one with a position
    off the globe, and one wider than half the world: see the module's
    opening.
    """
    positions = list(_positions(geometry.get("coordinates")))
    west = min(longitude for longitude, _ in positions)
    east = max(longitude for longitude, _ in positions)
    south = min(latitude for _, latitude in positions)
    north = max(latitude for _, latitude in positions)
    if west < -180 or east > 180 or south < -90 or north > 90:
        raise ValueError("the geometry has a position that is not on the globe")
    if east - west > 180:
        raise ValueError("the geometry is wider than half the world, or crosses the 180th meridian")
    return Box(west=west, south=south, east=east, north=north)
