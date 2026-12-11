"""test_geojson.py: the geojson adapter, and the USGS earthquakes end to end.

End to end means: the committed entry builds the request, a recording of the
real source answers it, and what comes out is checked against the finding
schema's candidate. No test calls the source (ADR 0022).

The second half breaks the answer one way at a time. Each break must leave
the source not reached, and never "nothing found".
"""

import collections
import dataclasses
import datetime
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.sources import recorder
from agents.sources.adapters import geojson
from agents.sources.adapters.geojson import GeoJSON
from agents.sources.answer import Answer
from agents.sources.client import Client
from agents.sources.fetch import Fetcher
from agents.sources.question import Window
from agents.sources.registry import Registry, Source
from agents.sources.stores import MemoryCache, MemoryEvidence
from support import START, Checker, FakeTime, run

CANDIDATE = "urn:gonogo:schema:finding:v1#/$defs/candidate"
SOUTHERN_CALIFORNIA: dict[str, Any] = {
    "type": "Polygon",
    "coordinates": [[[-121, 32], [-114, 32], [-114, 37], [-121, 37], [-121, 32]]],
}
FLORIDA: dict[str, Any] = {
    "type": "Polygon",
    "coordinates": [[[-83, 27], [-80, 27], [-80, 29], [-83, 29], [-83, 27]]],
}
TWO_WEEKS = Window(
    start=datetime.datetime(2026, 11, 27, tzinfo=datetime.UTC), end=datetime.datetime(2026, 12, 11, tzinfo=datetime.UTC)
)
ONE_WEEK = Window(
    start=datetime.datetime(2026, 12, 4, tzinfo=datetime.UTC), end=datetime.datetime(2026, 12, 11, tzinfo=datetime.UTC)
)


@pytest.fixture
def quakes(registry: Registry) -> Source:
    return registry["us-usgs-earthquakes"]


def ask(
    source: Source,
    transport: httpx.AsyncBaseTransport,
    envelope: dict[str, Any] = SOUTHERN_CALIFORNIA,
    window: Window = TWO_WEEKS,
) -> Answer:
    time = FakeTime()

    async def work() -> Answer:
        async with Client("ops@gonogo.example", transport=transport, clock=time.clock, sleep=time.sleep) as client:
            fetcher = Fetcher(
                client,
                MemoryCache(),
                MemoryEvidence("s3://gonogo-evidence-test"),
                clock=time.clock,
                sleep=time.sleep,
            )
            return await GeoJSON(fetcher).ask(source, envelope, window)

    return run(work())


# The request.


def test_the_request_is_built_from_the_entry(quakes: Source) -> None:
    assert geojson.request(quakes, SOUTHERN_CALIFORNIA, TWO_WEEKS) == (
        "https://earthquake.usgs.gov/fdsnws/event/1/query",
        {
            "format": "geojson",
            "eventtype": "earthquake",
            "minmagnitude": "2.5",
            "orderby": "time-asc",
            "minlongitude": "-121",
            "minlatitude": "32",
            "maxlongitude": "-114",
            "maxlatitude": "37",
            "starttime": "2026-11-27T00:00:00Z",
            "endtime": "2026-12-11T00:00:00Z",
        },
    )


def test_the_box_is_the_one_around_the_envelope_to_six_places(quakes: Source) -> None:
    line = {"type": "LineString", "coordinates": [[-105.12345678, 39.5], [-104.0, 40.25000004]]}
    _, parameters = geojson.request(quakes, line, ONE_WEEK)
    assert [parameters[name] for name in ("minlongitude", "minlatitude", "maxlongitude", "maxlatitude")] == [
        "-105.123457",
        "39.5",
        "-104",
        "40.25",
    ]


def test_a_source_asked_about_no_area_is_sent_no_box(quakes: Source) -> None:
    assert quakes.access is not None
    assert quakes.access.query is not None
    whole_feed = dataclasses.replace(
        quakes,
        access=dataclasses.replace(
            quakes.access, area="none", query=dataclasses.replace(quakes.access.query, box=None)
        ),
    )
    _, parameters = geojson.request(whole_feed, SOUTHERN_CALIFORNIA, ONE_WEEK)
    assert set(parameters) == {"format", "eventtype", "minmagnitude", "orderby", "starttime", "endtime"}


def change(quakes: Source, **access: Any) -> Source:
    assert quakes.access is not None
    return dataclasses.replace(quakes, access=dataclasses.replace(quakes.access, **access))


@pytest.mark.parametrize(
    ("spoil", "problem"),
    [
        pytest.param(
            lambda q: dataclasses.replace(q, access=None), "not a source the geojson adapter reads", id="no access"
        ),
        pytest.param(lambda q: change(q, query=None), "not a source the geojson adapter reads", id="no parameters"),
        pytest.param(
            lambda q: change(q, adapter="arcgis"), "not a source the geojson adapter reads", id="another adapter"
        ),
        pytest.param(
            lambda q: change(q, area="states"), "is asked by states; the geojson adapter cannot yet", id="by states"
        ),
        pytest.param(
            lambda q: change(q, area="point"), "is asked by point; the geojson adapter cannot yet", id="by point"
        ),
        pytest.param(
            lambda q: change(q, addresses=(*q.access.addresses, "https://earthquake.usgs.gov/other")),
            "has 2 addresses; the geojson adapter asks one",
            id="two addresses",
        ),
    ],
)
def test_an_entry_the_adapter_cannot_ask_is_refused_before_anything_is_sent(
    quakes: Source, spoil: Callable[[Source], Source], problem: str
) -> None:
    def never(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"asked {request.url}")

    with pytest.raises(ValueError, match=problem):
        ask(spoil(quakes), httpx.MockTransport(never))


def test_an_envelope_across_the_180th_meridian_is_refused_not_asked_wrongly(quakes: Source) -> None:
    aleutians = {"type": "LineString", "coordinates": [[179.5, 52.0], [-179.5, 52.0]]}
    with pytest.raises(ValueError, match="180th meridian"):
        geojson.request(quakes, aleutians, ONE_WEEK)


# The USGS earthquakes, end to end, from recordings.


@pytest.fixture(scope="module")
def answered(registry: Registry, recordings: Path) -> Answer:
    """The answer to the recorded question: two weeks in southern California."""
    return ask(registry["us-usgs-earthquakes"], recorder.replay(recorder.load_all(recordings)))


def test_every_record_becomes_a_candidate_the_schema_accepts(answered: Answer, checker: Checker) -> None:
    assert answered.reached
    assert not answered.nothing
    assert answered.problem is None
    assert len(answered.findings) == 51
    for finding in answered.findings:
        assert checker.problems(CANDIDATE, finding) == [], finding["id"]


def test_the_levels_are_the_ones_the_entrys_tables_give(answered: Answer) -> None:
    severity = collections.Counter(finding["severity"] for finding in answered.findings)
    certainty = collections.Counter(finding["certainty"] for finding in answered.findings)
    assert severity == {"Minor": 50, "Moderate": 1}
    assert certainty == {"Observed": 50, "Likely": 1}
    assert {finding["urgency"] for finding in answered.findings} == {"Past"}
    assert {finding["response"] for finding in answered.findings} == {"None"}
    assert answered.unknown == ()


def test_one_finding_read_whole(answered: Answer, recordings: Path) -> None:
    body = (recordings / "us-usgs-earthquakes" / "quakes.body").read_bytes()
    digest = hashlib.sha256(body).hexdigest()
    record = max(json.loads(body)["features"], key=lambda feature: feature["properties"]["mag"])
    properties = record["properties"]
    (strongest,) = [finding for finding in answered.findings if finding["severity"] == "Moderate"]

    def written(milliseconds: int) -> str:
        moment = datetime.datetime.fromtimestamp(milliseconds // 1000, tz=datetime.UTC)
        return moment.strftime("%Y-%m-%dT%H:%M:%SZ")

    assert properties["mag"] == 5.01
    assert strongest == {
        "id": strongest["id"],
        "source": {"id": "us-usgs-earthquakes", "tier": 1},
        "kind": "incident",
        "domain": "hazards",
        "category": "Geo",
        "severity": "Moderate",
        "urgency": "Past",
        "certainty": "Observed",
        "response": "None",
        "area": {
            "name": properties["place"],
            "geometry": {"type": "Point", "coordinates": record["geometry"]["coordinates"][:2]},
        },
        "issued": written(properties["updated"]),
        "effective": written(properties["time"]),
        "fetched": "2026-12-11T12:00:00Z",
        "headline": properties["title"],
        "link": properties["url"],
        "evidence": {
            "sha256": digest,
            "location": f"s3://gonogo-evidence-test/us-usgs-earthquakes/{digest}.json",
        },
        "method": "mapped",
    }
    assert len(record["geometry"]["coordinates"]) == 3, "the recording no longer has a depth to leave off"


def test_each_finding_has_an_id_of_its_own_in_the_order_of_the_answer(answered: Answer) -> None:
    assert [finding["id"] for finding in answered.findings] == [f"us-usgs-earthquakes-{n}" for n in range(1, 52)]


def test_the_answer_carries_when_it_was_retrieved(answered: Answer) -> None:
    assert answered.fetched == START


def test_an_answer_with_no_features_is_the_source_saying_there_is_nothing(quakes: Source, recordings: Path) -> None:
    answer = ask(quakes, recorder.replay(recorder.load_all(recordings)), FLORIDA, ONE_WEEK)
    assert answer == Answer(
        source="us-usgs-earthquakes", reached=True, fetched=START, findings=(), nothing=True, unknown=(), problem=None
    )


def test_every_value_in_every_recording_has_a_row(registry: Registry, recordings: Path) -> None:
    """ADR 0022 requires it. A value with no row would be Unknown in a
    briefing, and here it fails, naming the value."""
    held = recorder.load_all(recordings)
    assert held, "there is no recording"
    for recording in held:
        source = registry[recording.source]
        assert source.mapping is not None, f"{source.id} has a recording and no mapping"
        answer = ask(source, recorder.replay([recording]), *question_of(recording))
        assert answer.reached, f"{recording.source}/{recording.name}: {answer.problem}"
        assert answer.unknown == (), f"{recording.source}/{recording.name}"


def question_of(recording: recorder.Recording) -> tuple[dict[str, Any], Window]:
    """The envelope and the window a recording of the earthquakes was asked
    with, read back from its parameters."""
    asked = recording.parameters
    west, south = float(asked["minlongitude"]), float(asked["minlatitude"])
    east, north = float(asked["maxlongitude"]), float(asked["maxlatitude"])
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]

    def time(text: str) -> datetime.datetime:
        return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC)

    return {"type": "Polygon", "coordinates": [ring]}, Window(
        start=time(asked["starttime"]), end=time(asked["endtime"])
    )


# What is not an answer. Each case is the recorded answer, or one feature of
# it, with one thing wrong.


def one_feature(recordings: Path) -> dict[str, Any]:
    body = json.loads((recordings / "us-usgs-earthquakes" / "quakes.body").read_bytes())
    feature: dict[str, Any] = body["features"][0]
    return feature


def answering(body: bytes | str, status: int = 200) -> httpx.MockTransport:
    content = body if isinstance(body, bytes) else body.encode()
    return httpx.MockTransport(lambda request: httpx.Response(status, content=content))


def collection(*features: Any) -> str:
    return json.dumps({"type": "FeatureCollection", "features": list(features)})


def test_one_good_feature_is_an_answer(quakes: Source, recordings: Path) -> None:
    """The control for the cases below: without the fault, the source is
    reached."""
    answer = ask(quakes, answering(collection(one_feature(recordings))))
    assert answer.reached
    assert len(answer.findings) == 1


@pytest.mark.parametrize(
    ("body", "status", "problem"),
    [
        pytest.param("Error 400: Bad Request", 400, "NotReached: earthquake.usgs.gov answered 400", id="an error"),
        pytest.param("", 204, "NotReached: earthquake.usgs.gov answered 204", id="no content"),
        pytest.param("<html>Service unavailable</html>", 200, "NotUnderstood: the body is not JSON", id="a page"),
        pytest.param(
            '{"type": "FeatureCollection", "features": [', 200, "NotUnderstood: the body is not JSON", id="cut off"
        ),
        pytest.param(
            '{"error": {"code": 400, "message": "Invalid query"}}',
            200,
            "NotUnderstood: the body is not a FeatureCollection",
            id="a success status with an error in the body",
        ),
        pytest.param("[]", 200, "NotUnderstood: the body is not a FeatureCollection", id="a list"),
        pytest.param(
            '{"type": "FeatureCollection"}',
            200,
            "NotUnderstood: the FeatureCollection has no list of features",
            id="no features",
        ),
        pytest.param(
            '{"type": "FeatureCollection", "features": null}',
            200,
            "NotUnderstood: the FeatureCollection has no list of features",
            id="features of null",
        ),
        pytest.param(
            '{"type": "FeatureCollection", "features": ["a"]}',
            200,
            "NotUnderstood: record 1 is not a feature with properties",
            id="a record that is not a feature",
        ),
    ],
)
def test_what_is_not_an_answer_is_not_reached_and_never_nothing(
    quakes: Source, body: str, status: int, problem: str
) -> None:
    answer = ask(quakes, answering(body, status))
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert answer.fetched is None
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


@pytest.mark.parametrize(
    ("spoil", "problem"),
    [
        pytest.param(lambda f: f.update(geometry=None), "Unresolved: the record has no geometry", id="no geometry"),
        pytest.param(
            lambda f: f.update(geometry={"type": "MultiPoint", "coordinates": [[-117.0, 34.0]]}),
            "Unresolved: the record's geometry is a MultiPoint",
            id="a shape a finding cannot hold",
        ),
        pytest.param(
            lambda f: f["properties"].update(title=None), "NotUnderstood: a record has no title", id="no headline"
        ),
        pytest.param(lambda f: f["properties"].update(url=None), "NotUnderstood: a record has no url", id="no link"),
        pytest.param(
            lambda f: f["properties"].update(time="yesterday"),
            "NotUnderstood: a record's time is not a time",
            id="a bad time",
        ),
        pytest.param(lambda f: f.pop("properties"), "NotUnderstood: record 2 is not a feature", id="no properties"),
    ],
)
def test_one_bad_record_fails_the_whole_answer(
    quakes: Source, recordings: Path, spoil: Callable[[dict[str, Any]], object], problem: str
) -> None:
    """The good record beside it is not returned alone: the answer would look
    whole, and the record left out might be the warning."""
    good, bad = one_feature(recordings), one_feature(recordings)
    spoil(bad)
    answer = ask(quakes, answering(collection(good, bad)))
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


def test_a_level_the_table_cannot_give_is_unknown_and_counted_and_the_answer_stands(
    quakes: Source, recordings: Path, checker: Checker
) -> None:
    deleted, unmeasured = one_feature(recordings), one_feature(recordings)
    deleted["properties"]["status"] = "deleted"
    unmeasured["properties"]["mag"] = None
    answer = ask(quakes, answering(collection(deleted, unmeasured)))
    assert answer.reached
    assert [(finding["severity"], finding["certainty"]) for finding in answer.findings] == [
        ("Minor", "Unknown"),
        ("Unknown", "Observed"),
    ]
    assert answer.unknown == ("certainty: status='deleted'", "severity: mag=None")
    for finding in answer.findings:
        assert checker.problems(CANDIDATE, finding) == []


def test_a_redirect_to_another_host_leaves_the_source_not_reached(quakes: Source) -> None:
    moved = httpx.Response(302, headers={"location": "https://mirror.example/fdsnws/event/1/query"})
    answer = ask(quakes, httpx.MockTransport(lambda request: moved))
    assert not answer.reached
    assert answer.problem == "NotReached: mirror.example is not a host the entry lists"
