"""test_arcgis.py: the arcgis adapter asks every layer to its last page, or has no answer.

The wildfire source is read here from responses written by hand
(tests/fixtures): its licence does not allow a recording. The second half
serves pages of its own, one fault at a time. A fault on any page of any
layer must leave the source not reached, with no finding from the pages that
did arrive, and never "nothing found".
"""

import collections
import dataclasses
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.sources import recorder
from agents.sources.adapters import arcgis
from agents.sources.answer import Answer
from agents.sources.manners import Manners
from agents.sources.registry import Registry, Source
from support import START, FakeTime, ask, box

COLORADO = box(-108, 37, -104, 40)


@pytest.fixture
def fires(registry: Registry) -> Source:
    return registry["us-nifc-wildfires"]


@pytest.fixture(scope="module")
def answered(registry: Registry, fixtures: Path) -> Answer:
    return ask(registry["us-nifc-wildfires"], recorder.replay(recorder.load_all(fixtures)), COLORADO)


# The request.


def test_the_request_is_the_entrys_parameters_and_the_protocols(fires: Source) -> None:
    assert fires.access is not None
    incidents = fires.access.addresses[0]
    assert arcgis.request(fires, incidents, COLORADO) == (
        f"{incidents}/query",
        {
            "where": "1=1",
            "outFields": "*",
            "orderByFields": "OBJECTID",
            "maxAllowableOffset": "0.001",
            "geometryPrecision": "4",
            "f": "geojson",
            "outSR": "4326",
            "returnGeometry": "true",
            "geometry": "-108,37,-104,40",
            "geometryType": "esriGeometryEnvelope",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "resultOffset": "0",
            "resultRecordCount": "200",
        },
    )


def test_a_later_page_differs_only_in_where_it_starts(fires: Source) -> None:
    assert fires.access is not None
    layer = fires.access.addresses[1]
    _, first = arcgis.request(fires, layer, COLORADO)
    address, later = arcgis.request(fires, layer, COLORADO, 400)
    assert address == f"{layer}/query"
    assert later == {**first, "resultOffset": "400"}


def change(fires: Source, **access: Any) -> Source:
    assert fires.access is not None
    return dataclasses.replace(fires, access=dataclasses.replace(fires.access, **access))


def query(fires: Source, **parts: Any) -> Source:
    assert fires.access is not None
    assert fires.access.query is not None
    return change(fires, query=dataclasses.replace(fires.access.query, **parts))


def fixed(fires: Source, **values: str | None) -> Source:
    assert fires.access is not None
    assert fires.access.query is not None
    kept = {**fires.access.query.fixed, **values}
    return query(fires, fixed={name: value for name, value in kept.items() if value is not None})


@pytest.mark.parametrize(
    ("spoil", "problem"),
    [
        pytest.param(lambda s: fixed(s, orderByFields=None), "must fix orderByFields", id="pages in no fixed order"),
        pytest.param(lambda s: fixed(s, where=None, outFields=None), "must fix where, outFields", id="no where"),
        pytest.param(lambda s: fixed(s, f="json"), "fixes f, which the arcgis adapter sets", id="another format"),
        pytest.param(lambda s: fixed(s, resultOffset="5"), "fixes resultOffset, which the arcgis", id="a fixed page"),
        pytest.param(lambda s: query(s, page_size=None), "does not give the size of a page", id="no page size"),
        pytest.param(
            lambda s: change(s, area="none"), "is asked by none; the arcgis adapter asks by a box", id="no box"
        ),
    ],
)
def test_an_entry_the_adapter_cannot_ask_is_refused_before_anything_is_sent(
    fires: Source, spoil: Callable[[Source], Source], problem: str
) -> None:
    def never(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"asked {request.url}")

    with pytest.raises(ValueError, match=problem):
        ask(spoil(fires), httpx.MockTransport(never), COLORADO)


def test_an_address_that_is_not_the_sources_is_refused(fires: Source) -> None:
    with pytest.raises(ValueError, match="is not an address of us-nifc-wildfires"):
        arcgis.request(fires, "https://services3.arcgis.com/other/FeatureServer/0", COLORADO)


def test_a_source_of_another_pattern_is_refused(fires: Source, registry: Registry) -> None:
    assert fires.access is not None
    with pytest.raises(ValueError, match="is not a source the arcgis adapter reads"):
        arcgis.request(change(fires, adapter="geojson"), fires.access.addresses[0], COLORADO)
    with pytest.raises(ValueError, match="us-usgs-earthquakes is not a source the arcgis adapter reads"):
        arcgis.request(registry["us-usgs-earthquakes"], fires.access.addresses[0], COLORADO)


# The wildfires, end to end, from responses written by hand.


def test_every_page_of_every_layer_is_one_answer_numbered_through(answered: Answer) -> None:
    assert answered.reached
    assert not answered.nothing
    assert [finding["id"] for finding in answered.findings] == [f"us-nifc-wildfires-{n}" for n in range(1, 6)]
    assert [finding["headline"] for finding in answered.findings] == [
        "Example Gulch: wildfire, 7,359 acres, 40% contained",
        "Made Up Mesa Rx: prescribed fire, 30 acres",
        "Invented Ridge: wildfire, 120,500 acres, 96% contained",
        "Example Gulch: wildfire, 7,359 acres, 40% contained",
        "Invented Ridge: wildfire, 420 acres, 96% contained",
    ]


def test_the_levels_are_the_ones_the_entrys_bands_give(answered: Answer) -> None:
    assert [finding["severity"] for finding in answered.findings] == [
        "Severe",
        "Minor",
        "Extreme",
        "Severe",
        "Moderate",
    ]
    assert {(f["urgency"], f["certainty"], f["category"], f["kind"]) for f in answered.findings} == {
        ("Immediate", "Observed", "Fire", "incident")
    }
    assert answered.unknown == ()


def test_a_finding_keeps_the_page_it_came_from_as_its_evidence(answered: Answer, fixtures: Path) -> None:
    pages = collections.Counter(finding["evidence"]["sha256"] for finding in answered.findings)
    assert sorted(pages.values()) == [1, 2, 2]
    assert (
        answered.findings[2]["evidence"]["sha256"] == answered.findings[2]["evidence"]["location"].split("/")[-1][:-5]
    )


def test_a_fire_with_no_page_of_its_own_links_to_the_source(answered: Answer, fires: Source) -> None:
    assert {finding["link"] for finding in answered.findings} == {fires.link}


def test_an_outline_is_kept_as_drawn_in_two_numbers_and_a_place_names_the_area(answered: Answer) -> None:
    point, unnamed, _, outline, parts = answered.findings
    assert point["area"] == {
        "name": "6 Miles W from Sampleton, CO",
        "geometry": {"type": "Point", "coordinates": [-106.4753, 39.1872]},
    }
    assert "name" not in unnamed["area"]
    assert outline["area"]["geometry"]["coordinates"][0][0] == [-106.5, 39.15]
    assert parts["area"]["geometry"]["type"] == "MultiPolygon"
    assert len(parts["area"]["geometry"]["coordinates"]) == 2


def test_the_answer_is_as_old_as_its_oldest_page(answered: Answer) -> None:
    """Three requests, a second apart: the source states no limit."""
    assert answered.fetched == START
    assert [finding["fetched"] for finding in answered.findings] == [
        "2026-12-11T12:00:00Z",
        "2026-12-11T12:00:00Z",
        "2026-12-11T12:00:01Z",
        "2026-12-11T12:00:02Z",
        "2026-12-11T12:00:02Z",
    ]


# What is not an answer. A layer here is served from a list of pages.


def fire(number: int, **properties: Any) -> dict[str, Any]:
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [-106.0 - number / 100, 39.0]},
        "properties": {"IncidentName": f"Fire {number}", "IncidentSize": 50, **properties},
    }


def collection(*features: Any, more: bool = False) -> str:
    body: dict[str, Any] = {"type": "FeatureCollection", "features": list(features)}
    if more:
        body["properties"] = {"exceededTransferLimit": True}
    return json.dumps(body)


EMPTY = collection()


def serving(
    incidents: Sequence[str | int], perimeters: Sequence[str | int], asked: list[str] | None = None
) -> httpx.MockTransport:
    """Each layer answers its requests in turn from its list: a body, or a
    status with no body. A request past the end of a list is a fault."""
    lists = {"Incident_Locations": iter(incidents), "Perimeters": iter(perimeters)}

    def answer(request: httpx.Request) -> httpx.Response:
        layer = next(name for name in lists if name in request.url.path)
        if asked is not None:
            asked.append(f"{layer}@{request.url.params['resultOffset']}")
        page = next(lists[layer])
        return httpx.Response(page) if isinstance(page, int) else httpx.Response(200, content=page.encode())

    return httpx.MockTransport(answer)


def test_each_page_is_asked_for_after_the_records_already_had(fires: Source) -> None:
    asked: list[str] = []
    pages = [collection(fire(1), fire(2), more=True), collection(fire(3), more=True), collection(fire(4))]
    answer = ask(fires, serving(pages, [EMPTY], asked), COLORADO)
    assert asked == ["Incident_Locations@0", "Incident_Locations@2", "Incident_Locations@3", "Perimeters@0"]
    assert len(answer.findings) == 4


def test_two_empty_layers_are_the_source_saying_there_is_nothing(fires: Source) -> None:
    answer = ask(fires, serving([EMPTY], [EMPTY]), COLORADO)
    assert answer.reached
    assert answer.nothing


WRONG_WHERE = '{"error":{"code":400,"message":"","details":["\'where\' parameter is invalid"]}}'


@pytest.mark.parametrize(
    ("incidents", "perimeters", "problem"),
    [
        pytest.param(
            [collection(fire(1))], [500, 500, 500], "NotReached: services3.arcgis.com answered 500", id="one layer down"
        ),
        pytest.param(
            [collection(fire(1), more=True), 404],
            [EMPTY],
            "NotReached: services3.arcgis.com answered 404",
            id="a later page missing",
        ),
        pytest.param(
            [WRONG_WHERE],
            [EMPTY],
            "NotUnderstood: the service answered with an error: 400 'where' parameter is invalid",
            id="an error with status 200",
        ),
        pytest.param(
            [EMPTY],
            ['{"error": "busy"}'],
            "NotUnderstood: the service answered with an error: 'busy'",
            id="an error in the second layer",
        ),
        pytest.param(
            [collection(more=True)],
            [EMPTY],
            "NotUnderstood: the service says there is more and gave no record",
            id="more, and no record",
        ),
        pytest.param(
            [collection(fire(1), more=True), '{"type": "Feature'],
            [EMPTY],
            "NotUnderstood: the body is not JSON",
            id="a later page cut off",
        ),
        pytest.param(
            [collection(fire(1), more=True), collection(fire(2, IncidentName=None))],
            [EMPTY],
            "NotUnderstood: a wildfire record has no name",
            id="a bad record on a later page",
        ),
        pytest.param(
            [collection(fire(1))],
            [collection({**fire(2), "geometry": None})],
            "Unresolved: the record has no geometry",
            id="a record with no place in the second layer",
        ),
        pytest.param(["<html>Sign in</html>"], [EMPTY], "NotUnderstood: the body is not JSON", id="a page of HTML"),
        pytest.param(
            ['{"features": []}'],
            [EMPTY],
            "NotUnderstood: the body is not a FeatureCollection",
            id="the service's own JSON",
        ),
    ],
)
def test_a_fault_on_any_page_leaves_no_answer_and_never_nothing(
    fires: Source, incidents: Sequence[str | int], perimeters: Sequence[str | int], problem: str
) -> None:
    answer = ask(fires, serving(incidents, perimeters), COLORADO)
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert answer.fetched is None
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


def endless(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=collection(fire(int(request.url.params["resultOffset"])), more=True).encode())


def test_a_layer_with_more_pages_than_the_client_reads_is_not_an_answer(fires: Source) -> None:
    asked: list[httpx.Request] = []

    def counted(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return endless(request)

    answer = ask(fires, httpx.MockTransport(counted), COLORADO, manners=Manners(max_pages=3, budget_seconds=600))
    assert len(asked) == 3
    assert not answer.reached
    assert answer.findings == ()
    assert answer.problem == "NotReached: a layer has more than 3 pages; it was not read to its end"


def test_an_answer_that_is_not_whole_within_the_time_budget_is_not_an_answer(fires: Source) -> None:
    """The requests are a second apart. The third would start after the
    budget of a second and a half."""
    time = FakeTime()
    answer = ask(fires, httpx.MockTransport(endless), COLORADO, manners=Manners(budget_seconds=1.5), time=time)
    assert not answer.reached
    assert answer.problem == "NotReached: the answer was not whole within 1.5 seconds"
    assert time.slept == [1.0, 1.0]


def test_a_fire_that_reports_no_size_is_unknown_and_counted_and_the_answer_stands(fires: Source) -> None:
    pages = [collection(fire(1, IncidentSize=None, DiscoveryAcres=0.1), fire(2))]
    answer = ask(fires, serving(pages, [EMPTY]), COLORADO)
    assert answer.reached
    assert [finding["severity"] for finding in answer.findings] == ["Unknown", "Minor"]
    assert answer.unknown == ("severity: acres=None",)
