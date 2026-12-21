"""test_zones.py: the Weather Service's alerts, asked and placed by zones (ADR 0043).

The alerts are asked about the states and marine areas whose zones the
envelope touches. An alert that draws nothing is placed on the zones it
names, from the outlines kept in sources/shapes. A zone that is not kept is
fetched. Read here from recordings: the marine alerts for the North
Atlantic, Minnesota with none in force, and one zone's outline.

The second half breaks the answer one way at a time. Each break must leave
the source not reached, and never "nothing found".
"""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.sources import recorder
from agents.sources.adapters import geojson
from agents.sources.manners import Manners
from agents.sources.mappers import nws_alerts
from agents.sources.outlines import Outlines
from agents.sources.reached import NotUnderstood
from agents.sources.registry import Registry, Source
from support import START, WEEK, ask, box

ALERTS = "https://api.weather.gov/alerts/active"
ZONES = "https://api.weather.gov/zones"

CAPE_COD_BAY = box(-70.4, 41.8, -70.2, 42.0)
CENTRAL_MINNESOTA = box(-94.5, 46, -94, 46.5)
# The Twin Cities and the St. Croix: Minnesota and Wisconsin.
TWIN_CITIES = box(-93.5, 44.7, -92.8, 45.2)
# Lake Superior off Duluth: the lake's marine area, and the shores of two states.
DULUTH = box(-92.2, 46.6, -91.9, 46.8)
MID_ATLANTIC = box(-40, 30, -39, 31)
TORONTO = box(-79.5, 43.6, -79.3, 43.75)


@pytest.fixture
def alerts(registry: Registry) -> Source:
    return registry["us-nws-alerts"]


@pytest.fixture(scope="module")
def recorded(recordings: Path) -> httpx.MockTransport:
    return recorder.replay(recorder.load_all(recordings))


@pytest.fixture(scope="module")
def marine(recordings: Path) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((recordings / "us-nws-alerts" / "north-atlantic.body").read_bytes())
    return body


@pytest.fixture(scope="module")
def outline(recordings: Path) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((recordings / "us-nws-alerts" / "zone-anz535.body").read_bytes())
    return body


# The outlines kept.


def test_every_zone_kind_is_kept_and_every_code_is_its_kind_and_six_characters(outlines: Outlines) -> None:
    zones = [code for code in outlines.codes if "/" in code and not code.startswith("park/")]
    kinds = {code.partition("/")[0] for code in zones}
    assert kinds == {"forecast", "fire", "county"}
    for code in zones:
        name = code.partition("/")[2]
        assert len(name) == 6 and name[:3].isalpha() and name[:3].isupper() and name[3:].isdigit(), code
    assert {"forecast/MNZ060", "forecast/ANZ535", "forecast/PZZ900", "fire/WAZ658", "county/MEC029"} <= set(zones)


def test_every_area_a_zone_is_in_is_one_the_service_is_asked_about(outlines: Outlines) -> None:
    """The service's own list, from the answer it gave to a code it does not
    know, on 2026-12-11. A zone in any other area would be asked about in
    vain."""
    states = [
        "AL",
        "AK",
        "AS",
        "AR",
        "AZ",
        "CA",
        "CO",
        "CT",
        "DE",
        "DC",
        "FL",
        "GA",
        "GU",
        "HI",
        "ID",
        "IL",
        "IN",
        "IA",
        "KS",
        "KY",
        "LA",
        "ME",
        "MD",
        "MA",
        "MI",
        "MN",
        "MS",
        "MO",
        "MT",
        "NE",
        "NV",
        "NH",
        "NJ",
        "NM",
        "NY",
        "NC",
        "ND",
        "OH",
        "OK",
        "OR",
        "PA",
        "PR",
        "RI",
        "SC",
        "SD",
        "TN",
        "TX",
        "UT",
        "VT",
        "VI",
        "VA",
        "WA",
        "WV",
        "WI",
        "WY",
        "MP",
        "PW",
        "FM",
        "MH",
    ]
    marine = ["AM", "AN", "GM", "LC", "LE", "LH", "LM", "LO", "LS", "PH", "PK", "PM", "PS", "PZ", "SL"]
    areas = {
        code.partition("/")[2][:2] for code in outlines.codes if code.startswith(("forecast/", "fire/", "county/"))
    }
    assert areas <= set(states) | set(marine), sorted(areas - set(states) - set(marine))


def test_the_zone_files_are_one_zone_to_a_line_in_order(repository: Path) -> None:
    for name, count in (("nws-forecast-zones", 4779), ("nws-fire-zones", 3603), ("nws-counties", 3269)):
        lines = (repository / "sources" / "shapes" / f"{name}.geojson").read_text(encoding="utf-8").splitlines()
        codes = [json.loads(line.rstrip(","))["properties"]["code"] for line in lines[1:-1]]
        assert codes == sorted(codes), name
        assert len(codes) == len(set(codes)) == count, name


@pytest.mark.parametrize(
    ("envelope", "zones"),
    [
        pytest.param(CAPE_COD_BAY, ("forecast/ANZ231",), id="a bay, in one marine zone"),
        pytest.param(
            box(-93.30, 44.95, -93.25, 44.99), ("county/MNC053", "fire/MNZ060", "forecast/MNZ060"), id="a city"
        ),
        pytest.param(MID_ATLANTIC, (), id="open sea"),
        pytest.param(TORONTO, (), id="another country"),
    ],
)
def test_the_zones_an_envelope_touches(outlines: Outlines, envelope: dict[str, Any], zones: tuple[str, ...]) -> None:
    assert outlines.zones_touching(envelope) == zones


# What is asked.


@pytest.mark.parametrize(
    ("envelope", "areas"),
    [
        pytest.param(CAPE_COD_BAY, "AN", id="a marine area"),
        pytest.param(CENTRAL_MINNESOTA, "MN", id="a state"),
        pytest.param(TWIN_CITIES, "MN,WI", id="two states, in order"),
        pytest.param(DULUTH, "LS,MN,WI", id="a lake and the states on its shore"),
    ],
)
def test_the_areas_of_the_zones_the_envelope_touches_are_asked_about_at_once(
    alerts: Source, outlines: Outlines, envelope: dict[str, Any], areas: str
) -> None:
    assert geojson.request(alerts, envelope, WEEK, outlines) == (ALERTS, {"area": areas, "status": "actual"})


def test_asking_by_zones_without_the_outlines_is_the_callers_fault(alerts: Source) -> None:
    with pytest.raises(ValueError, match="needs the outlines"):
        geojson.request(alerts, CAPE_COD_BAY, WEEK)


# The answers as recorded.


def test_an_alert_that_draws_nothing_is_placed_on_the_zones_it_names(
    alerts: Source, recorded: httpx.MockTransport, outlines: Outlines, marine: dict[str, Any]
) -> None:
    answer = ask(alerts, recorded, CAPE_COD_BAY, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.unknown == ()
    assert len(answer.findings) + answer.set_aside == len(marine["features"]) == 21
    assert len(answer.findings) == 1
    finding = answer.findings[0]
    record = next(
        feature["properties"]
        for feature in marine["features"]
        if "https://api.weather.gov/zones/forecast/ANZ231" in feature["properties"]["affectedZones"]
    )
    named = [address.removeprefix(f"{ZONES}/") for address in record["affectedZones"]]
    parts = [part for zone in named for part in (outlines.get(zone) or {})["coordinates"]]
    assert finding["area"] == {"name": record["areaDesc"], "geometry": {"type": "MultiPolygon", "coordinates": parts}}
    assert {key: finding[key] for key in ("kind", "domain", "category", "severity", "urgency", "certainty")} == {
        "kind": "alert",
        "domain": "weather",
        "category": "Met",
        "severity": record["severity"],
        "urgency": record["urgency"],
        "certainty": record["certainty"],
    }
    assert finding["response"] == record["response"]
    assert finding["headline"] == record["headline"]
    assert finding["link"] == record["@id"]
    assert finding["source"] == {"id": "us-nws-alerts", "tier": 1}
    assert answer.fetched == START


def test_an_area_with_no_alert_in_force_is_nothing(
    alerts: Source, recorded: httpx.MockTransport, outlines: Outlines
) -> None:
    answer = ask(alerts, recorded, CENTRAL_MINNESOTA, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.nothing
    assert answer.set_aside == 0


# Answers made from the recorded ones.


def alert(marine: dict[str, Any], *zones: str, geometry: Any = None, **changed: Any) -> dict[str, Any]:
    """The first recorded alert, naming these zones."""
    made: dict[str, Any] = copy.deepcopy(marine["features"][0])
    made["geometry"] = geometry
    if zones:
        made["properties"]["affectedZones"] = [f"{ZONES}/{zone}" for zone in zones]
    made["properties"].update(changed)
    return made


def answering(
    alerts_body: Any, zones: dict[str, Any] | None = None, status: int = 200
) -> tuple[httpx.MockTransport, list[str]]:
    """A transport that answers the alerts with one body, and each zone with
    its outline. A zone with none answers 404, as the service does. Notes
    each path asked for."""
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        if request.url.path == "/alerts/active":
            body = alerts_body
        elif (found := (zones or {}).get(request.url.path.removeprefix("/zones/"))) is not None:
            body = found
        else:
            return httpx.Response(404, content=b'{"status": 404}')
        content = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        return httpx.Response(status, content=content)

    return httpx.MockTransport(answer), asked


def collection(*features: dict[str, Any]) -> dict[str, Any]:
    return {"type": "FeatureCollection", "features": list(features)}


def test_an_alert_that_draws_its_own_outline_is_placed_by_it(
    alerts: Source, outlines: Outlines, marine: dict[str, Any]
) -> None:
    drawn = {"type": "Polygon", "coordinates": [[[-70.4, 41.8], [-70.3, 41.8], [-70.3, 41.9], [-70.4, 41.8]]]}
    transport, asked = answering(collection(alert(marine, "forecast/ZZZ999", geometry=drawn)))
    answer = ask(alerts, transport, CAPE_COD_BAY, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.findings[0]["area"]["geometry"] == drawn
    assert asked == ["/alerts/active"], "a zone it names and does not need is not fetched"


def test_a_zone_that_is_not_kept_is_fetched_and_kept_as_evidence(
    alerts: Source, outlines: Outlines, marine: dict[str, Any], outline: dict[str, Any]
) -> None:
    gone = outlines.adding({})
    del gone._outlines["forecast/ANZ535"]
    transport, asked = answering(
        collection(alert(marine, "forecast/ANZ535", "forecast/ANZ231")), {"forecast/ANZ535": outline}
    )
    answer = ask(alerts, transport, CAPE_COD_BAY, outlines=gone)
    assert answer.reached, answer.problem
    assert asked == ["/alerts/active", "/zones/forecast/ANZ535"]
    parts = answer.findings[0]["area"]["geometry"]["coordinates"]
    assert (
        parts[: len(outline["geometry"]["coordinates"][:1])]
        == [[[[x, y] for x, y in ring] for ring in outline["geometry"]["coordinates"]]][:1]
    )
    assert outlines.get("forecast/ANZ535") is not None, "the outlines kept are not changed"


def test_a_zone_named_twice_is_fetched_once(
    alerts: Source, outlines: Outlines, marine: dict[str, Any], outline: dict[str, Any]
) -> None:
    gone = outlines.adding({})
    del gone._outlines["forecast/ANZ535"]
    transport, asked = answering(
        collection(
            alert(marine, "forecast/ANZ535", "forecast/ANZ231"), alert(marine, "forecast/ANZ535", "forecast/ANZ231")
        ),
        {"forecast/ANZ535": outline},
    )
    answer = ask(alerts, transport, CAPE_COD_BAY, outlines=gone)
    assert answer.reached, answer.problem
    assert asked == ["/alerts/active", "/zones/forecast/ANZ535"]


@pytest.mark.parametrize(
    ("levels", "expected"),
    [
        (
            {"severity": "Extreme", "urgency": "Immediate", "certainty": "Observed"},
            ("Extreme", "Immediate", "Observed"),
        ),
        ({"severity": "Unknown", "urgency": "Unknown", "certainty": "Unknown"}, ("Unknown", "Unknown", "Unknown")),
    ],
)
def test_an_alerts_own_levels_are_passed_on(
    alerts: Source, outlines: Outlines, marine: dict[str, Any], levels: dict[str, str], expected: tuple[str, ...]
) -> None:
    transport, _ = answering(collection(alert(marine, "forecast/ANZ231", **levels)))
    answer = ask(alerts, transport, CAPE_COD_BAY, outlines=outlines)
    assert answer.reached, answer.problem
    finding = answer.findings[0]
    assert (finding["severity"], finding["urgency"], finding["certainty"]) == expected
    assert answer.unknown == ()


def test_a_level_with_no_row_is_unknown_and_counted(alerts: Source, outlines: Outlines, marine: dict[str, Any]) -> None:
    transport, _ = answering(collection(alert(marine, "forecast/ANZ231", severity="Dire")))
    answer = ask(alerts, transport, CAPE_COD_BAY, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.findings[0]["severity"] == "Unknown"
    assert answer.unknown == ("severity: severity='Dire'",)


def test_an_order_to_evacuate_is_passed_on(alerts: Source, outlines: Outlines, marine: dict[str, Any]) -> None:
    """Policy blocks on it whatever its levels."""
    transport, _ = answering(collection(alert(marine, "forecast/ANZ231", response="Evacuate")))
    answer = ask(alerts, transport, CAPE_COD_BAY, outlines=outlines)
    assert answer.findings[0]["response"] == "Evacuate"


def test_an_alert_with_no_headline_is_named_by_its_event_and_area(
    alerts: Source, outlines: Outlines, marine: dict[str, Any]
) -> None:
    transport, _ = answering(collection(alert(marine, "forecast/ANZ231", headline=None, areaDesc="Cape Cod Bay")))
    answer = ask(alerts, transport, CAPE_COD_BAY, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.findings[0]["headline"] == f"{marine['features'][0]['properties']['event']}: Cape Cod Bay"


def test_an_alert_ends_when_its_hazard_does_or_when_it_expires(
    alerts: Source, outlines: Outlines, marine: dict[str, Any]
) -> None:
    ending = alert(marine, "forecast/ANZ231", ends="2026-12-12T00:00:00-05:00", expires="2026-12-11T22:00:00-05:00")
    expiring = alert(marine, "forecast/ANZ231", ends=None, expires="2026-12-11T22:00:00-05:00")
    transport, _ = answering(collection(ending, expiring))
    answer = ask(alerts, transport, CAPE_COD_BAY, outlines=outlines)
    assert [finding["expires"] for finding in answer.findings] == ["2026-12-12T05:00:00Z", "2026-12-12T03:00:00Z"]


# What is not an answer.


def refused(answer: Any, problem: str) -> None:
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


@pytest.mark.parametrize("envelope", [MID_ATLANTIC, TORONTO], ids=["open sea", "another country"])
def test_an_envelope_that_touches_no_zone_is_not_asked_about_and_is_never_nothing(
    alerts: Source, outlines: Outlines, envelope: dict[str, Any]
) -> None:
    transport, asked = answering(collection())
    refused(ask(alerts, transport, envelope, outlines=outlines), "NotReached: the envelope touches no zone")
    assert asked == []


def test_a_zone_that_cannot_be_fetched_fails_the_whole_answer(
    alerts: Source, outlines: Outlines, marine: dict[str, Any]
) -> None:
    transport, asked = answering(collection(alert(marine, "forecast/ANZ999", "forecast/ANZ231")))
    refused(ask(alerts, transport, CAPE_COD_BAY, outlines=outlines), "NotReached: api.weather.gov answered 404")
    assert asked[:2] == ["/alerts/active", "/zones/forecast/ANZ999"]


def test_more_zones_to_fetch_than_the_client_allows_is_not_reached(
    alerts: Source, outlines: Outlines, marine: dict[str, Any]
) -> None:
    transport, asked = answering(collection(alert(marine, "forecast/ANZ997", "forecast/ANZ998", "forecast/ANZ231")))
    answer = ask(alerts, transport, CAPE_COD_BAY, outlines=outlines, manners=Manners(max_pages=2))
    refused(answer, "NotReached: the records name 2 zones that are not kept; more than 1 are not fetched")
    assert asked == ["/alerts/active"]


Change = Callable[[dict[str, Any]], Any]


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        pytest.param(
            lambda zone: {**zone, "geometry": None},
            "NotUnderstood: the outline of forecast/ANZ535 has no area",
            id="none",
        ),
        pytest.param(
            lambda zone: {**zone, "geometry": {"type": "Point", "coordinates": [-76.0, 38.0]}},
            "NotUnderstood: the outline of forecast/ANZ535 has no area",
            id="a point",
        ),
        pytest.param(
            lambda zone: {**zone, "properties": {**zone["properties"], "id": "ANZ536"}},
            "NotUnderstood: the answer for forecast/ANZ535 is about 'ANZ536'",
            id="another zone",
        ),
        pytest.param(
            lambda zone: [zone], "NotUnderstood: the outline of forecast/ANZ535 is not a feature", id="a list"
        ),
        pytest.param(lambda zone: "<html>", "NotUnderstood: the body is not JSON", id="a page"),
    ],
)
def test_a_fetched_zone_that_is_not_its_outline_is_not_reached(
    alerts: Source, outlines: Outlines, marine: dict[str, Any], outline: dict[str, Any], change: Change, problem: str
) -> None:
    gone = outlines.adding({})
    del gone._outlines["forecast/ANZ535"]
    transport, _ = answering(collection(alert(marine, "forecast/ANZ535")), {"forecast/ANZ535": change(outline)})
    refused(ask(alerts, transport, CAPE_COD_BAY, outlines=gone), problem)


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        pytest.param({"affectedZones": []}, "Unresolved: the record draws no area and names no zone", id="no zone"),
        pytest.param(
            {"affectedZones": None}, "NotUnderstood: the Small Craft Advisory names no list of zones", id="no list"
        ),
        pytest.param(
            {"affectedZones": ["https://example.com/zones/forecast/ANZ231"]},
            "NotUnderstood: the Small Craft Advisory names a zone that is not the Weather Service's",
            id="another host",
        ),
        pytest.param(
            {"affectedZones": [f"{ZONES}/marine/ANZ231"]},
            "NotUnderstood: the Small Craft Advisory names a zone this client does not know",
            id="another kind",
        ),
        pytest.param(
            {"affectedZones": [f"{ZONES}/forecast/../../alerts"]},
            "NotUnderstood: the Small Craft Advisory names a zone this client does not know",
            id="a path",
        ),
        pytest.param({"event": None}, "NotUnderstood: an alert names no event", id="no event"),
        pytest.param(
            {"response": "Flee"},
            "NotUnderstood: a record's response is a response the entry has no row",
            id="a new response",
        ),
        pytest.param(
            {"response": None},
            "NotUnderstood: a record's response is a response the entry has no row",
            id="no response",
        ),
        pytest.param(
            {"@id": "http://api.weather.gov/alerts/1"},
            "NotUnderstood: a record's link is not an https address",
            id="http",
        ),
        pytest.param({"sent": "this morning"}, "NotUnderstood: a record's sent is not a time", id="a time in words"),
    ],
)
def test_an_alert_that_cannot_be_read_fails_the_whole_answer(
    alerts: Source, outlines: Outlines, marine: dict[str, Any], changed: dict[str, Any], problem: str
) -> None:
    assert marine["features"][0]["properties"]["event"] == "Small Craft Advisory"
    good = alert(marine, "forecast/ANZ231")
    bad = alert(marine, **changed)
    transport, _ = answering(collection(good, bad))
    refused(ask(alerts, transport, CAPE_COD_BAY, outlines=outlines), problem)


@pytest.mark.parametrize(
    ("body", "status", "problem"),
    [
        pytest.param(
            {"title": "Bad Request", "status": 400}, 400, "NotReached: api.weather.gov answered 400", id="refused"
        ),
        pytest.param(
            {"title": "Bad Request", "status": 400},
            200,
            "NotUnderstood: the body is not a FeatureCollection",
            id="an error with 200",
        ),
        pytest.param(
            {"type": "FeatureCollection"}, 200, "NotUnderstood: the FeatureCollection has no list", id="no list"
        ),
        pytest.param("<html>", 200, "NotUnderstood: the body is not JSON", id="a page"),
    ],
)
def test_what_is_not_an_answer_is_not_reached_and_never_nothing(
    alerts: Source, outlines: Outlines, body: Any, status: int, problem: str
) -> None:
    transport, _ = answering(body, status=status)
    refused(ask(alerts, transport, CAPE_COD_BAY, outlines=outlines), problem)


# The mapper alone.


def test_the_mapper_names_each_zone_by_its_kind_and_code(marine: dict[str, Any]) -> None:
    record = alert(marine, "forecast/ANZ231", "county/MAC001", "fire/MAZ022")["properties"]
    fields, geometry = nws_alerts(record, None)
    assert geometry is None
    assert fields["zones"] == ["forecast/ANZ231", "county/MAC001", "fire/MAZ022"]
    assert fields["link"] == record["@id"]


def test_the_mapper_refuses_an_alert_with_no_event() -> None:
    with pytest.raises(NotUnderstood, match="an alert names no event"):
        nws_alerts({"event": " "}, None)
