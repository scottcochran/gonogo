"""test_resolvers.py: a record gets an area, or the answer fails (ADR 0021)."""

import dataclasses
from typing import Any

import pytest

from agents.sources.reached import Unresolved
from agents.sources.registry import Registry
from agents.sources.resolvers import place, resolve

RING = [[-105.7, 40.25], [-105.3, 40.25], [-105.3, 40.55], [-105.7, 40.25]]


@pytest.mark.parametrize(
    "geometry",
    [
        {"type": "Point", "coordinates": [-105.0, 39.7]},
        {"type": "LineString", "coordinates": [[-105.5, 39.7], [-104.9, 40.2]]},
        {"type": "Polygon", "coordinates": [RING]},
        {"type": "MultiPolygon", "coordinates": [[RING], [RING]]},
    ],
)
def test_each_shape_a_finding_can_hold_is_kept_as_it_is(geometry: dict[str, Any]) -> None:
    assert resolve("geometry", {"geometry": geometry}) == geometry


def test_a_depth_or_an_altitude_is_left_off() -> None:
    """An earthquake's third number is its depth. A finding's position is
    longitude and latitude, and no more."""
    assert resolve("geometry", {"geometry": {"type": "Point", "coordinates": [-151.547, 63.297, 17.3]}}) == {
        "type": "Point",
        "coordinates": [-151.547, 63.297],
    }
    deep = [[*position, 12.0] for position in RING]
    assert resolve("geometry", {"geometry": {"type": "Polygon", "coordinates": [deep]}}) == {
        "type": "Polygon",
        "coordinates": [RING],
    }


def test_anything_else_the_source_sends_with_a_geometry_is_not_carried() -> None:
    geometry = {"type": "Point", "coordinates": [-105.0, 39.7], "bbox": [-105, 39, -105, 39]}
    assert resolve("geometry", {"geometry": geometry}) == {"type": "Point", "coordinates": [-105.0, 39.7]}


@pytest.mark.parametrize(
    ("feature", "problem"),
    [
        pytest.param({}, "no geometry", id="no geometry"),
        pytest.param({"geometry": None}, "no geometry", id="a geometry of null"),
        pytest.param(
            {"geometry": {"type": "MultiPoint", "coordinates": [[-105.0, 39.7]]}},
            "a MultiPoint, which a finding cannot hold",
            id="a shape a finding cannot hold",
        ),
        pytest.param({"geometry": {"type": "Point"}}, "no coordinates", id="no coordinates"),
        pytest.param({"geometry": {"type": "Point", "coordinates": []}}, "no coordinates", id="empty"),
        pytest.param({"geometry": {"type": "Point", "coordinates": [-105.0]}}, "not a position", id="half a position"),
        pytest.param({"geometry": {"type": "Point", "coordinates": ["-105.0", "39.7"]}}, "not a position", id="text"),
        pytest.param({"geometry": {"type": "Point", "coordinates": [True, 39.7]}}, "not a position", id="a boolean"),
        pytest.param(
            {"geometry": {"type": "Point", "coordinates": [float("nan"), 39.7]}}, "not a position", id="not a number"
        ),
        pytest.param({"geometry": {"type": "Point", "coordinates": [-105.0, 97.0]}}, "not on the globe", id="off it"),
        pytest.param(
            {"geometry": {"type": "Polygon", "coordinates": [-105.0, 39.7]}}, "no coordinates", id="too shallow"
        ),
    ],
)
def test_a_record_that_cannot_be_placed_is_not_resolved(feature: dict[str, Any], problem: str) -> None:
    with pytest.raises(Unresolved, match=problem):
        resolve("geometry", feature)


def test_a_way_that_does_not_exist_is_a_fault_in_the_entry_not_the_source() -> None:
    with pytest.raises(ValueError, match="no resolver is named outline"):
        resolve("outline", {"geometry": {"type": "Point", "coordinates": [-105.0, 39.7]}})


@pytest.mark.parametrize("way", ["outlines", "tile"])
def test_an_area_the_adapter_gives_is_the_records_area_and_without_it_there_is_none(
    registry: Registry, way: str
) -> None:
    mapping = registry["us-usgs-earthquakes"].mapping
    assert mapping is not None
    mapping = dataclasses.replace(mapping, area=way)
    drawn = {"type": "Polygon", "coordinates": [RING]}
    assert place(mapping, {}, drawn, None) == drawn
    with pytest.raises(Unresolved, match="no geometry"):
        place(mapping, {}, None, None)
