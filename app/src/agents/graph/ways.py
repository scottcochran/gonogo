"""ways.py: what the router says of a confirmed plan's ways (ADR 0024, 0052).

After the user confirms and before the envelope is built, code asks the
router two things. Is each way in the plan one the router drew? If so the
briefing gives its length, its time and the date of the roads. And is there a
second way out that stands apart from the first? The sources are then asked
about both.

The answer goes into the run's state as JSON:

  data_date       the date of the roads, when the router drew a way
  ingress,        the length and the time of a way the router drew
  egress
  second          the second way out: its line, length and time
  no_second_way   why there is none, from vocabulary.no_second_way:
                  drawn-by-hand, none-found or not-looked-for

A router that is not there or does not answer stops nothing. There is then no
second way out, and policy counts it as missing.
"""

import asyncio
from collections.abc import Mapping
from typing import Any

from agents.routes.client import Route, Router, RouterFailure
from agents.routes.second import confirmed, second_way

# How long the router is given for all of it. A question takes milliseconds.
SECONDS = 20.0


async def find(plan: Mapping[str, Any], table: Mapping[str, Any], router: Router | None) -> dict[str, Any]:
    """What the router says of the plan's ways. `table` is the egress part
    of the profile's emergency table, as admission returned it."""
    wanted = bool(table["alternate"])
    if router is None:
        return _without("not-looked-for", wanted)
    try:
        async with asyncio.timeout(SECONDS):
            return await _find(plan, table, router, wanted)
    except (RouterFailure, TimeoutError):
        return _without("not-looked-for", wanted)


async def _find(plan: Mapping[str, Any], table: Mapping[str, Any], router: Router, wanted: bool) -> dict[str, Any]:
    drawn: dict[str, Route] = {}
    for leg in ("ingress", "egress"):
        route = await confirmed(router, plan[leg]["route"]["coordinates"], plan[leg]["mode"])
        if route is not None:
            drawn[leg] = route
    known: dict[str, Any] = {leg: _measured(route) for leg, route in drawn.items()}
    if drawn:
        known["data_date"] = router.data_date.isoformat()
    if "egress" not in drawn:
        return {**known, **_without("drawn-by-hand", wanted)}
    if not wanted:
        return known
    line = plan["egress"]["route"]["coordinates"]
    ends = [(line[0][0], line[0][1]), (line[-1][0], line[-1][1])]
    second = await second_way(router, drawn["egress"], ends, plan["egress"]["mode"], table["shared_ends_km"] * 1000.0)
    if second is None:
        return {**known, **_without("none-found", wanted)}
    return {**known, "second": {"route": second.joined(ends), **_measured(second)}}


def _measured(route: Route) -> dict[str, Any]:
    return {"distance_m": route.distance_m, "duration_minutes": route.duration_minutes}


def _without(why: str, wanted: bool) -> dict[str, Any]:
    return {"no_second_way": why} if wanted else {}
