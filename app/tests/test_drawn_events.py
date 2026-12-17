"""test_drawn_events.py: GDACS, whose list gives points and whose outlines
are answers of their own (ADR 0021).

The events are invented: the licence does not allow a recording. An event
must be placed where its outline is and nowhere else, and an outline that is
missing or wrong must leave the source not reached. Its list answers 204 with
no body when nothing matches, and that is not read as nothing.
"""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.sources import drawn, recorder
from agents.sources.adapters import geojson
from agents.sources.answer import Answer
from agents.sources.manners import Manners
from agents.sources.mappers import gdacs
from agents.sources.reached import NotUnderstood
from agents.sources.registry import Registry, Source, Values
from support import START, WEEK, ask, box

LIST = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"
OUTLINE = "https://www.gdacs.org/gdacsapi/api/polygons/getgeometry"
FLOODED = box(-95.2, 16.9, -95.1, 17.0)
MID_ATLANTIC = box(-40, 30, -39, 31)


@pytest.fixture
def source(registry: Registry) -> Source:
    return registry["gdacs-alerts"]


@pytest.fixture(scope="module")
def by_hand(fixtures: Path) -> httpx.MockTransport:
    return recorder.replay(recorder.load_all(fixtures))


@pytest.fixture(scope="module")
def listed(fixtures: Path) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((fixtures / "gdacs-alerts" / "two-weeks.body").read_bytes())
    return body


@pytest.fixture(scope="module")
def flood(fixtures: Path) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((fixtures / "gdacs-alerts" / "outline-flood.body").read_bytes())
    return body


def refused(answer: Answer, problem: str) -> None:
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


def serving(events: Any, outline: Any) -> tuple[httpx.MockTransport, list[str]]:
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path.rpartition("/")[2])
        return httpx.Response(200, json=events if request.url.path.endswith("SEARCH") else outline)

    return httpx.MockTransport(answer), asked


def test_recent_days_are_asked_about_and_never_the_plans(source: Source) -> None:
    address, parameters = geojson.request(source, FLOODED, WEEK, now=START)
    assert address == LIST
    assert parameters == {
        "alertlevel": "Orange;Red",
        "eventlist": "EQ;TC;FL;VO;DR;WF",
        "fromDate": "2026-11-27",
        "toDate": "2026-12-11",
    }
    with pytest.raises(ValueError, match="needs the time"):
        geojson.request(source, FLOODED, WEEK)


def test_an_event_is_placed_on_its_outline_and_the_rest_are_set_aside(
    source: Source, by_hand: httpx.MockTransport
) -> None:
    answer = ask(source, by_hand, FLOODED)
    assert answer.reached, answer.problem
    assert answer.set_aside == 2
    (finding,) = answer.findings
    assert finding["headline"] == "Flood in Exampleland: Red alert"
    assert (finding["severity"], finding["urgency"], finding["certainty"]) == ("Extreme", "Immediate", "Possible")
    assert (finding["kind"], finding["domain"], finding["response"]) == ("alert", "hazards", "None")
    assert finding["link"] == "https://www.gdacs.org/report.aspx?eventid=9000001&episodeid=3&eventtype=FL"
    assert (finding["effective"], finding["issued"]) == ("2026-11-20T01:00:00Z", "2026-12-09T06:10:00Z")
    assert "expires" not in finding, "the last day with data is not the day it ends"
    assert finding["area"]["name"] == "Exampleland"
    assert len(finding["area"]["geometry"]["coordinates"]) == 2


def test_an_event_far_from_its_middle_is_still_found(source: Source, by_hand: httpx.MockTransport) -> None:
    """The drought's point is at 99 west. This part of it is at 90."""
    answer = ask(source, by_hand, box(-90.1, 15, -90, 15.1))
    assert [finding["headline"] for finding in answer.findings] == ["Drought in Exampleland, Inventia: Orange alert"]
    assert answer.findings[0]["severity"] == "Moderate"


def test_where_a_flood_has_been_is_not_where_it_is(source: Source, by_hand: httpx.MockTransport) -> None:
    """Inside the flood's whole history (Poly_Global), and outside it now."""
    answer = ask(source, by_hand, box(-96.5, 15.5, -96.4, 15.6))
    assert answer.reached, answer.problem
    assert answer.nothing


@pytest.mark.parametrize("place", [box(179.2, -18.2, 179.4, -18), box(-178.8, -18.2, -178.6, -18)])
def test_an_outline_across_the_180th_meridian_is_on_both_sides_of_it(
    source: Source, by_hand: httpx.MockTransport, place: dict[str, Any]
) -> None:
    answer = ask(source, by_hand, place)
    assert answer.reached, answer.problem
    assert [finding["headline"] for finding in answer.findings] == ["Tropical Cyclone EXAMPLE-26: Orange alert"]
    assert answer.findings[0]["urgency"] == "Past"


def test_nothing_near_the_plan_is_nothing_and_the_events_are_counted(
    source: Source, by_hand: httpx.MockTransport
) -> None:
    answer = ask(source, by_hand, MID_ATLANTIC)
    assert answer.reached, answer.problem
    assert (answer.nothing, answer.set_aside) == (True, 3)


def test_an_answer_with_no_body_is_not_nothing(source: Source) -> None:
    empty = httpx.MockTransport(lambda request: httpx.Response(204))
    refused(ask(source, empty, FLOODED), "NotReached: www.gdacs.org answered 204")


def test_more_events_than_may_be_drawn_is_not_reached(source: Source, by_hand: httpx.MockTransport) -> None:
    refused(
        ask(source, by_hand, FLOODED, manners=Manners(max_pages=3)),
        "NotReached: the answer has 3 records to draw; more than 2 are not fetched",
    )


def test_an_outline_that_does_not_arrive_fails_the_whole_answer(source: Source, listed: dict[str, Any]) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("SEARCH"):
            return httpx.Response(200, json=listed)
        return httpx.Response(404 if "DR" in str(request.url) else 200, json={})

    refused(ask(source, httpx.MockTransport(answer), FLOODED), "Not")


@pytest.mark.parametrize(
    "address",
    [
        "https://example.com/gdacsapi/api/polygons/getgeometry?eventid=1",
        "http://www.gdacs.org/gdacsapi/api/polygons/getgeometry?eventid=1",
        "https://www.gdacs.org/gdacsapi/api/polygons/other?eventid=1",
        "https://www.gdacs.org@example.com/gdacsapi/api/polygons/getgeometry",
        "/gdacsapi/api/polygons/getgeometry?eventid=1",
        "https://[",
        None,
    ],
)
def test_an_outline_is_fetched_only_from_the_address_the_entry_names(
    source: Source, listed: dict[str, Any], flood: dict[str, Any], address: str | None
) -> None:
    """The address is in the record, so it is fetched text (ADR 0023)."""
    moved = copy.deepcopy(listed)
    moved["features"][0]["properties"]["url"]["geometry"] = address
    transport, asked = serving(moved, flood)
    refused(ask(source, transport, FLOODED), "NotUnderstood: a record's outline is not where the entry says")
    assert asked == ["SEARCH"]


def test_an_outline_of_another_event_is_refused(source: Source, listed: dict[str, Any], flood: dict[str, Any]) -> None:
    only = {**listed, "features": [listed["features"][0]]}
    transport, _ = serving(only, flood)
    refused(ask(source, transport, FLOODED), "NotUnderstood: the outline asked for eventtype=DR is about 'FL'")


# The outline alone.

Change = Callable[[dict[str, Any]], list[Any]]
GLOBAL = Values(field="Class", values=frozenset({"Poly_Global"}))


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        pytest.param(lambda body: [], "the outline draws no area", id="nothing"),
        pytest.param(lambda body: body["features"][:1], "the outline draws no area", id="a point alone"),
        pytest.param(lambda body: [body["features"][2]], "the outline draws no area", id="only what is left out"),
        pytest.param(lambda body: ["x"], "shape 1 of the outline is not a feature", id="not a feature"),
        pytest.param(
            lambda body: [{**body["features"][1], "geometry": {"type": "Polygon", "coordinates": [[[1, 2]]]}}],
            "shape 1 of the outline cannot be drawn",
            id="a ring of one position",
        ),
        pytest.param(
            lambda body: [{**body["features"][1], "geometry": {"type": "Polygon", "coordinates": [[[1, 2]] * 5]}}],
            "the outline draws no area",
            id="a ring that goes nowhere",
        ),
    ],
)
def test_an_outline_with_no_area_is_not_understood(flood: dict[str, Any], change: Change, problem: str) -> None:
    with pytest.raises(NotUnderstood, match=problem):
        drawn.area(change(flood), GLOBAL, {})


def test_overlapping_shapes_are_one_area() -> None:
    def feature(geometry: dict[str, Any]) -> dict[str, Any]:
        return {"type": "Feature", "properties": {}, "geometry": geometry}

    made = drawn.area([feature(box(0, 0, 2, 2)), feature(box(1, 1, 3, 3)), feature(box(0.5, 0.5, 1, 1))], None, {})
    assert made["type"] == "MultiPolygon"
    assert len(made["coordinates"]) == 1


# The mapper alone.


def test_the_mapper_refuses_an_event_with_no_name(listed: dict[str, Any]) -> None:
    record = {**listed["features"][0]["properties"], "name": " "}
    with pytest.raises(NotUnderstood, match="an event has no name"):
        gdacs(record, None)


def test_an_alert_with_no_colour_has_no_level(source: Source, listed: dict[str, Any], flood: dict[str, Any]) -> None:
    only = copy.deepcopy(listed)
    only["features"] = [listed["features"][1] | {"properties": {**listed["features"][1]["properties"]}}]
    del only["features"][0]["properties"]["alertlevel"]
    transport, _ = serving(only, flood)
    answer = ask(source, transport, FLOODED)
    assert answer.reached, answer.problem
    assert answer.findings[0]["severity"] == "Unknown"
    assert answer.unknown == ("severity: alert=None",)
