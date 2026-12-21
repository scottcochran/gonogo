"""second.py: a second way out that stands apart from the first (ADR 0052).

The router's own alternates are second good roads for the same trip, and
often share half of the first. So the second way out is asked for with the
first ruled out: points along it, and a way that uses none of those roads.

  confirmed     the router's own way behind a plan's line, or None when the
                line is not one the router drew. A line drawn by hand cannot
                be compared with a road
  second_way    a way that stands apart from a first one, or None
  blocked       where closures lie on a way, as points to rule out
  stands_apart  whether two ways do, as when one has gone round a closure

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
from shapely.geometry.base import BaseGeometry
from shapely.ops import substring

from agents.envelope import SAME_ROAD_M, Projection, on_road, projected, road_along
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
    drawn = flat(points, forward)
    corners = shapely.points(shapely.get_coordinates(drawn))
    through: set[int] = set()
    for _ in range(MOST_THROUGH + 1):
        try:
            route = await router.route([ends[0], *(points[index] for index in sorted(through)), ends[1]], mode)
        except NoRoute:
            return None
        answer = flat(route.joined(ends)["coordinates"], forward)
        if _same(drawn, answer):
            return route
        away = np.atleast_1d(shapely.distance(corners, answer))
        farthest = int(np.argmax(away))
        if away[farthest] <= SAME_ROAD_M or farthest in (*through, 0, len(points) - 1):
            return None
        through.add(farthest)
    return None


async def second_way(
    router: Router,
    first: Sequence[Any],
    ends: Sequence[Position],
    mode: str,
    shared_m: float,
    closures: Sequence[BaseGeometry] = (),
    shut: Sequence[Position] = (),
) -> Route | None:
    """A way between the ends that shares no more than `shared_m` with the
    first at each end, and that no closure lies on, or None. `shut` is where
    closures are already known to lie on a second way. Raises
    RouterFailure."""
    forward, back = projected(LineString(first))
    along = flat(first, forward)
    if along.length <= 0:
        return None
    end = min(shared_m, along.length / 4)
    closer: list[float] = []
    closed = list(shut)
    crossing: Route | None = None
    for _ in range(TRIES):
        left = MOST_POINTS - len(closer) - len(closed)
        if left <= 0:
            break
        avoid = [*positions(along, [*_spread(along.length, end, left), *closer], back), *closed]
        try:
            route = await router.route(ends, mode, avoid=avoid)
        except NoRoute:
            return crossing
        shared = _shared(along, flat(route.line, forward), end)
        met = blocked(route.joined(ends)["coordinates"], closures)
        if not shared and not met:
            return route
        if crossing is None and not met and all(stop - start <= LONGEST_CROSSING_M for start, stop in shared):
            crossing = route
        for start, stop in shared:
            count = min(POINTS_A_STRETCH, max(1, round((stop - start) / CLOSEST_POINTS_M)))
            closer += [start + (stop - start) * (index + 0.5) / count for index in range(count)]
        closed += met
    return crossing


def stands_apart(first: Sequence[Any], other: Sequence[Any], shared_m: float) -> bool:
    """Whether two ways share no more than each end, but for crossings."""
    forward, _ = projected(LineString(first))
    along = flat(first, forward)
    end = min(shared_m, along.length / 4)
    return all(stop - start <= LONGEST_CROSSING_M for start, stop in _shared(along, flat(other, forward), end))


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


def flat(line: Sequence[Any], forward: Projection) -> LineString:
    """A line in the projection, in metres."""
    found: LineString = shapely.transform(LineString(line), forward)
    return found


def positions(along: LineString, distances: Sequence[float], back: Projection) -> list[Position]:
    """The places at these distances along a projected line."""
    points = np.array([along.interpolate(distance).coords[0] for distance in distances])
    return [(round(float(lon), 6), round(float(lat), 6)) for lon, lat in back(points)]


def blocked(line: Sequence[Any], closures: Sequence[BaseGeometry]) -> list[Position]:
    """Points on the line, wherever a closure lies on it."""
    way = road_along(LineString(line))
    forward, back = projected(way.line)
    along = flat(line, forward)
    distances: list[float] = []
    for closure in closures:
        if not on_road(closure, way):
            continue
        beside = shapely.buffer(shapely.transform(closure, forward), SAME_ROAD_M)
        for part in shapely.get_parts(shapely.line_merge(shapely.intersection(along, beside))):
            start = along.project(shapely.Point(part.coords[0]))
            count = min(POINTS_A_STRETCH, max(1, round(part.length / CLOSEST_POINTS_M)))
            distances += [min(along.length, start + part.length * (index + 0.5) / count) for index in range(count)]
    return positions(along, distances, back) if distances else []
