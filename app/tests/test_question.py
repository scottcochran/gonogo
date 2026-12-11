"""test_question.py: the box around an envelope, a span of time, and how a
time is written."""

import datetime
from typing import Any

import pytest

from agents.sources.clock import stamp
from agents.sources.question import Box, Window, box_around

UTC = datetime.UTC


@pytest.mark.parametrize(
    ("geometry", "box"),
    [
        pytest.param({"type": "Point", "coordinates": [-105.0, 39.7]}, Box(-105.0, 39.7, -105.0, 39.7), id="a point"),
        pytest.param(
            {"type": "LineString", "coordinates": [[-105.5, 39.7], [-104.9, 40.2], [-105.1, 39.5]]},
            Box(-105.5, 39.5, -104.9, 40.2),
            id="a line",
        ),
        pytest.param(
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [[[-121, 32], [-114, 32], [-114, 37], [-121, 37], [-121, 32]]],
                    [[[-110, 40], [-109, 40], [-109, 41], [-110, 41], [-110, 40]]],
                ],
            },
            Box(-121, 32, -109, 41),
            id="several polygons",
        ),
        pytest.param(
            {"type": "Point", "coordinates": [-151.5, 63.3, 17.3]}, Box(-151.5, 63.3, -151.5, 63.3), id="depth"
        ),
    ],
)
def test_the_box_holds_every_position(geometry: dict[str, Any], box: Box) -> None:
    assert box_around(geometry) == box


@pytest.mark.parametrize(
    ("geometry", "problem"),
    [
        pytest.param({"type": "Polygon"}, "lists of positions", id="no coordinates"),
        pytest.param({"type": "Polygon", "coordinates": []}, "lists of positions", id="empty"),
        pytest.param({"type": "Point", "coordinates": [-105.0]}, "not a position", id="half a position"),
        pytest.param({"type": "Point", "coordinates": ["-105", "39"]}, "not a position", id="text"),
        pytest.param({"type": "Point", "coordinates": [-190.0, 39.7]}, "not on the globe", id="off the globe"),
        pytest.param(
            {"type": "LineString", "coordinates": [[179.5, 52.0], [-179.5, 52.0]]},
            "crosses the 180th meridian",
            id="across the 180th meridian",
        ),
    ],
)
def test_a_geometry_that_gives_no_honest_box_is_refused(geometry: dict[str, Any], problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        box_around(geometry)


def test_a_window_has_zones_and_runs_forwards() -> None:
    start = datetime.datetime(2026, 12, 4, tzinfo=UTC)
    end = datetime.datetime(2026, 12, 11, tzinfo=UTC)
    assert Window(start=start, end=end).start == start
    assert Window(start=start, end=start).end == start
    with pytest.raises(ValueError, match="starts before it ends"):
        Window(start=end, end=start)
    with pytest.raises(ValueError, match="zone"):
        Window(start=datetime.datetime(2026, 12, 4), end=end)  # noqa: DTZ001 - the fault under test


def test_a_time_is_written_in_utc_to_the_second_with_z() -> None:
    assert stamp(datetime.datetime(2026, 12, 11, 15, 50, 48, 999999, tzinfo=UTC)) == "2026-12-11T15:50:48Z"
    mountain = datetime.timezone(datetime.timedelta(hours=-7))
    assert stamp(datetime.datetime(2026, 12, 11, 8, 50, 48, tzinfo=mountain)) == "2026-12-11T15:50:48Z"
    with pytest.raises(ValueError, match="zone"):
        stamp(datetime.datetime(2026, 12, 11, 15, 50, 48))  # noqa: DTZ001 - the fault under test
