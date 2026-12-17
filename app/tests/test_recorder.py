"""test_recorder.py: a recording is kept exactly, holds nothing private, and
answers only the request it recorded.

The last tests read the recordings as committed: each must belong to a
source whose licence allows it to be passed on (ADR 0021), and must be the
answer to a request its entry would make.
"""

import datetime
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest

from agents.sources import recorder
from agents.sources.client import Client
from agents.sources.outlines import ZONE_KINDS, Outlines
from agents.sources.reached import NotReached
from agents.sources.recorder import NotingClient, Recording
from agents.sources.registry import Registry, Source
from support import START, WEEK, FakeTime, box, run

ADDRESS = "https://earthquake.usgs.gov/fdsnws/event/1/query"
DULUTH = box(-92.2, 46.8, -92.1, 46.9)
# Bytes an editor or a JSON library would change: a byte order mark, Windows
# line ends, spacing, a character outside ASCII and no final line end.
BODY = b'\xef\xbb\xbf{"type":  "FeatureCollection",\r\n "features": [], "note": "caf\xc3\xa9"}'


def recording(name: str = "empty", **parameters: str) -> Recording:
    return Recording(
        source="us-usgs-earthquakes",
        name=name,
        address=ADDRESS,
        parameters=parameters or {"format": "geojson", "starttime": "2026-12-04T00:00:00Z"},
        status=200,
        content_type="application/json; charset=utf-8",
        recorded=START,
        body=BODY,
    )


def get(transport: httpx.MockTransport, address: str, **parameters: str) -> httpx.Response:
    with httpx.Client(transport=transport) as client:
        return client.get(address, params=parameters)


# Kept exactly.


def test_a_recording_is_read_back_as_it_was_written(tmp_path: Path) -> None:
    recorder.write(tmp_path, recording())
    assert recorder.load(tmp_path, "us-usgs-earthquakes", "empty") == recording()


def test_the_body_is_kept_byte_for_byte_in_a_file_of_its_own(tmp_path: Path) -> None:
    recorder.write(tmp_path, recording())
    assert sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*") if path.is_file()) == [
        "us-usgs-earthquakes/empty.body",
        "us-usgs-earthquakes/empty.meta.json",
    ]
    assert (tmp_path / "us-usgs-earthquakes" / "empty.body").read_bytes() == BODY


def test_what_is_kept_beside_the_body_is_five_things_and_no_header(tmp_path: Path) -> None:
    recorder.write(tmp_path, recording())
    meta = json.loads((tmp_path / "us-usgs-earthquakes" / "empty.meta.json").read_text(encoding="utf-8"))
    assert meta == {
        "address": ADDRESS,
        "parameters": {"format": "geojson", "starttime": "2026-12-04T00:00:00Z"},
        "status": 200,
        "content_type": "application/json; charset=utf-8",
        "recorded": "2026-12-11T12:00:00Z",
    }


def test_every_recording_under_a_directory_is_loaded_in_order(tmp_path: Path) -> None:
    for name in ("quiet", "busy"):
        recorder.write(tmp_path, recording(name))
    (tmp_path / "README.md").write_text("not a recording\n", encoding="utf-8")
    assert [held.name for held in recorder.load_all(tmp_path)] == ["busy", "quiet"]


def test_a_directory_with_no_recording_loads_none(tmp_path: Path) -> None:
    assert recorder.load_all(tmp_path) == ()


# Played back.


def test_a_recording_answers_the_request_it_recorded(tmp_path: Path) -> None:
    response = get(recorder.replay([recording()]), ADDRESS, starttime="2026-12-04T00:00:00Z", format="geojson")
    assert response.status_code == 200
    assert response.content == BODY
    assert response.headers["content-type"] == "application/json; charset=utf-8"


@pytest.mark.parametrize(
    ("address", "parameters"),
    [
        pytest.param(ADDRESS, {"format": "geojson"}, id="a parameter missing"),
        pytest.param(
            ADDRESS, {"format": "geojson", "starttime": "2026-12-04T00:00:00Z", "limit": "5"}, id="a parameter more"
        ),
        pytest.param(ADDRESS, {"format": "geojson", "starttime": "2026-12-05T00:00:00Z"}, id="another value"),
        pytest.param(
            "https://earthquake.usgs.gov/fdsnws/event/1/count",
            {"format": "geojson", "starttime": "2026-12-04T00:00:00Z"},
            id="another address",
        ),
    ],
)
def test_a_request_no_recording_answers_is_a_fault_in_the_test(address: str, parameters: dict[str, str]) -> None:
    with pytest.raises(LookupError, match="no recording answers"):
        get(recorder.replay([recording()]), address, **parameters)


def test_each_request_gets_its_own_recording() -> None:
    first = recording("first", format="geojson", starttime="2026-12-04T00:00:00Z")
    second = Recording(
        source=first.source,
        name="second",
        address=ADDRESS,
        parameters={"format": "geojson", "starttime": "2026-11-27T00:00:00Z"},
        status=200,
        content_type="application/json",
        recorded=START,
        body=b'{"type": "FeatureCollection", "features": [{}]}',
    )
    transport = recorder.replay([first, second])
    assert get(transport, ADDRESS, **first.parameters).content == BODY
    assert get(transport, ADDRESS, **second.parameters).content == second.body


# Recorded.


def record(source: Source, transport: httpx.MockTransport) -> Recording:
    time = FakeTime()

    async def work() -> Recording:
        async with Client("ops@gonogo.example", transport=transport, clock=time.clock, sleep=time.sleep) as client:
            return await recorder.record(source, "empty", client, ADDRESS, {"format": "geojson"})

    return run(work())


def test_recording_asks_once_and_keeps_the_answer_and_not_the_request(registry: Registry, tmp_path: Path) -> None:
    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(200, content=BODY, headers={"content-type": "application/json"})

    made = record(registry["us-usgs-earthquakes"], httpx.MockTransport(answer))
    assert len(asked) == 1
    assert asked[0].headers["user-agent"] == "gonogo (ops@gonogo.example)"
    assert made == Recording(
        source="us-usgs-earthquakes",
        name="empty",
        address=ADDRESS,
        parameters={"format": "geojson"},
        status=200,
        content_type="application/json",
        recorded=START,
        body=BODY,
    )
    recorder.write(tmp_path, made)
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert b"ops@gonogo.example" not in path.read_bytes(), path.name


def test_a_source_whose_results_may_not_be_passed_on_is_not_recorded(registry: Registry) -> None:
    kept_to_itself = [
        source
        for source in registry.asked()
        if source.access is not None
        and (source.licence is None or source.licence.reading is None or not source.licence.reading.redistribute)
    ]
    assert kept_to_itself, "every asked source allows redistribution, so this refusal is untested"

    def never(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"asked {request.url}")

    for source in kept_to_itself:
        with pytest.raises(PermissionError, match="does not allow a recording to be committed"):
            record(source, httpx.MockTransport(never))


def record_answer(source: Source, transport: httpx.MockTransport, outlines: Outlines) -> tuple[Recording, ...]:
    time = FakeTime()

    async def work() -> tuple[Recording, ...]:
        client = NotingClient("ops@gonogo.example", transport=transport, clock=time.clock, sleep=time.sleep)
        async with client:
            _, kept = await recorder.record_answer(source, "case", client, DULUTH, WEEK, outlines)
        return kept

    return run(work())


def test_every_response_an_answer_takes_is_recorded_in_order(registry: Registry, outlines: Outlines) -> None:
    """A forecast is two: what the service says of the point, and the forecast."""
    forecast = "https://api.weather.gov/gridpoints/DLH/89,72/forecast"
    period = {
        "shortForecast": "Sunny",
        "icon": "https://api.weather.gov/icons/land/day/skc",
        "isDaytime": True,
        "startTime": "2026-12-05T06:00:00-06:00",
        "endTime": "2026-12-05T18:00:00-06:00",
    }

    def answer(request: httpx.Request) -> httpx.Response:
        about = {"forecast": forecast} if "/points/" in request.url.path else {"periods": [period]}
        return httpx.Response(200, json={"type": "Feature", "properties": about})

    first, second = record_answer(registry["us-nws-forecast"], httpx.MockTransport(answer), outlines)
    assert (first.name, second.name) == ("case-1", "case-2")
    assert first.address.startswith("https://api.weather.gov/points/")
    assert second.address == forecast


def test_an_answer_that_cannot_be_read_is_not_recorded(registry: Registry, outlines: Outlines) -> None:
    broken = httpx.MockTransport(lambda request: httpx.Response(200, content=b"<html>"))
    with pytest.raises(NotReached, match="us-nws-forecast: NotUnderstood: the body is not JSON"):
        record_answer(registry["us-nws-forecast"], broken, outlines)


def test_an_answer_that_may_not_be_passed_on_is_refused_before_it_is_asked_for(
    registry: Registry, outlines: Outlines
) -> None:
    def never(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"asked {request.url}")

    with pytest.raises(PermissionError, match="does not allow a recording"):
        record_answer(registry["gdacs-alerts"], httpx.MockTransport(never), outlines)


# The recordings as committed.


def test_every_committed_recording_may_be_committed(registry: Registry, recordings: Path) -> None:
    held = recorder.load_all(recordings)
    assert held, "there is no recording"
    for one in held:
        source = registry[one.source]
        assert source.licence is not None, one.source
        assert source.licence.reading is not None, one.source
        assert source.licence.reading.redistribute, f"{one.source}: its licence does not allow a recording here"


def test_every_committed_recording_answers_a_request_its_entry_would_make(
    registry: Registry, recordings: Path, outlines: Outlines
) -> None:
    for one in recorder.load_all(recordings):
        access = registry[one.source].access
        assert access is not None, one.source
        assert access.query is not None, one.source
        addresses: tuple[str, ...] = access.addresses
        if access.query.countries is not None:
            # Asked by country: the address, then the source's name for one.
            addresses = tuple(f"{access.addresses[0]}/{name}" for name in outlines.names(access.query.countries))
        if access.query.zones is not None and one.address.startswith(f"{access.query.zones.address}/"):
            # The outline of a zone that is not kept is asked for with nothing more (ADR 0043).
            assert one.address.removeprefix(f"{access.query.zones.address}/").partition("/")[0] in ZONE_KINDS
            assert one.parameters == {}
            assert urlsplit(one.address).hostname in access.hosts
            assert one.status == 200
            continue
        if access.query.follow is not None:
            # Asked at points: the address and the point, and then where that led (ADR 0047).
            assert re.fullmatch(
                r"https://api\.weather\.gov/(points/-?[0-9.]+,-?[0-9.]+|gridpoints/[A-Z]{3}/\d+,\d+/forecast)",
                one.address,
            )
            assert one.parameters == {}
            addresses = (one.address,)
        if access.adapter == "arcgis":
            addresses = tuple(f"{address}/query" for address in access.addresses)
        assert one.address in addresses, f"{one.source}/{one.name}"
        assert urlsplit(one.address).hostname in access.hosts
        assert one.status == 200
        for name, value in access.query.fixed.items():
            assert one.parameters.get(name) == value, f"{one.source}/{one.name}: {name}"
        assert one.recorded <= datetime.datetime.now(tz=datetime.UTC)


def test_a_recording_is_two_files_and_the_directory_holds_nothing_else(recordings: Path) -> None:
    files = sorted(path.relative_to(recordings).as_posix() for path in recordings.rglob("*") if path.is_file())
    expected = sorted(
        f"{one.source}/{one.name}{ending}"
        for one in recorder.load_all(recordings)
        for ending in (".body", ".meta.json")
    )
    assert files == expected


def test_no_committed_recording_holds_a_header_or_a_key(recordings: Path) -> None:
    """ADR 0022. The meta file has five keys and no other; the contact and a
    key travel in headers and parameters the entry names, so none is here."""
    for path in sorted(recordings.glob("*/*.meta.json")):
        meta = json.loads(path.read_text(encoding="utf-8"))
        assert set(meta) == {"address", "parameters", "status", "content_type", "recorded"}, path.name
        assert not {name.lower() for name in meta["parameters"]} & {"api_key", "apikey", "key", "token"}, path.name
