"""test_forecast.py: the Weather Service's forecast, asked at points (ADR 0047).

Read first from what was recorded at Duluth, with snow about, and at Tucson,
with clear sky. Then from answers made here, one fault at a time. A fault
must leave the source not reached, and never "nothing found": a near plan
requires this source.
"""

import datetime
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.sources import recorder
from agents.sources.answer import Answer
from agents.sources.layouts import LAYOUTS, nws_forecast
from agents.sources.manners import Manners
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.reached import NotUnderstood
from agents.sources.registry import Registry, Source
from support import ask, box

DULUTH = box(-92.2, 46.8, -92.1, 46.9)
# Four squares: the Twin Cities.
CITIES = box(-93.35, 44.9, -93.15, 45.05)
ICONS = "https://api.weather.gov/icons/land/day"


def days(first: int, last: int) -> Window:
    return Window(
        start=datetime.datetime(2026, 12, first, tzinfo=datetime.UTC),
        end=datetime.datetime(2026, 12, last, tzinfo=datetime.UTC),
    )


@pytest.fixture
def source(registry: Registry) -> Source:
    return registry["us-nws-forecast"]


@pytest.fixture(scope="module")
def recorded(recordings: Path) -> httpx.MockTransport:
    return recorder.replay(recorder.load_all(recordings))


def period(icon: str | None = "snow,40", **changed: Any) -> dict[str, Any]:
    return {
        "number": 1,
        "name": "Today",
        "startTime": "2026-12-17T06:00:00-06:00",
        "endTime": "2026-12-17T18:00:00-06:00",
        "isDaytime": True,
        "probabilityOfPrecipitation": {"unitCode": "wmoUnit:percent", "value": 14},
        "icon": f"{ICONS}/{icon}?size=medium" if icon is not None else None,
        "shortForecast": "Chance Light Snow",
        **changed,
    }


def service(
    *periods: Any, about: Callable[[int], Any] | None = None, forecast: Any = None
) -> tuple[httpx.MockTransport, list[str]]:
    """The service: each point leads to a forecast of its own, and every
    forecast has these periods. Notes each path asked for."""
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        if request.url.path.startswith("/points/"):
            number = sum(path.startswith("/points/") for path in asked)
            place = {"properties": {"city": f"Town {number}", "state": "MN"}}
            body = {
                "type": "Feature",
                "properties": {
                    "type": "land",
                    "forecast": f"https://api.weather.gov/gridpoints/MPX/{number},1/forecast",
                    "relativeLocation": place,
                },
            }
            return httpx.Response(200, json=body if about is None else about(number))
        body = {
            "type": "Feature",
            "properties": {"updateTime": "2026-12-16T14:12:17+00:00", "periods": list(periods)},
        }
        return httpx.Response(200, json=body if forecast is None else forecast)

    return httpx.MockTransport(answer), asked


def refused(answer: Answer, problem: str) -> None:
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


# As recorded.


def test_each_period_of_snow_is_a_finding_and_fair_ones_are_not(
    source: Source, recorded: httpx.MockTransport, outlines: Outlines
) -> None:
    answer = ask(source, recorded, DULUTH, days(17, 20), outlines=outlines)
    assert answer.reached, answer.problem
    assert [finding["headline"] for finding in answer.findings] == [
        "Duluth, MN, Wednesday 16 December, day: Chance Snow Showers then Chance Light Snow",
        "Duluth, MN, Wednesday 16 December, night: Chance Light Snow then Chance Snow Showers",
        "Duluth, MN, Thursday 17 December, day: Chance Snow Showers",
        "Duluth, MN, Friday 18 December, night: Mostly Cloudy then Chance Light Snow",
        "Duluth, MN, Saturday 19 December, day: Chance Light Snow",
        "Duluth, MN, Saturday 19 December, night: Slight Chance Light Snow",
    ]
    first = answer.findings[2]
    assert (first["kind"], first["domain"], first["category"]) == ("observation", "weather", "Met")
    assert (first["severity"], first["urgency"], first["certainty"]) == ("Moderate", "Expected", "Possible")
    assert (first["effective"], first["expires"]) == ("2026-12-17T12:00:00Z", "2026-12-18T00:00:00Z")
    assert first["link"] == "https://forecast.weather.gov/MapClick.php?lat=46.85&lon=-92.15"
    assert first["area"] == {"name": "Duluth, MN", "geometry": box(-92.25, 46.75, -92.0, 47.0)}


def test_a_snow_icon_with_no_number_is_a_small_chance_and_not_a_certain_one(recordings: Path) -> None:
    """As seen: the service drops the number when the chance is small."""
    body = json.loads((recordings / "us-nws-forecast" / "duluth-2.body").read_bytes())
    thursday = next(p for p in body["properties"]["periods"] if p["startTime"].startswith("2026-12-17T06"))
    assert thursday["icon"].endswith("/day/snow?size=medium")
    (record,) = nws_forecast("46.85,-92.15", {}, {"periods": [thursday]})
    assert record["chance"] == thursday["probabilityOfPrecipitation"]["value"] < 20


def test_clear_sky_is_the_source_saying_there_is_nothing(
    source: Source, recorded: httpx.MockTransport, outlines: Outlines
) -> None:
    answer = ask(source, recorded, box(-110.98, 32.05, -110.85, 32.2), days(17, 20), outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.nothing


# Asked at points.


def test_every_square_is_asked_about_and_each_finding_is_placed_on_its_own(source: Source, outlines: Outlines) -> None:
    transport, asked = service(period())
    answer = ask(source, transport, CITIES, days(17, 20), outlines=outlines)
    assert answer.reached, answer.problem
    assert sum(path.startswith("/points/") for path in asked) == 4
    assert sum(path.startswith("/gridpoints/") for path in asked) == 4
    assert [finding["id"] for finding in answer.findings] == [f"us-nws-forecast-{n}" for n in (1, 2, 3, 4)]
    corners = {tuple(finding["area"]["geometry"]["coordinates"][0][0]) for finding in answer.findings}
    assert corners == {(-93.5, 44.75), (-93.25, 44.75), (-93.5, 45.0), (-93.25, 45.0)}


def test_one_forecast_that_fails_fails_the_whole_answer(source: Source, outlines: Outlines) -> None:
    transport, _ = service(
        period(),
        about=lambda number: {
            "type": "Feature",
            "properties": {
                "type": "land",
                "forecast": f"https://api.weather.gov/gridpoints/MPX/{number},1/forecast" if number != 3 else None,
            },
        },
    )
    refused(
        ask(source, transport, CITIES, days(17, 20), outlines=outlines),
        "NotUnderstood: the source has no forecast for a point",
    )


def test_a_point_at_sea_is_passed_over_and_all_of_them_is_no_answer(source: Source, outlines: Outlines) -> None:
    def about(number: int, dry: frozenset[int]) -> dict[str, Any]:
        kind = "land" if number in dry else "marine"
        address = f"https://api.weather.gov/gridpoints/MPX/{number},1/forecast"
        return {"type": "Feature", "properties": {"type": kind, "forecast": address}}

    some, asked = service(period(), about=lambda number: about(number, frozenset({2})))
    answer = ask(source, some, CITIES, days(17, 20), outlines=outlines)
    assert answer.reached, answer.problem
    assert len(answer.findings) == 1
    assert sum(path.startswith("/gridpoints/") for path in asked) == 1, "a point at sea is not followed"
    none, _ = service(period(), about=lambda number: about(number, frozenset()))
    refused(
        ask(source, none, CITIES, days(17, 20), outlines=outlines),
        "NotReached: every point of the envelope is at sea",
    )


def test_an_envelope_with_no_land_the_source_covers_is_not_asked_about(source: Source, outlines: Outlines) -> None:
    transport, asked = service(period())
    refused(
        ask(source, transport, box(-40, 30, -39, 31), days(17, 20), outlines=outlines),
        "NotReached: the envelope touches no land",
    )
    assert asked == []


def test_a_forecast_is_followed_only_to_a_listed_host(source: Source, outlines: Outlines) -> None:
    transport, asked = service(
        period(),
        about=lambda number: {"type": "Feature", "properties": {"forecast": "https://example.com/forecast"}},
    )
    refused(
        ask(source, transport, DULUTH, days(17, 20), outlines=outlines),
        "NotReached: example.com is not a host the entry lists",
    )
    assert len(asked) == 1


def test_no_more_points_are_asked_about_than_the_client_allows(source: Source, outlines: Outlines) -> None:
    transport, asked = service(period())
    wide = box(-98, 44, -94, 47)
    answer = ask(source, transport, wide, days(17, 20), outlines=outlines)
    assert answer.reached, answer.problem
    assert 4 <= sum(path.startswith("/points/") for path in asked) <= Manners().max_points


def test_asking_without_the_outlines_is_the_callers_fault(source: Source) -> None:
    transport, _ = service(period())
    with pytest.raises(ValueError, match="needs one address, what to follow and the outlines"):
        ask(source, transport, DULUTH, days(17, 20))


# The time asked about.


def test_weather_at_another_time_is_left_out(source: Source, outlines: Outlines) -> None:
    later = period(startTime="2026-12-21T06:00:00-06:00", endTime="2026-12-21T18:00:00-06:00")
    transport, _ = service(period("skc"), later)
    answer = ask(source, transport, DULUTH, days(17, 20), outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.nothing


def test_a_forecast_that_does_not_reach_the_plan_is_not_nothing(source: Source, outlines: Outlines) -> None:
    """Clear sky this week says nothing about a plan for the week after."""
    transport, _ = service(period("skc"))
    refused(
        ask(source, transport, DULUTH, days(26, 28), outlines=outlines),
        "NotReached: the forecast does not reach the time asked about",
    )


# The levels.


@pytest.mark.parametrize(
    ("icon", "severity", "certainty"),
    [
        pytest.param("snow,70", "Moderate", "Likely", id="likely snow"),
        pytest.param("snow,50", "Moderate", "Possible", id="a chance of snow"),
        pytest.param("rain,100", "Minor", "Likely", id="rain"),
        pytest.param("wind_bkn", "Minor", "Likely", id="wind"),
        pytest.param("blizzard", "Severe", "Likely", id="a blizzard, with no number"),
        pytest.param("tornado", "Extreme", "Likely", id="a tornado, with no number"),
        pytest.param("hurricane,40", "Extreme", "Possible", id="a chance of a hurricane"),
    ],
)
def test_the_icon_gives_the_level_and_its_number_the_certainty(
    source: Source, outlines: Outlines, icon: str, severity: str, certainty: str
) -> None:
    transport, _ = service(period(icon))
    answer = ask(source, transport, DULUTH, days(17, 20), outlines=outlines)
    assert answer.reached, answer.problem
    assert [(finding["severity"], finding["certainty"]) for finding in answer.findings] == [(severity, certainty)]
    assert answer.unknown == ()


@pytest.mark.parametrize("icon", ["meteor", "SNOW,20", "snow;20", "", None])
def test_weather_with_no_row_is_unknown_and_counted_and_never_quiet(
    source: Source, outlines: Outlines, icon: str | None
) -> None:
    transport, _ = service(period(icon))
    answer = ask(source, transport, DULUTH, days(17, 20), outlines=outlines)
    assert answer.reached, answer.problem
    assert [finding["severity"] for finding in answer.findings] == ["Unknown"]
    assert len(answer.unknown) == 1
    assert answer.unknown[0].startswith("severity: condition=")


def test_every_code_the_service_publishes_is_quiet_or_has_a_row(source: Source) -> None:
    """The list at https://api.weather.gov/icons, as it was on 2026-12-16."""
    clouds = {"skc", "few", "sct", "bkn", "ovc"}
    published = (
        clouds
        | {f"wind_{code}" for code in clouds}
        | {"snow", "rain_snow", "rain_sleet", "snow_sleet", "fzra", "rain_fzra", "snow_fzra", "sleet"}
        | {"rain", "rain_showers", "rain_showers_hi", "tsra", "tsra_sct", "tsra_hi"}
        | {"tornado", "hurricane", "tropical_storm", "dust", "smoke", "haze", "hot", "cold", "blizzard", "fog"}
    )
    assert len(published) == 34
    assert source.mapping is not None
    assert source.mapping.quiet is not None
    assert source.mapping.severity.table is not None
    assert source.mapping.quiet.values == clouds
    assert set(source.mapping.severity.table) == published - clouds


# The layout alone.


def test_the_schema_lists_exactly_the_layouts_there_are(source_schema: Path, registry: Registry) -> None:
    schema = json.loads(source_schema.read_text(encoding="utf-8"))
    assert schema["properties"]["mapping"]["properties"]["layout"]["enum"] == sorted(LAYOUTS)
    assert {one.mapping.layout for one in registry.read() if one.mapping and one.mapping.layout} == set(LAYOUTS)


def laid(icon: str, **changed: Any) -> list[tuple[str, int]]:
    records = nws_forecast("46.85,-92.15", {}, {"periods": [period(icon, **changed)]})
    return [(record["condition"], record["chance"]) for record in records]


@pytest.mark.parametrize(
    ("icon", "expected"),
    [
        pytest.param("bkn/snow,20", [("bkn", 100), ("snow", 20)], id="two kinds of weather are two records"),
        pytest.param("snow,20/snow,100", [("snow", 100)], id="the same one twice is one, with the higher chance"),
        pytest.param("snow,50/snow", [("snow", 50)], id="with a number and without"),
        pytest.param("snow", [("snow", 14)], id="what falls, with no number, has the period's chance"),
        pytest.param("fog", [("fog", 100)], id="what does not fall has no chance stated"),
    ],
)
def test_a_period_is_laid_out_by_the_conditions_of_its_icon(icon: str, expected: list[tuple[str, int]]) -> None:
    assert laid(icon) == expected


@pytest.mark.parametrize("chance", [None, {}, {"value": None}, {"value": "14"}, {"value": 140}])
def test_what_falls_with_no_chance_anywhere_is_taken_as_forecast(chance: Any) -> None:
    assert laid("snow", probabilityOfPrecipitation=chance) == [("snow", 100)]


def test_a_period_is_named_by_its_own_day_and_not_by_today() -> None:
    night = period("snow,40", isDaytime=False, startTime="2026-12-17T18:00:00-06:00")
    (record,) = nws_forecast("46.85,-92.15", {}, {"periods": [night]})
    assert record["headline"] == "Thursday 17 December, night: Chance Light Snow"
    assert record["place"] is None


@pytest.mark.parametrize(
    ("forecast", "problem"),
    [
        pytest.param({}, "no list of periods", id="no periods"),
        pytest.param({"periods": []}, "no list of periods", id="an empty list"),
        pytest.param({"periods": ["Sunny"]}, "period 1 of the forecast has no words", id="not a period"),
        pytest.param({"periods": [period(shortForecast=" ")]}, "has no words", id="no words"),
        pytest.param({"periods": [period(startTime=None)]}, "has no start", id="no start"),
        pytest.param({"periods": [period(startTime="Thursday")]}, "has no start", id="a start in words"),
    ],
)
def test_a_forecast_that_cannot_be_laid_out_is_not_understood(forecast: dict[str, Any], problem: str) -> None:
    with pytest.raises(NotUnderstood, match=problem):
        nws_forecast("46.85,-92.15", {}, forecast)


@pytest.mark.parametrize(
    ("forecast", "problem"),
    [
        pytest.param({"title": "Unexpected Problem", "status": 500}, "the forecast is not a feature", id="an error"),
        pytest.param(
            {"type": "Feature", "properties": {"periods": [period(endTime=None)]}},
            "a record of the forecast does not say when it is for",
            id="no end",
        ),
        pytest.param({"type": "Feature", "properties": {}}, "the forecast has no list of periods", id="no periods"),
    ],
)
def test_what_is_not_a_forecast_is_not_reached(
    source: Source, outlines: Outlines, forecast: dict[str, Any], problem: str
) -> None:
    transport, _ = service(forecast=forecast)
    refused(ask(source, transport, DULUTH, days(17, 20), outlines=outlines), f"NotUnderstood: {problem}")


def test_what_is_not_about_a_point_is_not_reached(source: Source, outlines: Outlines) -> None:
    transport, _ = service(period(), about=lambda number: {"title": "Unexpected Problem"})
    refused(
        ask(source, transport, DULUTH, days(17, 20), outlines=outlines),
        "NotUnderstood: the answer for a point is not a feature",
    )
