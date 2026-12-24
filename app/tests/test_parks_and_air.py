"""test_parks_and_air.py: the two sources that need a key, beyond what every
source is held to in test_recordings.py.

The park alerts are recordings. AirNow's licence does not let its answers be
passed on, so its responses are written by hand, and everything in them is
invented. The fields are those others recorded: no answer of ours has been
seen yet.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from shapely.geometry import shape

from agents.envelope import Envelope
from agents.graph import facts
from agents.sources import recorder
from agents.sources.answer import Answer
from agents.sources.layouts import LAYOUTS
from agents.sources.mappers import MAPPERS
from agents.sources.outlines import Outlines
from agents.sources.reached import NotUnderstood
from agents.sources.registry import Registry
from support import ask, box, transport

# Grand Teton and Yellowstone touch it, and no other park.
TWO_PARKS = box(-111.2, 44.0, -110.4, 45.1)
NO_PARK = box(-97.6, 30.2, -97.5, 30.3)
# Two squares of the grid.
TWO_SQUARES = box(-105.3, 40.05, -105.2, 40.15)


def answering(body: Any) -> httpx.MockTransport:
    return transport(lambda _: httpx.Response(200, json=body))


# The outlines of the parks.


def test_the_parks_are_one_to_a_line_in_order_and_each_has_a_name(repository: Path, outlines: Outlines) -> None:
    lines = (repository / "sources" / "shapes" / "nps-parks.geojson").read_text(encoding="utf-8").splitlines()
    codes = [json.loads(line.rstrip(","))["properties"]["code"] for line in lines[1:-1]]
    assert len(codes) == 417
    assert codes == sorted(codes)
    for code in codes:
        kind, _, park = code.partition("/")
        assert kind == "park"
        assert len(park) == 4 and park.isalnum() and park == park.lower(), code
        assert outlines.called(code), code
        assert shape(dict(outlines.get(code) or {})).is_valid, code


@pytest.mark.parametrize(
    ("where", "parks"),
    [
        ((-110.83, 44.46), "yell"),  # Old Faithful
        ((-118.75, 36.56), "seki"),  # the Giant Forest, which the layer draws as Sequoia alone
        ((-118.97, 36.75), "seki"),  # Grant Grove, which it draws as Kings Canyon
        ((-121.07, 48.73), "noca"),  # Ross Dam, in a recreation area run with the park
        ((-112.11, 36.06), "grca"),
    ],
)
def test_a_place_is_in_the_park_it_should_be(outlines: Outlines, where: tuple[float, float], parks: str) -> None:
    x, y = where
    assert parks in outlines.sites_touching(box(x - 0.01, y - 0.01, x + 0.01, y + 0.01), "park")


def test_a_park_is_not_a_zone(outlines: Outlines) -> None:
    assert outlines.sites_touching(TWO_PARKS, "park") == ("grte", "yell")
    assert not [zone for zone in outlines.zones_touching(TWO_PARKS) if zone.startswith("park/")]


# The alerts of the parks.


def test_every_alert_is_on_the_whole_of_its_park_and_names_it(
    registry: Registry, recordings: Path, outlines: Outlines
) -> None:
    answer = ask(
        registry["us-nps-alerts"], recorder.replay(recorder.load_all(recordings)), TWO_PARKS, outlines=outlines
    )
    assert answer.reached, answer.problem
    assert {found["area"]["name"] for found in answer.findings} == {
        "Grand Teton National Park",
        "Yellowstone National Park",
    }, "each park asked about had an alert on the day"
    for found in answer.findings:
        park = found["area"]["name"]
        assert found["headline"].startswith(f"{park}: ")
        code = found["link"].removeprefix("https://www.nps.gov/").partition("/")[0]
        assert outlines.called(f"park/{code}") == park
        assert found["area"]["geometry"] == outlines.get(f"park/{code}")
        assert found["kind"] != "closure"


def alert(**changes: Any) -> dict[str, Any]:
    return {"parkCode": "yell", "title": "A road is closed", "category": "Park Closure", "url": "", **changes}


def parks(registry: Registry, outlines: Outlines, body: Any, envelope: dict[str, Any] = TWO_PARKS) -> Answer:
    return ask(registry["us-nps-alerts"], answering(body), envelope, outlines=outlines)


def test_an_answer_that_was_cut_off_is_not_an_answer(registry: Registry, outlines: Outlines) -> None:
    assert parks(registry, outlines, {"total": "1", "data": [alert()]}).reached
    for body in ({"total": "2", "data": [alert()]}, {"data": [alert()]}):
        answer = parks(registry, outlines, body)
        assert not answer.reached
        assert "records, and sent 1" in str(answer.problem)


def test_an_alert_for_a_park_that_was_not_asked_about_is_not_understood(registry: Registry, outlines: Outlines) -> None:
    for code in ("grca", "", None):
        answer = parks(registry, outlines, {"total": "1", "data": [alert(parkCode=code)]})
        assert not answer.reached
        assert "not asked about" in str(answer.problem)


def test_a_category_nobody_has_seen_is_unknown_and_counted(registry: Registry, outlines: Outlines) -> None:
    answer = parks(registry, outlines, {"total": "1", "data": [alert(category="Emergency")]})
    assert answer.findings[0]["severity"] == "Unknown"
    assert answer.unknown == ("severity: category='Emergency'",)


def test_a_plan_that_touches_no_park_is_not_asked_about_and_not_covered(registry: Registry, outlines: Outlines) -> None:
    def never(_: httpx.Request) -> httpx.Response:
        raise AssertionError("nothing should be asked")

    source = registry["us-nps-alerts"]
    answer = ask(source, transport(never), NO_PARK, outlines=outlines)
    assert not answer.reached
    assert answer.problem == "NotReached: the envelope touches no park this source speaks for"

    def covers(area: dict[str, Any]) -> bool:
        class Around:
            def geojson(self) -> dict[str, Any]:
                return area

        around: Envelope = Around()  # type: ignore[assignment]
        return facts.covered(source, "US", around, outlines)

    assert covers(TWO_PARKS)
    assert not covers(NO_PARK)


@pytest.mark.parametrize("code", ["../x", "yell/", "", None, 5, "yéll"])
def test_a_park_s_code_is_not_trusted_in_a_link(code: Any) -> None:
    with pytest.raises(NotUnderstood, match="does not name its park"):
        MAPPERS["us-nps-alerts"](alert(parkCode=code), None)


# The readings of the air.

laid_out: Callable[[Any], list[dict[str, Any]]] = lambda body: LAYOUTS["us-airnow"]("40,-105", {}, body)  # noqa: E731


def reading(**changes: Any) -> dict[str, Any]:
    return {
        "dateObserved": "2026-12-11",
        "hourObserved": "10:00",
        "localTimeZone": "MST",
        "reportingAreaName": "Invented Valley",
        "siteName": "Invented Street",
        "parameterName": "PM2.5",
        "nowcastAQI": 163,
        "aqiCategoryName": "Unhealthy",
        "reportingAgency": "An Invented Air Agency",
        **changes,
    }


def air(registry: Registry, outlines: Outlines, *bodies: Any) -> Answer:
    """One answer for each point asked, in the order of the points."""
    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(200, json=bodies[len(asked) - 1])

    given = ask(registry["us-airnow"], transport(answer), TWO_SQUARES, outlines=outlines)
    assert all("latitude" in one.url.params and "longitude" in one.url.params for one in asked)
    return given


NONE_NEAR = {"WebServiceError": [{"Message": "There are no observations available for this place within 50 miles."}]}


def test_one_monitor_near_two_points_is_one_finding_on_both_squares(registry: Registry, outlines: Outlines) -> None:
    answer = air(registry, outlines, [reading()], [reading()])
    (found,) = answer.findings
    assert len(found["area"]["geometry"]["coordinates"]) == 2
    assert found["severity"] == "Moderate"
    assert found["effective"] == "2026-12-11T17:00:00Z"
    assert found["headline"] == (
        "PM2.5 air quality index 163, Unhealthy, at Invented Street, Invented Valley, "
        "2026-12-11 10:00 MST, reported by An Invented Air Agency (preliminary)"
    )


# AirNow's terms ask that the agency for the area be credited first.
@pytest.mark.parametrize("agency", [None, "", "  ", 12])
def test_a_reading_that_names_no_agency_credits_none(agency: Any) -> None:
    (one,) = laid_out([reading(reportingAgency=agency)])
    assert "reported by" not in one["headline"]
    assert one["headline"].endswith("10:00 MST (preliminary)")


def test_good_air_is_the_source_saying_there_is_nothing(registry: Registry, outlines: Outlines) -> None:
    good = reading(nowcastAQI=20, aqiCategoryName="Good")
    assert air(registry, outlines, [good], [good]).nothing


def test_a_point_with_no_monitor_near_is_passed_over(registry: Registry, outlines: Outlines) -> None:
    assert len(air(registry, outlines, NONE_NEAR, [reading()]).findings) == 1


def test_no_monitor_near_any_point_is_not_good_air(registry: Registry, outlines: Outlines) -> None:
    answer = air(registry, outlines, NONE_NEAR, NONE_NEAR)
    assert not answer.reached
    assert not answer.nothing
    assert "nothing to say of any point" in str(answer.problem)


@pytest.mark.parametrize(
    "body",
    [
        {"WebServiceError": [{"Message": "Web service request limit exceeded"}]},
        {"WebServiceError": [NONE_NEAR["WebServiceError"][0], {"Message": "Something else"}]},
        {"WebServiceError": []},
        {},
        [],
        ["a reading"],
        [{"nowcastAQI": 12}],
    ],
)
def test_any_other_error_is_not_an_answer(registry: Registry, outlines: Outlines, body: Any) -> None:
    answer = air(registry, outlines, body, [reading()])
    assert not answer.reached
    assert str(answer.problem).startswith("NotUnderstood")


@pytest.mark.parametrize("index", [None, -999, "163", True])
def test_a_reading_with_no_value_is_unknown_whatever_word_is_beside_it(
    registry: Registry, outlines: Outlines, index: Any
) -> None:
    answer = air(registry, outlines, [reading(nowcastAQI=index, aqiCategoryName="Good")], NONE_NEAR)
    assert answer.findings[0]["severity"] == "Unknown"
    assert answer.findings[0]["headline"].startswith("PM2.5 air quality index not given")


def test_a_time_zone_that_is_not_known_gives_no_time_and_is_still_shown() -> None:
    (one,) = laid_out([reading(localTimeZone="XYZ")])
    assert one["observed"] is None
    assert "10:00 XYZ" in one["headline"]


def test_a_time_that_is_not_one_is_not_understood() -> None:
    with pytest.raises(NotUnderstood, match="not a time"):
        laid_out([reading(hourObserved="25:00")])
