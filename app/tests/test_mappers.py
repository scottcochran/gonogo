"""test_mappers.py: each named mapper lays a record out, and decides no level.

A mapper gives a record plain fields and a geometry (ADR 0022). These tests
hold each to that, on records with the sources' own field names. The whole
path, from a committed response to findings, is in test_recordings.py.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from agents.sources.mappers import _STORM_WORDS, MAPPERS, nhc_outlooks, river_gauges, wildfires
from agents.sources.reached import NotUnderstood
from agents.sources.registry import Registry

LEVELS = {"Minor", "Moderate", "Severe", "Extreme", "Unknown", "Immediate", "Observed", "Likely", "Past"}


def test_the_schema_lists_exactly_the_mappers_there_are(source_schema: Path) -> None:
    schema = json.loads(source_schema.read_text(encoding="utf-8"))
    assert sorted(schema["properties"]["mapping"]["properties"]["mapper"]["enum"]) == sorted(MAPPERS)


def test_a_mapper_is_named_for_its_one_source_or_for_the_format_it_reads(registry: Registry) -> None:
    named: dict[str, list[str]] = {}
    for source in registry.read():
        if source.mapping is not None and source.mapping.mapper is not None:
            named.setdefault(source.mapping.mapper, []).append(source.id)
    assert sorted(named) == sorted(MAPPERS)
    assert named.pop("wzdx") == ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"]
    assert named == {name: [name] for name in named}


# Wildfires.

POINT = {"type": "Point", "coordinates": [-106.4753, 39.1872]}
INCIDENT: dict[str, Any] = {
    "IncidentName": "Example Gulch",
    "IncidentTypeCategory": "WF",
    "IncidentSize": 7359,
    "DiscoveryAcres": 0.1,
    "PercentContained": 40,
    "IncidentShortDescription": "6 Miles W from Sampleton, CO",
    "FireDiscoveryDateTime": 1796774400000,
    "ModifiedOnDateTime_dt": 1796947200000,
}
PERIMETER: dict[str, Any] = {
    "poly_IncidentName": "Example Gulch",
    "poly_GISAcres": 7258.59,
    "attr_IncidentName": "Example Gulch",
    "attr_IncidentTypeCategory": "WF",
    "attr_IncidentSize": 7359,
    "attr_PercentContained": 40,
    "attr_IncidentShortDescription": "6 Miles W from Sampleton, CO",
    "attr_FireDiscoveryDateTime": 1796774400000,
    "attr_ModifiedOnDateTime_dt": 1796947200000,
}


def test_a_fire_is_laid_out_and_keeps_its_geometry() -> None:
    assert wildfires(INCIDENT, POINT) == (
        {
            "headline": "Example Gulch: wildfire, 7,359 acres, 40% contained",
            "place": "6 Miles W from Sampleton, CO",
            "acres": 7359,
            "discovered": 1796774400000,
            "modified": 1796947200000,
        },
        POINT,
    )


def test_both_layers_give_the_same_fields() -> None:
    assert wildfires(PERIMETER, POINT) == wildfires(INCIDENT, POINT)


@pytest.mark.parametrize(
    ("change", "headline", "acres"),
    [
        pytest.param(
            {"IncidentTypeCategory": "RX"}, "Example Gulch: prescribed fire, 7,359 acres, 40% contained", 7359
        ),
        pytest.param(
            {"IncidentTypeCategory": "CX"}, "Example Gulch: complex of fires, 7,359 acres, 40% contained", 7359
        ),
        pytest.param({"IncidentTypeCategory": None}, "Example Gulch: fire, 7,359 acres, 40% contained", 7359),
        pytest.param({"PercentContained": None}, "Example Gulch: wildfire, 7,359 acres", 7359),
        pytest.param({"IncidentSize": 0.25}, "Example Gulch: wildfire, 0 acres, 40% contained", 0.25),
        pytest.param({"IncidentSize": None}, "Example Gulch: wildfire, 40% contained", None, id="no size"),
        pytest.param({"IncidentSize": "big"}, "Example Gulch: wildfire, 40% contained", None, id="a size in words"),
    ],
)
def test_the_headline_says_what_the_record_knows(change: dict[str, Any], headline: str, acres: float | None) -> None:
    fields, _ = wildfires({**INCIDENT, **change}, POINT)
    assert (fields["headline"], fields["acres"]) == (headline, acres)


def test_the_size_at_discovery_never_stands_in_for_the_size() -> None:
    """The fire may have grown. No size is Unknown; a tenth of an acre would
    be Minor."""
    fields, _ = wildfires({**INCIDENT, "IncidentSize": None, "DiscoveryAcres": 0.1}, POINT)
    assert fields["acres"] is None


def test_a_perimeter_with_no_reported_size_gives_the_area_drawn() -> None:
    fields, _ = wildfires({**PERIMETER, "attr_IncidentSize": None}, POINT)
    assert fields["acres"] == 7258.59


@pytest.mark.parametrize("name", [None, "", "   ", 7])
def test_a_fire_with_no_name_is_not_understood(name: Any) -> None:
    with pytest.raises(NotUnderstood, match="a wildfire record has no name"):
        wildfires({**INCIDENT, "IncidentName": name}, POINT)


# River gauges.

GAUGE: dict[str, Any] = {
    "lid": "AKAM5",
    "name": "Mississippi River at Hwy 169 at Champlin",
    "latitude": 45.1916,
    "longitude": -93.3944,
    "status": {
        "observed": {"primary": 4.66, "floodCategory": "no_flooding", "validTime": "2026-12-11T14:30:00Z"},
        "forecast": {"primary": -999, "floodCategory": "fcst_not_current", "validTime": "0001-01-01T00:00:00Z"},
    },
}


def test_a_gauge_is_laid_out_with_what_is_observed_and_a_point() -> None:
    assert river_gauges(GAUGE, None) == (
        {
            "name": "Mississippi River at Hwy 169 at Champlin",
            "category": "no_flooding",
            "observed": "2026-12-11T14:30:00Z",
            "headline": "Mississippi River at Hwy 169 at Champlin: no flooding",
            "link": "https://water.noaa.gov/gauges/AKAM5",
        },
        {"type": "Point", "coordinates": [-93.3944, 45.1916]},
    )


def observed(**status: Any) -> dict[str, Any]:
    return {**GAUGE, "status": {"observed": status}}


@pytest.mark.parametrize(
    ("record", "category", "time", "words"),
    [
        pytest.param(
            observed(floodCategory="major", validTime="2026-12-11T14:30:00Z"),
            "major",
            "2026-12-11T14:30:00Z",
            "major flooding",
        ),
        pytest.param(
            observed(floodCategory="not_defined", validTime="0001-01-01T00:00:00Z"),
            "not_defined",
            None,
            "no flood stage is defined",
            id="the service's way of writing no time",
        ),
        pytest.param(
            observed(floodCategory="some_new_word"),
            "some_new_word",
            None,
            "some new word",
            id="a category nobody has seen",
        ),
        pytest.param(observed(), None, None, "no reading", id="no category"),
        pytest.param({**GAUGE, "status": None}, None, None, "no reading", id="no status"),
        pytest.param(
            {**GAUGE, "status": {"observed": "soon"}}, None, None, "no reading", id="a status that is not an object"
        ),
    ],
)
def test_what_a_gauge_does_not_say_is_left_empty_for_the_table_to_call_unknown(
    record: dict[str, Any], category: str | None, time: str | None, words: str
) -> None:
    fields, _ = river_gauges(record, None)
    assert (fields["category"], fields["observed"]) == (category, time)
    assert fields["headline"] == f"Mississippi River at Hwy 169 at Champlin: {words}"


def test_a_gauge_with_no_position_has_no_geometry_for_the_resolver_to_refuse() -> None:
    assert river_gauges({**GAUGE, "longitude": None}, None)[1] is None


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"lid": None}, "a gauge has no identifier"),
        ({"lid": "../x"}, "a gauge has no identifier"),
        ({"lid": "AK AM5"}, "a gauge has no identifier"),
        ({"name": ""}, "gauge AKAM5 has no name"),
    ],
)
def test_a_gauge_that_cannot_be_named_or_linked_is_not_understood(change: dict[str, Any], problem: str) -> None:
    with pytest.raises(NotUnderstood, match=problem):
        river_gauges({**GAUGE, **change}, None)


# No mapper decides a level.


@pytest.mark.parametrize(("mapper", "record"), [(wildfires, INCIDENT), (river_gauges, GAUGE)])
def test_no_mapper_gives_a_level(mapper: Any, record: dict[str, Any]) -> None:
    fields, _ = mapper(record, POINT)
    assert not {value for value in fields.values() if isinstance(value, str)} & LEVELS


# Hurricanes. Nobody has seen a record arrive: the fields are from the layers' own description.

CONE: dict[str, Any] = {"stormname": "Example", "stormtype": "HU", "basin": "AL", "fcstprd": 72.0, "idp_filedate": 1}
FORMING: dict[str, Any] = {"basin": "Atlantic", "prob2day": "20%", "prob7day": "40%", "idp_filedate": 1}


def test_a_cone_and_an_outlook_are_given_the_same_fields() -> None:
    cone, shape = nhc_outlooks(CONE, POINT)
    assert shape is POINT
    assert (cone["storm"], cone["chance"]) == ("HU", "cone")
    assert cone["headline"] == "Hurricane Example: the area its centre may cross in the next 72 hours"
    forming, _ = nhc_outlooks(FORMING, POINT)
    assert (forming["storm"], forming["chance"]) == ("forming", "40%")
    assert forming["headline"] == "A tropical storm may form here in the next seven days: 40% chance"
    assert cone.keys() == forming.keys()


def test_a_type_of_storm_nobody_has_seen_is_passed_on_for_the_table_to_miss() -> None:
    fields, _ = nhc_outlooks({**CONE, "stormtype": "XX", "fcstprd": None}, POINT)
    assert fields["storm"] == "XX"
    assert fields["headline"] == "XX Example: the area its centre may cross"


@pytest.mark.parametrize(
    ("record", "problem"),
    [({**CONE, "stormname": None}, "a storm has no name"), ({"basin": "AL"}, "neither a storm nor an area")],
)
def test_a_record_that_is_neither_is_not_understood(record: dict[str, Any], problem: str) -> None:
    with pytest.raises(NotUnderstood, match=problem):
        nhc_outlooks(record, POINT)


def test_every_type_of_storm_in_words_has_a_row(registry: Registry) -> None:
    mapping = registry["us-nhc-outlooks"].mapping
    assert mapping is not None
    assert mapping.severity.table is not None
    assert set(mapping.severity.table) == {*_STORM_WORDS, "forming"}
