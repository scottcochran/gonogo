"""test_work_zones.py: the states' work zone feeds, which share one format
(WZDx), one mapper and one table of levels (ADR 0048).

The answers are recordings of the three real feeds. The cases they do not
show are made from one of Minnesota's records.
"""

import collections
import copy
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.graph import facts
from agents.sources import recorder
from agents.sources.answer import Answer
from agents.sources.mappers import MAPPERS
from agents.sources.outlines import Outlines
from agents.sources.reached import NotUnderstood
from agents.sources.registry import Registry
from support import WEEK, ask, box, transport

STATES = ("mn", "wa", "wi")
EVERYWHERE = box(-125, 42, -86, 50)
wzdx = MAPPERS["wzdx"]

CLOSED: dict[str, Any] = {
    "core_details": {
        "event_type": "work-zone",
        "road_names": ["MN 243"],
        "direction": "northbound",
        "description": "Closed, Construction Work, Bridge Is Closed",
        "update_date": "2026-11-05T14:37:18.710Z",
    },
    "start_date": "2026-11-16T12:00:00Z",
    "end_date": "2027-11-11T13:00:00Z",
    "vehicle_impact": "all-lanes-closed",
}
LINE = {"type": "LineString", "coordinates": [[-92.73, 45.32], [-92.71, 45.321]]}


def record(**changes: Any) -> dict[str, Any]:
    """The closed road, with some fields changed. One of the core details is
    changed by its own name."""
    made = copy.deepcopy(CLOSED)
    for name, value in changes.items():
        (made["core_details"] if name in made["core_details"] else made)[name] = value
    return made


@pytest.fixture(scope="module")
def answers(registry: Registry, recordings: Path) -> dict[str, Answer]:
    held = recorder.replay(recorder.load_all(recordings))
    return {state: ask(registry[f"us-{state}-work-zones"], held, EVERYWHERE, WEEK) for state in STATES}


# ---- The recorded feeds --------------------------------------------------


def test_each_feed_gives_the_levels_counted_when_it_was_recorded(answers: dict[str, Answer]) -> None:
    counted = {
        state: collections.Counter((one["kind"], one["severity"]) for one in answer.findings)
        for state, answer in answers.items()
    }
    assert counted == {
        "mn": {("closure", "Severe"): 19, ("incident", "Moderate"): 38, ("incident", "Minor"): 10},
        "wa": {("incident", "Moderate"): 379},
        "wi": {("closure", "Severe"): 45, ("incident", "Moderate"): 82, ("incident", "Minor"): 1802},
    }
    assert {state: len(answer.left_out) for state, answer in answers.items()} == {"mn": 20, "wa": 0, "wi": 97}


def test_a_work_zone_whose_impact_is_not_given_says_so(answers: dict[str, Answer]) -> None:
    for state in ("mn", "wa"):
        for one in answers[state].findings:
            says = one["headline"].endswith("(impact on traffic not stated)")
            assert says == (one["severity"] == "Moderate"), one["headline"]


def test_every_detour_left_out_belongs_to_a_work_zone_that_is_not(recordings: Path) -> None:
    """A detour is left out because the closure it goes round is in the same
    feed. Were one to come alone, a closure would be lost."""
    for state in ("mn", "wi"):
        body = json.loads((recordings / f"us-{state}-work-zones" / "every-work-zone.body").read_bytes())
        kinds = {one["id"]: one["properties"]["core_details"]["event_type"] for one in body["features"]}
        for one in body["features"]:
            core = one["properties"]["core_details"]
            if core["event_type"] != "detour":
                continue
            named = core.get("relationship", {}).get("parents", [])
            named = named + [other["id"] for other in core.get("related_road_events", [])]
            assert any(kinds.get(other) == "work-zone" for other in named), one["id"]


def test_no_recording_names_a_person(recordings: Path) -> None:
    """Minnesota's feed names the person who answers for it, and this
    repository is public. The name and the address were blanked."""
    for state in STATES:
        text = (recordings / f"us-{state}-work-zones" / "every-work-zone.body").read_text(encoding="utf-8")
        assert "@" not in text
        body = json.loads(text)
        about = body.get("feed_info") or body["road_event_feed_info"]
        assert not any(one.get("contact_name") for one in (about, *about["data_sources"]))


def test_the_three_entries_read_the_format_the_same_way(registry: Registry) -> None:
    first, *others = (registry[f"us-{state}-work-zones"].mapping for state in STATES)
    assert all(other == first for other in others)


def test_every_impact_has_both_a_kind_and_a_level(registry: Registry) -> None:
    mapping = registry["us-mn-work-zones"].mapping
    assert mapping is not None
    assert mapping.kind.table is not None and mapping.severity.table is not None and mapping.leave_out is not None
    assert set(mapping.kind.table) == set(mapping.severity.table)
    assert not mapping.leave_out.values & set(mapping.severity.table)


# ---- One record ----------------------------------------------------------


def test_a_closed_road_is_laid_out_with_its_road_its_way_and_its_times() -> None:
    assert wzdx(CLOSED, LINE) == (
        {
            "impact": "all-lanes-closed",
            "headline": "MN 243 northbound: Closed, Construction Work, Bridge Is Closed",
            "road": "MN 243",
            "updated": "2026-11-05T14:37:18.710Z",
            "start": "2026-11-16T12:00:00Z",
            "end": "2027-11-11T13:00:00Z",
        },
        LINE,
    )


@pytest.mark.parametrize(
    ("changes", "impact"),
    [
        pytest.param({"vehicle_impact": "unknown"}, "unknown", id="given as unknown"),
        pytest.param({"vehicle_impact": None}, "unknown", id="not given"),
        pytest.param({"description": "Ramp Full Closure on I-41 NB"}, "ramp-closed", id="a ramp"),
        pytest.param({"description": "Entrance Ramp Closed"}, "all-lanes-closed", id="a ramp named later is not read"),
        pytest.param(
            {"description": "Ramp Left Lane Closed on I-41 NB", "vehicle_impact": "some-lanes-closed"},
            "some-lanes-closed",
            id="a ramp that is open",
        ),
        pytest.param({"event_type": "detour"}, "detour", id="a way round"),
        pytest.param({"event_status": "active"}, "all-lanes-closed", id="active"),
        pytest.param({"event_status": "cancelled"}, "cancelled", id="cancelled"),
        pytest.param({"event_status": "completed"}, "completed", id="completed"),
    ],
)
def test_what_an_event_does_to_traffic_is_one_value(changes: dict[str, Any], impact: str) -> None:
    assert wzdx(record(**changes), LINE)[0]["impact"] == impact


@pytest.mark.parametrize(
    ("changes", "headline"),
    [
        pytest.param({"road_names": ["090"], "description": "Paving"}, "Route 90 northbound: Paving", id="a number"),
        pytest.param(
            {"road_names": ["I-41 NB"], "description": "Lane Closed on I-41 NB"},
            "Lane Closed on I-41 NB",
            id="the words name the road",
        ),
        pytest.param({"road_names": ["Unknown", ""], "description": "Paving"}, "Paving", id="no road"),
        pytest.param({"direction": "unknown", "description": "Paving"}, "MN 243: Paving", id="no direction"),
        pytest.param({"description": None}, "MN 243 northbound: Road work", id="no words"),
        pytest.param({"description": " Paving\n  north "}, "MN 243 northbound: Paving north", id="lines"),
        pytest.param(
            {"vehicle_impact": "unknown", "description": "Paving"},
            "MN 243 northbound: Paving (impact on traffic not stated)",
            id="no impact",
        ),
    ],
)
def test_the_headline_names_the_road_once(changes: dict[str, Any], headline: str) -> None:
    assert wzdx(record(**changes), LINE)[0]["headline"] == headline


def test_an_event_given_as_its_ends_is_the_line_between_them_and_one_point_is_a_point() -> None:
    ends = [[-92.73, 45.32], [-92.71, 45.321]]
    assert wzdx(CLOSED, {"type": "MultiPoint", "coordinates": ends})[1] == LINE
    assert wzdx(CLOSED, {"type": "MultiPoint", "coordinates": ends[:1]})[1] == {"type": "Point", "coordinates": ends[0]}


def test_an_event_that_is_neither_kind_is_not_understood() -> None:
    with pytest.raises(NotUnderstood, match="neither a work zone nor a detour: 'restriction'"):
        wzdx(record(event_type="restriction"), LINE)


def test_an_impact_the_format_does_not_list_fails_the_whole_answer(registry: Registry) -> None:
    feature = {"type": "Feature", "properties": record(vehicle_impact="road-gone"), "geometry": LINE}
    body = {"type": "FeatureCollection", "features": [feature]}
    answer = ask(registry["us-mn-work-zones"], transport(lambda _: httpx.Response(200, json=body)), EVERYWHERE, WEEK)
    assert not answer.reached
    assert answer.problem is not None and "impact is a kind the entry has no row for" in answer.problem


# ---- Where a state's feed speaks -----------------------------------------


@pytest.mark.parametrize(
    ("envelope", "states", "inside"),
    [
        pytest.param(box(-93.6, 44.8, -93.0, 45.2), ("US-MN",), True, id="inside"),
        pytest.param(box(-93.6, 44.8, -93.0, 45.2), ("US-WI",), False, id="the next state"),
        pytest.param(box(-92.4, 46.6, -91.9, 46.9), ("US-MN",), False, id="across a state's border"),
        pytest.param(box(-92.4, 46.6, -91.9, 46.9), ("US-MN", "US-WI"), True, id="both states"),
        pytest.param(box(-93.6, 48.4, -93.2, 48.8), ("US-MN",), False, id="across the border with Canada"),
        pytest.param(box(-106.5, 39.0, -106.2, 39.3), ("US-MN", "US-WA", "US-WI"), False, id="Colorado"),
        pytest.param(box(-40, 30, -39, 31), ("US-MN",), False, id="at sea"),
        pytest.param(box(-99.3, 19.2, -99.0, 19.6), ("US-MN",), False, id="Mexico"),
    ],
)
def test_a_states_feed_covers_a_plan_only_when_the_state_holds_all_of_it(
    outlines: Outlines, envelope: dict[str, Any], states: tuple[str, ...], inside: bool
) -> None:
    assert outlines.within_states(envelope, states) is inside


def test_the_ledger_counts_what_was_left_out() -> None:
    report = {"covered": True, "reached": True, "reported": "findings", "outside": 3, "left_out": 2, "findings": []}
    assert facts.ledger_facts(report) == {
        "covered": True,
        "reached": True,
        "reported": "findings",
        "outside": 3,
        "left_out": 2,
    }
