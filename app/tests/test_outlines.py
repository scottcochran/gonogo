"""test_outlines.py: the outlines of the countries, and telling what touches an envelope.

The first tests read sources/shapes/countries.geojson as committed. It is
written by scripts/build-shapes.py, which needs the network and so is not
run by scripts/check.sh: these tests are the check on what it wrote.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from agents.sources.outlines import Outlines, OutlinesError, load_outlines
from agents.sources.reached import Unresolved
from agents.sources.registry import Registry
from agents.sources.resolvers import place
from agents.sources.touches import touching
from support import box

# The outlines as committed.


def test_every_country_a_source_may_cover_has_an_outline(registry: Registry, outlines: Outlines) -> None:
    named = {
        code
        for source in registry.asked()
        if source.coverage and source.coverage.kind != "states"
        for code in source.coverage.codes
    }
    assert named
    assert named <= outlines.codes, sorted(named - outlines.codes)


def test_the_codes_are_two_letters_but_for_the_few_a_source_lists_apart(outlines: Outlines) -> None:
    assert len(outlines) == 250
    assert sorted(code for code in outlines.codes if not (len(code) == 2 and code.isalpha() and code.isupper())) == [
        "PT-20"
    ]
    assert {"IC", "GI", "PT-20", "GF", "RE", "XK"} <= outlines.codes


def test_every_position_is_on_the_globe_and_every_ring_is_closed(outlines: Outlines) -> None:
    for code in sorted(outlines.codes):
        outline = outlines.get(code)
        assert outline is not None
        for polygon in outline["coordinates"]:
            for ring in polygon:
                assert len(ring) >= 4, code
                assert ring[0] == ring[-1], code
                for longitude, latitude in ring:
                    assert -180 <= longitude <= 180, code
                    assert -90 <= latitude <= 90, code


def test_the_file_is_one_country_to_a_line_in_the_order_of_the_codes(repository: Path) -> None:
    lines = (repository / "sources" / "shapes" / "countries.geojson").read_text(encoding="utf-8").splitlines()
    codes = [json.loads(line.rstrip(","))["properties"]["code"] for line in lines[1:-1]]
    assert codes == sorted(codes)
    assert len(codes) == 250


@pytest.mark.parametrize(
    ("place_", "codes"),
    [
        pytest.param(box(-9.2, 38.6, -9.0, 38.8), {"PT"}, id="Lisbon"),
        pytest.param(box(-28.8, 38.4, -28.5, 38.7), {"PT", "PT-20"}, id="the Azores, in Portugal and alone"),
        pytest.param(box(-16.7, 28.0, -16.1, 28.6), {"ES", "IC"}, id="Tenerife, in Spain and alone"),
        pytest.param(box(-5.37, 36.11, -5.33, 36.15), {"GI", "ES"}, id="Gibraltar, and the Spain it borders"),
        pytest.param(box(-3.3, 55.9, -3.1, 56.0), {"GB"}, id="Edinburgh, in one outline of four units"),
        pytest.param(box(-52.4, 4.8, -52.2, 5.0), {"GF"}, id="Cayenne, which is not in France's outline"),
        pytest.param(box(44.0, 9.5, 44.2, 9.6), {"SO"}, id="Hargeisa"),
        pytest.param(box(33.3, 35.25, 33.4, 35.35), {"CY"}, id="north of Nicosia"),
        pytest.param(box(-40, 30, -39, 31), set(), id="the middle of the Atlantic"),
        pytest.param(box(178.5, -18.0, 179.5, -16.0), {"FJ"}, id="Fiji, by the 180th meridian"),
    ],
)
def test_a_place_is_in_the_countries_it_should_be(outlines: Outlines, place_: dict[str, Any], codes: set[str]) -> None:
    touches = touching(place_)
    assert {code for code in outlines.codes if touches(outlines.get(code) or {})} == codes


# A file that is wrong.


def write(tmp_path: Path, *features: Any) -> Path:
    path = tmp_path / "countries.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": list(features)}), encoding="utf-8")
    return path


SQUARE = {"type": "MultiPolygon", "coordinates": [[[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]]}


def outline(code: Any, geometry: Any = SQUARE) -> dict[str, Any]:
    return {"type": "Feature", "properties": {"code": code, "name": "Somewhere"}, "geometry": geometry}


def test_a_good_file_is_read(tmp_path: Path) -> None:
    held = load_outlines(write(tmp_path, outline("AA"), outline("BB")))
    assert held.codes == {"AA", "BB"}
    assert held.get("AA") == SQUARE
    assert held.get("ZZ") is None


@pytest.mark.parametrize(
    ("features", "problem"),
    [
        pytest.param([], "no list of features", id="no outline"),
        pytest.param([outline("AA"), outline("AA")], "AA is there twice", id="a code twice"),
        pytest.param([outline(None)], "outline 1 has no code", id="no code"),
        pytest.param([outline("AA", {"type": "Polygon", "coordinates": []})], "AA is not a MultiPolygon", id="a shape"),
        pytest.param(
            [outline("AA", {"type": "MultiPolygon", "coordinates": []})], "AA is not a MultiPolygon", id="empty"
        ),
        pytest.param(["AA"], "outline 1 has no code", id="text"),
    ],
)
def test_a_file_that_is_wrong_is_refused_whole(tmp_path: Path, features: list[Any], problem: str) -> None:
    with pytest.raises(OutlinesError, match=problem):
        load_outlines(write(tmp_path, *features))


def test_a_file_that_is_not_there_or_not_json_is_refused(tmp_path: Path) -> None:
    with pytest.raises(OutlinesError, match=r"countries\.geojson"):
        load_outlines(tmp_path / "countries.geojson")
    (tmp_path / "countries.geojson").write_text("{", encoding="utf-8")
    with pytest.raises(OutlinesError, match=r"countries\.geojson"):
        load_outlines(tmp_path / "countries.geojson")


# Placing a record by the country it names.


def test_a_record_is_placed_by_the_outline_of_its_code(registry: Registry, outlines: Outlines) -> None:
    mapping = registry["ca-travel-advice"].mapping
    assert mapping is not None
    assert place(mapping, {"code": "AL"}, None, outlines) == outlines.get("AL")


@pytest.mark.parametrize(
    ("fields", "problem"),
    [
        ({"code": "ZZ"}, "no outline is kept for ZZ"),
        ({"code": "al"}, "no outline is kept for al"),
        ({"code": None}, "the record names no country"),
        ({"code": 8}, "the record names no country"),
        ({}, "the record names no country"),
    ],
)
def test_a_record_whose_country_has_no_outline_is_not_placed(
    registry: Registry, outlines: Outlines, fields: dict[str, Any], problem: str
) -> None:
    mapping = registry["ca-travel-advice"].mapping
    assert mapping is not None
    with pytest.raises(Unresolved, match=problem):
        place(mapping, fields, None, outlines)


def test_placing_by_country_without_the_outlines_is_the_callers_fault(registry: Registry) -> None:
    mapping = registry["ca-travel-advice"].mapping
    assert mapping is not None
    with pytest.raises(ValueError, match="needs the outlines"):
        place(mapping, {"code": "AL"}, None, None)


# What touches an envelope.


@pytest.mark.parametrize(
    ("geometry", "touches"),
    [
        pytest.param({"type": "Point", "coordinates": [0.5, 0.5]}, True, id="a point inside"),
        pytest.param({"type": "Point", "coordinates": [1, 1]}, True, id="a point on the corner"),
        pytest.param({"type": "Point", "coordinates": [1.001, 1]}, False, id="a point just outside"),
        pytest.param({"type": "LineString", "coordinates": [[-1, 0.5], [2, 0.5]]}, True, id="a line across"),
        pytest.param(
            {"type": "Polygon", "coordinates": [[[-5, -5], [5, -5], [5, 5], [-5, 5], [-5, -5]]]}, True, id="around"
        ),
        pytest.param({"type": "Polygon", "coordinates": [[[2, 2], [3, 2], [3, 3], [2, 3], [2, 2]]]}, False, id="apart"),
        pytest.param(
            {"type": "Polygon", "coordinates": [[[0, 0], [2, 2], [2, 0], [0, 2], [0, 0]]]},
            True,
            id="a ring that crosses itself",
        ),
    ],
)
def test_an_area_touches_the_envelope_if_they_share_a_point(geometry: dict[str, Any], touches: bool) -> None:
    assert touching(box(0, 0, 1, 1))(geometry) is touches
