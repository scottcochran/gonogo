"""test_plainjson.py: the json adapter, and the river gauges end to end.

The gauges are read from a recording of the real service. The second half
breaks the answer one way at a time: each break must leave the source not
reached, and never "nothing found". A service that answers an error in JSON
is the case that matters most here, because it parses.
"""

import collections
import copy
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.sources import recorder
from agents.sources.adapters import plainjson
from agents.sources.answer import Answer
from agents.sources.registry import Registry, Source
from support import START, WEEK, ask, box

TWIN_CITIES = box(-93.5, 44.7, -92.8, 45.2)


@pytest.fixture
def gauges(registry: Registry) -> Source:
    return registry["us-nws-river-gauges"]


@pytest.fixture(scope="module")
def answered(registry: Registry, recordings: Path) -> Answer:
    return ask(registry["us-nws-river-gauges"], recorder.replay(recorder.load_all(recordings)), TWIN_CITIES)


def test_the_request_is_built_from_the_entry(gauges: Source) -> None:
    assert plainjson.request(gauges, TWIN_CITIES, WEEK) == (
        "https://api.water.noaa.gov/nwps/v1/gauges",
        {"srid": "EPSG_4326", "bbox.xmin": "-93.5", "bbox.ymin": "44.7", "bbox.xmax": "-92.8", "bbox.ymax": "45.2"},
    )


def test_every_gauge_that_can_report_a_flood_is_a_finding_and_the_rest_are_counted(answered: Answer) -> None:
    """Ten of the 19 have no flood stage, so they can tell nothing about a
    flood (ADR 0048). Two should report and have no reading: Unknown."""
    assert answered.reached
    assert not answered.nothing
    assert len(answered.findings) == 9
    assert collections.Counter(finding["severity"] for finding in answered.findings) == {"Unknown": 2, "Minor": 7}
    assert len(answered.left_out) == 10
    assert all(set(record) == {"area", "effective"} for record in answered.left_out)
    # Unknown, and yet not counted as missed: each is a row the entry wrote.
    assert answered.unknown == ()


def test_gauges_that_can_report_no_flood_are_not_the_source_saying_there_is_none(
    gauges: Source, recordings: Path
) -> None:
    gauge = one_gauge(recordings)
    gauge["status"]["observed"]["floodCategory"] = "not_defined"
    answer = ask(gauges, answering({"gauges": [gauge]}), TWIN_CITIES)
    assert answer.reached
    assert answer.findings == ()
    assert len(answer.left_out) == 1
    assert not answer.nothing


def test_one_gauge_read_whole(answered: Answer, recordings: Path) -> None:
    body = (recordings / "us-nws-river-gauges" / "twin-cities.body").read_bytes()
    digest = hashlib.sha256(body).hexdigest()
    assert json.loads(body)["gauges"][0]["lid"] == "AKAM5"
    assert answered.findings[0] == {
        "id": "us-nws-river-gauges-1",
        "source": {"id": "us-nws-river-gauges", "tier": 1},
        "kind": "observation",
        "domain": "hazards",
        "category": "Met",
        "severity": "Minor",
        "urgency": "Immediate",
        "certainty": "Observed",
        "response": "Monitor",
        "area": {
            "name": "Mississippi River at Hwy 169 at Champlin",
            "geometry": {"type": "Point", "coordinates": [-93.3944, 45.1916]},
        },
        "effective": "2026-12-11T14:30:00Z",
        "fetched": "2026-12-11T12:00:00Z",
        "headline": "Mississippi River at Hwy 169 at Champlin: no flooding",
        "link": "https://water.noaa.gov/gauges/AKAM5",
        "evidence": {"sha256": digest, "location": f"s3://gonogo-evidence-test/us-nws-river-gauges/{digest}.json"},
        "method": "mapped",
    }
    assert answered.fetched == START


def test_a_gauge_with_no_time_of_reading_has_no_effective_time(answered: Answer) -> None:
    timed = [finding for finding in answered.findings if "effective" in finding]
    assert 0 < len(timed) < len(answered.findings)


# What is not an answer.


def one_gauge(recordings: Path) -> dict[str, Any]:
    body = json.loads((recordings / "us-nws-river-gauges" / "twin-cities.body").read_bytes())
    gauge: dict[str, Any] = body["gauges"][0]
    return gauge


def answering(body: Any, status: int = 200) -> httpx.MockTransport:
    content = body.encode() if isinstance(body, str) else json.dumps(body).encode()
    return httpx.MockTransport(lambda request: httpx.Response(status, content=content))


def test_one_good_gauge_is_an_answer(gauges: Source, recordings: Path) -> None:
    answer = ask(gauges, answering({"gauges": [one_gauge(recordings)]}), TWIN_CITIES)
    assert answer.reached
    assert len(answer.findings) == 1


WRONG_BOX = {
    "code": 3,
    "message": 'parsing field "xmin": strconv.ParseFloat: parsing "abc": invalid syntax',
    "details": [],
}


@pytest.mark.parametrize(
    ("body", "status", "problem"),
    [
        pytest.param(WRONG_BOX, 400, "NotReached: api.water.noaa.gov answered 400", id="an error"),
        pytest.param(WRONG_BOX, 200, "NotUnderstood: the body has no list named gauges", id="an error with status 200"),
        pytest.param({}, 200, "NotUnderstood: the body has no list named gauges", id="an empty object"),
        pytest.param({"gauges": None}, 200, "NotUnderstood: the body has no list named gauges", id="a list of null"),
        pytest.param({"Gauges": []}, 200, "NotUnderstood: the body has no list named gauges", id="another name"),
        pytest.param([], 200, "NotUnderstood: the body is not an object", id="a bare list"),
        pytest.param({"gauges": ["AKAM5"]}, 200, "NotUnderstood: record 1 is not an object", id="a record of text"),
        pytest.param('{"gauges": [', 200, "NotUnderstood: the body is not JSON", id="cut off"),
        pytest.param("<html>Maintenance</html>", 200, "NotUnderstood: the body is not JSON", id="a page"),
    ],
)
def test_what_is_not_an_answer_is_not_reached_and_never_nothing(
    gauges: Source, body: Any, status: int, problem: str
) -> None:
    answer = ask(gauges, answering(body, status), TWIN_CITIES)
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


@pytest.mark.parametrize(
    ("spoil", "problem"),
    [
        pytest.param(lambda g: g.update(longitude=None), "Unresolved: the record has no geometry", id="no position"),
        pytest.param(
            lambda g: g.update(latitude=145.2), "Unresolved: [-93.3944, 145.2] is not on the globe", id="off it"
        ),
        pytest.param(
            lambda g: g.update(latitude="45N"), "Unresolved: [-93.3944, '45N'] is not a position", id="in words"
        ),
        pytest.param(lambda g: g.update(lid=None), "NotUnderstood: a gauge has no identifier", id="no identifier"),
        pytest.param(lambda g: g.update(name=None), "NotUnderstood: gauge AKAM5 has no name", id="no name"),
        pytest.param(
            lambda g: g["status"]["observed"].update(validTime="this morning"),
            "NotUnderstood: a record's observed is not a time: 'this morning'",
            id="a time in words",
        ),
        pytest.param(
            lambda g: g["status"]["observed"].update(validTime="2026-12-11T14:30:00"),
            "NotUnderstood: a record's observed is not a time: '2026-12-11T14:30:00'",
            id="a time with no zone",
        ),
    ],
)
def test_one_bad_gauge_fails_the_whole_answer(
    gauges: Source, recordings: Path, spoil: Callable[[dict[str, Any]], object], problem: str
) -> None:
    good, bad = one_gauge(recordings), copy.deepcopy(one_gauge(recordings))
    spoil(bad)
    answer = ask(gauges, answering({"gauges": [good, bad]}), TWIN_CITIES)
    assert not answer.reached
    assert answer.findings == ()
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


def test_a_category_with_no_row_is_unknown_and_counted(gauges: Source, recordings: Path) -> None:
    new, silent = copy.deepcopy(one_gauge(recordings)), copy.deepcopy(one_gauge(recordings))
    new["status"]["observed"]["floodCategory"] = "flash"
    del silent["status"]
    answer = ask(gauges, answering({"gauges": [new, silent]}), TWIN_CITIES)
    assert answer.reached
    assert [finding["severity"] for finding in answer.findings] == ["Unknown", "Unknown"]
    assert answer.unknown == ("severity: category='flash'", "severity: category=None")
    assert [finding["headline"].split(": ")[1] for finding in answer.findings] == ["flash", "no reading"]


def test_a_time_in_another_zone_is_written_in_utc(gauges: Source, recordings: Path) -> None:
    gauge = copy.deepcopy(one_gauge(recordings))
    gauge["status"]["observed"]["validTime"] = "2026-12-11T08:30:00-06:00"
    answer = ask(gauges, answering({"gauges": [gauge]}), TWIN_CITIES)
    assert answer.findings[0]["effective"] == "2026-12-11T14:30:00Z"
