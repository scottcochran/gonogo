"""round.py: a way round a closure (ADR 0053).

A way out with a closure on it is not lost until the router has been asked
for a way round. The road is ruled out where the closure lies on the way, by
points on the way itself, and the answer is laid over every closure in turn.
If it meets one, that road is ruled out too, and the router is asked again, a
few times.

Points are used and not the closure's own shape. The feed may draw a road by
its other carriageway, twenty metres off, and a point there would rule out
the wrong one.

This is for a way that may go anywhere. A second way out that must keep off
the first goes round by `second_way`, which rules out both.
"""

from collections.abc import Sequence

from shapely.geometry.base import BaseGeometry

from agents.routes.client import MOST_AVOIDED, NoRoute, Route, Router
from agents.routes.second import TRIES, blocked


async def way_round(
    router: Router, line: Sequence[Sequence[float]], mode: str, closures: Sequence[BaseGeometry]
) -> Route | None:
    """A way between the line's ends that no closure lies on, or None.
    Raises RouterFailure."""
    ends = [(float(line[index][0]), float(line[index][1])) for index in (0, -1)]
    avoid = blocked(line, closures)
    for _ in range(TRIES):
        if len(avoid) > MOST_AVOIDED:
            return None
        try:
            route = await router.route(ends, mode, avoid=avoid)
        except NoRoute:
            return None
        found = blocked(route.joined(ends)["coordinates"], closures)
        if not found:
            return route
        avoid += found
    return None
