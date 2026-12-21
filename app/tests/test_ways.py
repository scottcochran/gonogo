"""test_ways.py: the second way out, and the way round a closure, from the
search to the briefing (ADR 0052, 0053).

The router's side is recorded conversations (tests/routes/second-* and
round-shore), each every question one search asked, with its answer. A question that was
not recorded fails the test, so a change to how the search asks shows here.
"""

import dataclasses
import datetime
import itertools
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import httpx
import pytest
from shapely.geometry import LineString, shape

from agents.envelope import Envelope, Margins, build, on_road, road_along
from agents.graph import facts, ways
from agents.models.fake import FakeModel
from agents.policy.client import Policy
from agents.routes.client import Position, Router, apart_m, decoded
from agents.routes.second import confirmed, second_way, stands_apart
from agents.sources.outlines import Outlines
from agents.sources.registry import Registry
from graphs import FakeAsker, answered, narration, recordings, run_to_end, services, shapes, the_plan
from support import RunningOPA, run

TABLE = {"alternate": True, "shared_ends_km": 5}
MARGINS = Margins.from_policy(
    {
        "destination_radius_km": 25,
        "slack_before_hours": 6,
        "slack_after_hours": 12,
        "ingress": {"mode": "drive", "corridor_width_km": 10, "delay_hours": 3, "speed_kmh": 40},
        "egress": {"mode": "drive", "corridor_width_km": 10, "delay_hours": 3, "speed_kmh": 40},
    }
)
LEG = {"lon": 1e-5, "lat": 1e-5}


def kept(name: str) -> list[dict[str, Any]]:
    folder = Path(__file__).parent / "routes"
    found: list[dict[str, Any]] = []
    for path in (folder / f"second-{name}.json", folder / f"round-{name}.json"):
        if path.exists():
            found += json.loads(path.read_text(encoding="utf-8"))
    return found


def near(one: Sequence[Mapping[str, float]], other: Sequence[Mapping[str, float]]) -> bool:
    """The same points, to within a metre: another machine's arithmetic may
    round the last digit the other way."""
    return len(one) == len(other) and all(
        abs(a[key] - b[key]) <= LEG[key] for a, b in zip(one, other, strict=True) for key in LEG
    )


def the_router(name: str) -> Router:
    conversation = kept(name)

    def answer(request: httpx.Request) -> httpx.Response:
        asked = json.loads(request.content)
        for each in conversation:
            question = each["question"]
            if near(question["locations"], asked["locations"]) and near(
                question.get("exclude_locations", []), asked.get("exclude_locations", [])
            ):
                return httpx.Response(each["status"], json=each["answer"])
        raise AssertionError("the router was asked something that was not recorded")

    return Router(
        "http://router.test", datetime.date(2026, 12, 20), covers="Minnesota", transport=httpx.MockTransport(answer)
    )


def ends(name: str) -> list[Position]:
    return [(place["lon"], place["lat"]) for place in kept(name)[0]["question"]["locations"]]


def the_way(name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """The way out and the way in as the user confirmed them."""

    async def work() -> tuple[dict[str, Any], dict[str, Any]]:
        async with the_router(name) as router:
            there = ends(name)
            out = await router.route(there, "drive")
            back = await router.route(there[::-1], "drive")
            return out.joined(there), back.joined(there[::-1])

    return run(work())


def legs(name: str) -> dict[str, Any]:
    out, into = the_way(name)
    return {"egress": {"mode": "drive", "route": out}, "ingress": {"mode": "drive", "route": into}}


def find(name: str, plan: Mapping[str, Any], table: Mapping[str, Any] = TABLE) -> dict[str, Any]:
    async def work() -> dict[str, Any]:
        async with the_router(name) as router:
            return await ways.find(plan, table, router)

    return run(work())


# The search


def test_a_second_way_uses_other_roads_but_for_its_ends() -> None:
    plan = legs("shore")
    found = find("shore", plan)
    assert found["data_date"] == "2026-12-20"
    assert found["egress"] == {"distance_m": 28_726, "duration_minutes": 21}
    second = found["second"]
    assert (second["distance_m"], second["duration_minutes"]) == (66_783, 99)
    assert "no_second_way" not in found
    first, other = plan["egress"]["route"]["coordinates"], second["route"]["coordinates"]
    assert (other[0], other[-1]) == (first[0], first[-1])
    shared = [at for at in other if min(apart_m(tuple(at), tuple(each)) for each in first) < 50]
    assert shared
    assert all(min(apart_m(tuple(at), tuple(first[end])) for end in (0, -1)) < 5_000 for at in shared)


def test_the_points_are_set_closer_until_nothing_is_shared() -> None:
    """The first answer from Lutsen to Duluth still ran with the first way.
    What is left at the end is a crossing on a road of its own."""
    excluded = [len(each["question"].get("exclude_locations", [])) for each in kept("crossing")]
    assert len([count for count in excluded if count]) > 1
    assert max(excluded) <= 50
    assert find("crossing", legs("crossing"))["second"]["distance_m"] > 200_000


def test_a_dead_end_has_no_second_way() -> None:
    found = find("dead-end", legs("dead-end"))
    assert found["no_second_way"] == "none-found"
    assert "second" not in found
    assert "egress" in found, "the first way is still the router's"


def test_a_way_drawn_by_hand_has_no_second_one() -> None:
    plan = legs("shore")

    def none(request: httpx.Request) -> httpx.Response:
        # The road, whatever the line is led through: one leg for each part.
        answer = kept("shore")[0]["answer"]
        road = decoded(answer["trip"]["legs"][0]["shape"])
        count = len(json.loads(request.content)["locations"]) - 1
        cuts = [round(index * (len(road) - 1) / count) for index in range(count + 1)]
        parts = [road[a : b + 1] for a, b in itertools.pairwise(cuts)]
        answer["trip"]["legs"] = [{"shape": encoded(part)} for part in parts]
        return httpx.Response(200, json=answer)

    async def work(line: list[Any]) -> dict[str, Any]:
        plan["egress"]["route"] = {"type": "LineString", "coordinates": line}
        async with Router(
            "http://router.test", datetime.date(2026, 12, 20), transport=httpx.MockTransport(none)
        ) as router:
            return await ways.find(plan, TABLE, router)

    a, b = plan["egress"]["route"]["coordinates"][0], plan["egress"]["route"]["coordinates"][-1]
    for line in ([a, b], [a, [-90.5, 47.7], b]):
        found = run(work(line))
        assert found["no_second_way"] == "drawn-by-hand"
        assert "egress" not in found


def test_a_way_led_through_a_point_is_still_the_router_s() -> None:
    """The plan does not name the point, so it is found from the line."""
    line = [(-90.0, 47.0), (-90.0, 47.1), (-90.1, 47.1), (-90.0, 47.1), (-90.0, 47.2)]
    straight = [line[0], line[1], line[4]]
    asked: list[int] = []

    def answer(request: httpx.Request) -> httpx.Response:
        places = json.loads(request.content)["locations"]
        asked.append(len(places))
        way = line if any(place["lon"] == -90.1 for place in places) else straight
        parts = [way] if len(places) == 2 else [way[:3], way[2:]]
        trip = {
            "legs": [{"shape": encoded(part)} for part in parts],
            "summary": {"length": 30.0, "time": 1200},
            "status": 0,
            "units": "kilometers",
        }
        return httpx.Response(200, json={"trip": trip})

    async def work() -> bool:
        async with Router(
            "http://router.test", datetime.date(2026, 12, 20), transport=httpx.MockTransport(answer)
        ) as router:
            return await confirmed(router, line, "drive") is not None

    assert run(work())
    assert asked == [2, 3]


def test_a_way_that_always_shares_is_not_given() -> None:
    first = kept("shore")[0]
    asked: list[int] = []

    def same(request: httpx.Request) -> httpx.Response:
        asked.append(len(json.loads(request.content).get("exclude_locations", [])))
        return httpx.Response(200, json=first["answer"])

    async def work() -> Any:
        async with Router(
            "http://router.test", datetime.date(2026, 12, 20), transport=httpx.MockTransport(same)
        ) as router:
            way = await router.route(ends("shore"), "drive")
            return await second_way(router, way.line, ends("shore"), "drive", 5_000.0)

    assert run(work()) is None
    assert 1 < len(asked) <= 5
    assert max(asked) <= 50


def test_a_router_that_is_not_there_stops_nothing() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    async def work() -> dict[str, Any]:
        async with Router(
            "http://router.test", datetime.date(2026, 12, 20), transport=httpx.MockTransport(refuse)
        ) as router:
            return await ways.find(legs_, TABLE, router)

    legs_ = legs("shore")
    assert run(work()) == {"no_second_way": "not-looked-for"}
    assert run(ways.find(legs_, TABLE, None)) == {"no_second_way": "not-looked-for"}
    assert run(ways.find(legs_, {"alternate": False}, None)) == {}, "none is wanted"


# The envelope over both


def shore_plan(repository: Path) -> dict[str, Any]:
    plan = the_plan(repository)
    out, into = the_way("shore")
    marais, lutsen = ends("shore")
    plan["destination"] = [{"name": "Grand Marais", "geometry": {"type": "Point", "coordinates": list(marais)}}]
    home = {"name": "Lutsen", "geometry": {"type": "Point", "coordinates": list(lutsen)}}
    plan["egress"] = {"place": home, "mode": "drive", "route": out}
    plan["ingress"] = {"place": home, "mode": "drive", "route": into}
    return plan


def both(repository: Path) -> tuple[Envelope, Envelope, dict[str, Any]]:
    plan = shore_plan(repository)
    second = find("shore", plan)["second"]["route"]
    return build(plan, MARGINS), build(plan, MARGINS, second), second


def closure(line: Any, **more: str) -> dict[str, Any]:
    return {"id": "c", "kind": "closure", "relation": "in-margin", "meets": ["egress"],
            "area": {"geometry": {"type": "Point", "coordinates": line}}, **more}  # fmt: skip


def test_the_envelope_holds_both_ways_out(repository: Path) -> None:
    one, two, second = both(repository)
    line = LineString(second["coordinates"])
    assert not one.egress.covers(line)
    assert two.egress.covers(line)
    assert one.egress.difference(two.egress).area < 1e-12
    assert two.ingress.equals(one.ingress)
    assert two.end > one.end, "open for the longer way"
    assert two.plan_area.equals(one.plan_area), "the second way is not the plan"
    assert two.plan_end == one.plan_end


def test_each_way_out_is_lost_by_a_closure_on_it(repository: Path, registry: Registry) -> None:
    _, envelope, second = both(repository)
    access = [{"id": "us-mn-work-zones", "reached": True}]
    middle = second["coordinates"][len(second["coordinates"]) // 2]
    first = envelope.way_out.line.coords[len(envelope.way_out.line.coords) // 2]
    primary, alternate = {"role": "primary"}, {"role": "alternate", "independent": True}

    def said(found: Sequence[Mapping[str, Any]], reports: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        return facts.ways_out(found, reports, registry, envelope)

    assert said([], access) == [{**primary, "lost": False}, {**alternate, "lost": False}]
    assert said([], []) == [], "nothing spoke for the roads"
    assert said([closure(middle)], access) == [{**primary, "lost": False}, {**alternate, "lost": True}]
    assert said([closure(first)], access) == [{**primary, "lost": True}, {**alternate, "lost": False}]
    assert said([closure(first)], []) == [{**primary, "lost": True}]
    # Twenty metres off the line is the same road. Two hundred is another.
    beside = [first[0], first[1] + 0.0002]
    assert said([closure(beside)], access)[0]["lost"]
    assert not said([closure([first[0], first[1] + 0.002])], access)[0]["lost"]
    # A closure that ends before the party sets out closes nothing.
    assert not said([closure(first, expires="2026-07-01T00:00:00Z")], access)[0]["lost"]


def test_a_condition_near_the_first_way_says_to_leave_by_the_second(repository: Path) -> None:
    alone, envelope, second = both(repository)
    opened = [{"role": "primary", "lost": False}, {"role": "alternate", "independent": True, "lost": False}]
    first = envelope.way_out.line.coords[len(envelope.way_out.line.coords) // 2]
    lake = closure([first[0] + 0.02, first[1] - 0.05])
    inland = closure(second["coordinates"][len(second["coordinates"]) // 2])
    assert facts.leave_by(lake, opened, envelope) == "egress-alternate"
    assert facts.leave_by(inland, opened, envelope) == "egress-primary"
    assert facts.leave_by(lake, [opened[0], {**opened[1], "lost": True}], envelope) == "egress-primary"
    assert facts.leave_by(lake, opened, alone) == "egress-primary", "there is no second"


# A way round a closure


def along(line: Sequence[Any], part: float, name: str) -> dict[str, Any]:
    """A closure as a feed draws one: a stretch of the road, eleven metres to
    the side."""
    at = int(len(line) * part)
    stretch = [[lon, round(lat + 0.0001, 6)] for lon, lat in line[at : at + 12]]
    return {"id": name, "kind": "closure", "area": {"geometry": {"type": "LineString", "coordinates": stretch}}}


@dataclasses.dataclass
class Shore:
    """Grand Marais to Lutsen: the shore road, and a way inland."""

    plan: dict[str, Any]
    routed: dict[str, Any]
    envelope: Envelope
    first: list[Any]
    second: list[Any]

    def round(self, *closures: Mapping[str, Any], envelope: Envelope | None = None) -> dict[str, Any]:
        async def work() -> dict[str, Any]:
            async with the_router("shore") as router:
                return await ways.go_round(self.plan, self.routed, TABLE, closures, envelope or self.envelope, router)

        return run(work())


@pytest.fixture
def shore(repository: Path) -> Shore:
    plan = shore_plan(repository)
    routed = find("shore", plan)
    second = routed["second"]["route"]
    return Shore(
        plan, routed, build(plan, MARGINS, second), plan["egress"]["route"]["coordinates"], second["coordinates"]
    )


def test_a_way_out_goes_round_a_closure(shore: Shore) -> None:
    shut = along(shore.first, 0.5, "a")
    found = shore.round(shut)
    assert list(found) == ["primary"]
    way = found["primary"]
    assert (way["distance_m"], way["duration_minutes"], way["avoids"]) == (30_709, 29, ["a"])
    line = way["route"]["coordinates"]
    assert (line[0], line[-1]) == (shore.first[0], shore.first[-1])
    assert not on_road(shape(shut["area"]["geometry"]), road_along(LineString(line)))
    assert stands_apart(shore.second, line, 5_000.0)
    assert shore.round() == {}, "nothing is shut"


def test_a_second_way_goes_round_and_still_keeps_off_the_first(shore: Shore) -> None:
    """With only the closure ruled out, the router goes back to the first."""
    shut = along(shore.second, 0.5, "b")
    found = shore.round(shut)
    assert list(found) == ["alternate"]
    assert (found["alternate"]["distance_m"], found["alternate"]["avoids"]) == (40_196, ["b"])
    line = found["alternate"]["route"]["coordinates"]
    assert stands_apart(shore.first, line, 5_000.0)
    assert not on_road(shape(shut["area"]["geometry"]), road_along(LineString(line)))


def test_both_ways_go_round_and_stand_apart(shore: Shore) -> None:
    found = shore.round(along(shore.first, 0.5, "a"), along(shore.second, 0.5, "b"))
    assert [(role, way["avoids"]) for role, way in found.items()] == [("primary", ["a"]), ("alternate", ["b"])]
    one, other = (way["route"]["coordinates"] for way in found.values())
    assert stands_apart(one, other, 5_000.0)


@pytest.mark.parametrize("which", ["first", "second"])
def test_a_way_out_with_no_way_round_is_lost(shore: Shore, registry: Registry, which: str) -> None:
    line, role = (shore.first, "primary") if which == "first" else (shore.second, "alternate")
    shut = along(line, 0.8, "a")
    rounds = shore.round(shut)
    assert rounds == {}
    access = [{"id": "us-mn-work-zones", "reached": True}]
    said = facts.ways_out([shut], access, registry, shore.envelope, rounds)
    assert [way["role"] for way in said if way["lost"]] == [role]


def test_a_way_round_that_leaves_the_area_assessed_does_not_count(shore: Shore) -> None:
    """Beyond it no source was asked, so another closure would not be seen."""
    margins = dataclasses.replace(MARGINS, egress=dataclasses.replace(MARGINS.egress, corridor_width_km=1))
    narrow = build(shore.plan, margins, shore.routed["second"]["route"])
    assert shore.round(along(shore.first, 0.5, "a"), envelope=narrow) == {}


def test_no_way_round_is_asked_for_a_way_drawn_by_hand_or_with_no_router(shore: Shore) -> None:
    shut = [along(shore.first, 0.5, "a")]

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    async def work(routed: Mapping[str, Any]) -> dict[str, Any]:
        async with Router(
            "http://router.test", datetime.date(2026, 12, 20), transport=httpx.MockTransport(refuse)
        ) as router:
            return await ways.go_round(shore.plan, routed, TABLE, shut, shore.envelope, router)

    assert run(work(shore.routed)) == {}
    assert run(work({"no_second_way": "drawn-by-hand"})) == {}
    assert run(ways.go_round(shore.plan, shore.routed, TABLE, shut, shore.envelope, None)) == {}


# The briefing


def test_a_run_goes_round_a_closure_of_the_second_way(
    opa: RunningOPA,
    decision_schemas: Path,
    registry: Registry,
    outlines: Outlines,
    repository: Path,
    shore: Shore,
) -> None:
    """The closure is in the margin, so the plan is not blocked, and the way
    out is still there. The shore road's own closure blocks the plan, though
    there is a way round it."""
    path = repository / "app/schemas/finding/examples/v1/valid/closure-extracted.json"
    example = json.loads(path.read_text(encoding="utf-8"))
    for key in ("relation", "meets", "quote"):
        del example[key]
    example |= {"source": {"id": "us-mn-work-zones", "tier": 1}, "method": "mapped", "link": "https://511mn.org/"}

    async def work(line: list[Any]) -> dict[str, Any]:
        shut = example | {"area": {"name": "A road", **along(line, 0.5, "a")["area"]}}
        asker = FakeAsker({"us-mn-work-zones": answered("us-mn-work-zones", shut)})
        said = narration("insufficient-information", [], [])
        async with Policy(opa.address, decision_schemas) as policy, the_router("shore") as router:
            model = FakeModel(shapes(repository), recordings([said, said]))
            built = services(policy, model, asker, registry, outlines, repository, opa.digest)
            built.router = router
            return await run_to_end(built, shore.plan)

    end = run(work(shore.second))
    primary, alternate = end["briefing"]["routes"]["egress"]
    assert "avoids" not in primary
    assert (alternate["distance_m"], alternate["lost"]) == (40_196, False)
    assert alternate["avoids"] == [end["briefing"]["findings"][0]["id"]]
    assert "egress-alternate" not in end["emergency"]["missing"]
    assert end["briefing"]["verdict"]["class"] != "do-not-proceed"

    end = run(work(shore.first))
    primary, alternate = end["briefing"]["routes"]["egress"]
    assert (primary["distance_m"], primary["lost"], len(primary["avoids"])) == (30_709, False, 1)
    assert end["briefing"]["verdict"]["class"] == "do-not-proceed"
    assert end["briefing"]["plan"]["egress"]["route"]["coordinates"] == shore.first, "the plan is as confirmed"


@pytest.mark.parametrize("answers", [True, False], ids=["the road feed answered", "it did not"])
def test_a_run_gives_a_second_way_out(
    opa: RunningOPA,
    decision_schemas: Path,
    registry: Registry,
    outlines: Outlines,
    repository: Path,
    answers: bool,
) -> None:
    plan = shore_plan(repository)
    asker = FakeAsker({"us-mn-work-zones": answered("us-mn-work-zones")} if answers else {})
    said = narration("insufficient-information", [], [])

    async def work() -> dict[str, Any]:
        async with Policy(opa.address, decision_schemas) as policy, the_router("shore") as router:
            model = FakeModel(shapes(repository), recordings([said, said]))
            built = services(policy, model, asker, registry, outlines, repository, opa.digest)
            built.router = router
            return await run_to_end(built, plan)

    end = run(work())
    routes = end["briefing"]["routes"]
    assert [(route["id"], route["distance_m"], route["duration_minutes"]) for route in routes["egress"]] == [
        ("egress-primary", 28_726, 21),
        ("egress-alternate", 66_783, 99),
    ]
    assert routes["egress"][1]["independent"] is True
    assert routes["data_date"] == "2026-12-20"
    lacking = {"egress-primary", "egress-alternate"} & set(end["emergency"]["missing"])
    assert lacking == (set() if answers else {"egress-primary", "egress-alternate"})


def encoded(line: Sequence[Position]) -> str:
    """A line as the router writes one: the other way round from decoded()."""
    text, last = "", (0, 0)
    for lon, lat in line:
        now = (round(lat * 1e6), round(lon * 1e6))
        for value in (now[0] - last[0], now[1] - last[1]):
            left = ~(value << 1) if value < 0 else value << 1
            while left >= 0x20:
                text += chr((0x20 | (left & 0x1F)) + 63)
                left >>= 5
            text += chr(left + 63)
        last = now
    return text
