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

Once the sources have answered, `go_round` asks for a way round each closure
that lies on a way out (ADR 0053).

A router that is not there or does not answer stops nothing. There is then no
second way out, and policy counts it as missing.
"""

import asyncio
from collections.abc import Mapping, Sequence
from typing import Any

import shapely
from shapely.geometry import LineString, shape

from agents.envelope import Envelope, current, lies_on
from agents.routes.client import Route, Router, RouterFailure
from agents.routes.round import way_round
from agents.routes.second import blocked, confirmed, second_way, stands_apart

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
    second = await second_way(
        router, drawn["egress"].line, ends, plan["egress"]["mode"], table["shared_ends_km"] * 1000.0
    )
    if second is None:
        return {**known, **_without("none-found", wanted)}
    return {**known, "second": {"route": second.joined(ends), **_measured(second)}}


async def go_round(
    plan: Mapping[str, Any],
    routed: Mapping[str, Any],
    table: Mapping[str, Any],
    found: Sequence[Mapping[str, Any]],
    envelope: Envelope,
    router: Router | None,
) -> dict[str, Any]:
    """The way round for each way out a closure lies on, by its role, with
    the closures it avoids. The two still stand apart. A way with none is left
    out: it is lost."""
    if router is None or "egress" not in routed:
        return {}
    try:
        async with asyncio.timeout(SECONDS):
            return await _go_round(plan, routed, table, found, envelope, router)
    except (RouterFailure, TimeoutError):
        return {}


async def _go_round(
    plan: Mapping[str, Any],
    routed: Mapping[str, Any],
    table: Mapping[str, Any],
    found: Sequence[Mapping[str, Any]],
    envelope: Envelope,
    router: Router,
) -> dict[str, Any]:
    closures = [one for one in found if one["kind"] == "closure" and current(one, envelope)]
    areas = [shapely.make_valid(shape(one["area"]["geometry"])) for one in closures]
    lines = {"primary": plan["egress"]["route"]["coordinates"]}
    if "second" in routed:
        lines["alternate"] = routed["second"]["route"]["coordinates"]
    shut = {
        role: [one["id"] for one in closures if way is not None and lies_on(one, way, envelope)]
        for role, way in (("primary", envelope.way_out), ("alternate", envelope.second_way_out))
    }
    mode, shared_m = plan["egress"]["mode"], table["shared_ends_km"] * 1000.0
    rounds: dict[str, Any] = {}
    for role, other in (("primary", "alternate"), ("alternate", "primary")):
        if not shut[role]:
            continue
        line = lines[role]
        ends = [(line[0][0], line[0][1]), (line[-1][0], line[-1][1])]
        # The other way out, unless it is shut. One that is shut is not in
        # the way.
        beside = lines[other] if other in lines and (not shut[other] or other in rounds) else None
        if role == "alternate" and beside is not None:
            route = await second_way(router, beside, ends, mode, shared_m, areas, blocked(line, areas))
        else:
            route = await way_round(router, line, mode, areas)
        if route is None:
            continue
        joined = route.joined(ends)
        # The sources were asked about the envelope and no farther. A way that
        # leaves it may be closed where nobody was asked.
        if not envelope.egress.covers(LineString(joined["coordinates"])):
            continue
        # The first way round may be the second way. Then the first is lost,
        # and the second is the way out.
        if beside is not None and not stands_apart(beside, joined["coordinates"], shared_m):
            continue
        lines[role] = joined["coordinates"]
        rounds[role] = {"route": joined, **_measured(route), "avoids": shut[role]}
    return rounds


def _measured(route: Route) -> dict[str, Any]:
    return {"distance_m": route.distance_m, "duration_minutes": route.duration_minutes}


def _without(why: str, wanted: bool) -> dict[str, Any]:
    return {"no_second_way": why} if wanted else {}
