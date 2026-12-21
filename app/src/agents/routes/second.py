"""second.py: a second way out that stands apart from the first (ADR 0052).

The router's own alternates are second good roads for the same trip, and
often share half of the first. So the second way out is asked for with the
first ruled out: points along it, and a way that uses none of those roads.

  confirmed     the router's own way behind a plan's line, or None when the
                line is not one the router drew. A line drawn by hand cannot
                be compared with a road
  second_way    a way that stands apart from a first one, or None

**What is shared is measured, never assumed.** Points five kilometres apart
can leave a stretch between them open, and the router will take it: asked on
2026-12-21 for a way from Lutsen to Duluth, the first answer still shared six
kilometres in the middle. So each answer is laid over the first way. Where
they run together the points are set closer, and the router is asked again, a
few times. A way that still shares is not given.

Two ways may run together at each end, as far as policy says, because a party
leaves by the road it is on. The stretch is never more than a quarter of the
first way, so a short way is not all ends.

They may also cross. Points rule out a road and not the crossings over it. At
an interchange the second way can run beside the first for a few hundred
metres, on a road of its own, before it leaves on the other side. A clean
answer is looked for first, and one with a crossing that long is given when
there is none.
"""

from collections.abc import Sequence
from typing import Any

import numpy as np
import shapely
from shapely.geometry import LineString
from shapely.ops import substring

from agents.envelope import SAME_ROAD_M, Projection, projected
from agents.routes.client import NoRoute, Position, Route, Router

# Two roads that cross are within SAME_ROAD_M of each other for about 100
# metres, and for longer where they cross at a slant. Past the first, another
# answer is looked for. Past the second, the ways share a road.
CROSSING_M = 200.0
LONGEST_CROSSING_M = 500.0

# The points that rule out the first way: the router allows 50.
MOST_POINTS = 48
CLOSEST_POINTS_M = 500.0

# How many times the points are set closer where the ways still run together,
# and the points given to one such stretch.
TRIES = 4
POINTS_A_STRETCH = 10

# The points a line is asked about before it is said not to be the router's.
# One question may hold 20 places by car, with the two ends.
MOST_THROUGH = 18


async def confirmed(router: Router, line: Sequence[Sequence[float]], mode: str) -> Route | None:
    """The router's way, when the line is one. It is asked for again between
    the line's ends. The user may have led it through some points, which the
    plan does not name: so where the answer leaves the line, the line's
    farthest point is added and the router is asked again. Raises
    RouterFailure."""
    points: list[Position] = [(float(point[0]), float(point[1])) for point in line]
    ends = [points[0], points[-1]]
    forward, _ = projected(LineString(points))
    drawn = _flat(points, forward)
    corners = shapely.points(shapely.get_coordinates(drawn))
    through: set[int] = set()
    for _ in range(MOST_THROUGH + 1):
        try:
            route = await router.route([ends[0], *(points[index] for index in sorted(through)), ends[1]], mode)
        except NoRoute:
            return None
        answer = _flat(route.joined(ends)["coordinates"], forward)
        if _same(drawn, answer):
            return route
        away = np.atleast_1d(shapely.distance(corners, answer))
        farthest = int(np.argmax(away))
        if away[farthest] <= SAME_ROAD_M or farthest in (*through, 0, len(points) - 1):
            return None
        through.add(farthest)
    return None


async def second_way(
    router: Router, first: Route, ends: Sequence[Position], mode: str, shared_m: float
) -> Route | None:
    """A way between the ends that shares no more than `shared_m` with the
    first at each end, or None. Raises RouterFailure."""
    forward, back = projected(LineString(first.line))
    along = _flat(first.line, forward)
    if along.length <= 0:
        return None
    end = min(shared_m, along.length / 4)
    closer: list[float] = []
    crossing: Route | None = None
    for _ in range(TRIES):
        avoid = _positions(along, [*_spread(along.length, end, MOST_POINTS - len(closer)), *closer], back)
        try:
            route = await router.route(ends, mode, avoid=avoid)
        except NoRoute:
            return crossing
        shared = _shared(along, _flat(route.line, forward), end)
        if not shared:
            return route
        if crossing is None and all(stop - start <= LONGEST_CROSSING_M for start, stop in shared):
            crossing = route
        for start, stop in shared:
            count = min(POINTS_A_STRETCH, max(1, round((stop - start) / CLOSEST_POINTS_M)))
            closer += [start + (stop - start) * (index + 0.5) / count for index in range(count)]
        if len(closer) >= MOST_POINTS:
            break
    return crossing


def _spread(length: float, end: float, most: int) -> list[float]:
    """Distances along the first way, evenly between its two ends."""
    middle = length - 2 * end
    count = min(most, max(1, int(middle // CLOSEST_POINTS_M)))
    return [end + middle * (index + 0.5) / count for index in range(count)]


def _shared(along: LineString, other: LineString, end: float) -> list[tuple[float, float]]:
    """Where the first way runs with the other between its two ends, as
    distances along the first. Crossings are left out."""
    middle = substring(along, end, along.length - end)
    together = shapely.intersection(middle, shapely.buffer(other, SAME_ROAD_M))
    found = []
    for part in shapely.get_parts(shapely.line_merge(together)):
        if part.length <= CROSSING_M:
            continue
        near, far = (along.project(shapely.Point(part.coords[index])) for index in (0, -1))
        found.append((min(near, far), max(near, far)))
    return sorted(found)


def _same(one: LineString, other: LineString) -> bool:
    """Whether two lines are the same road, all the way."""
    return bool(
        shapely.covers(shapely.buffer(one, SAME_ROAD_M), other)
        and shapely.covers(shapely.buffer(other, SAME_ROAD_M), one)
    )


def _flat(line: Sequence[Any], forward: Projection) -> LineString:
    flat: LineString = shapely.transform(LineString(line), forward)
    return flat


def _positions(along: LineString, distances: Sequence[float], back: Projection) -> list[Position]:
    points = np.array([along.interpolate(distance).coords[0] for distance in distances])
    return [(round(float(lon), 6), round(float(lat), 6)) for lon, lat in back(points)]
