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
from agents.sources.registry import Coverage, Registry
from agents.sources.resolvers import place
from agents.sources.touches import touching
from support import box

# The outlines as committed.


def countries(outlines: Outlines) -> set[str]:
    """The codes of the countries: a zone's code holds its kind."""
    return {code for code in outlines.codes if "/" not in code}


def test_every_country_a_source_may_cover_has_an_outline(registry: Registry, outlines: Outlines) -> None:
    named = {
        code
        for source in registry.asked()
        if source.coverage and source.coverage.kind not in ("states", "sites")
        for code in source.coverage.codes
    }
    assert named
    assert named <= outlines.codes, sorted(named - outlines.codes)


def test_the_codes_are_two_letters_but_for_the_few_a_source_lists_apart(outlines: Outlines) -> None:
    assert len(countries(outlines)) == 250
    assert sorted(
        code for code in countries(outlines) if not (len(code) == 2 and code.isalpha() and code.isupper())
    ) == ["PT-20"]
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


def test_several_files_are_read_as_one_and_a_code_in_two_is_refused(tmp_path: Path) -> None:
    first = write(tmp_path, outline("AA"))
    second = first.with_name("zones.geojson")
    second.write_text(json.dumps({"type": "FeatureCollection", "features": [outline("forecast/AAZ001")]}))
    held = load_outlines([first, second])
    assert held.codes == {"AA", "forecast/AAZ001"}
    inside = {"type": "Polygon", "coordinates": [[[0.5, 0.5], [0.6, 0.5], [0.6, 0.6], [0.5, 0.5]]]}
    assert held.zones_touching(inside) == ("forecast/AAZ001",), "a country is not a zone"
    second.write_text(json.dumps({"type": "FeatureCollection", "features": [outline("AA")]}))
    with pytest.raises(OutlinesError, match="AA is there twice"):
        load_outlines([first, second])


def test_outlines_added_for_one_answer_leave_those_kept_as_they_were(tmp_path: Path) -> None:
    held = load_outlines(write(tmp_path, outline("AA")))
    more = held.adding({"forecast/BBZ001": SQUARE})
    assert more.get("forecast/BBZ001") == SQUARE
    assert more.get("AA") == SQUARE
    assert held.get("forecast/BBZ001") is None


def test_a_file_that_is_not_there_or_not_json_is_refused(tmp_path: Path) -> None:
    with pytest.raises(OutlinesError, match=r"countries\.geojson"):
        load_outlines(tmp_path / "countries.geojson")
    (tmp_path / "countries.geojson").write_text("{", encoding="utf-8")
    with pytest.raises(OutlinesError, match=r"countries\.geojson"):
        load_outlines(tmp_path / "countries.geojson")


# A source's own names for countries.

LIST = "gov-uk-names"


def names(tmp_path: Path, text: str) -> Outlines:
    (tmp_path / "names.yaml").write_text(text, encoding="utf-8")
    features = (outline(code, shape) for code, shape in (("AA", SQUARE), ("BB", FAR), ("AA-1", SQUARE)))
    return load_outlines(write(tmp_path, *features), {LIST: tmp_path / "names.yaml"})


FAR = {"type": "MultiPolygon", "coordinates": [[[[5, 5], [6, 5], [6, 6], [5, 6], [5, 5]]]]}


def test_a_name_gives_the_outline_of_every_code_it_means(tmp_path: Path) -> None:
    held = names(tmp_path, "# Why this file exists.\n\naland: [AA]\nboth-of-them: [BB, AA-1]\n")
    assert held.names(LIST) == {"aland": ("AA",), "both-of-them": ("BB", "AA-1")}
    assert held.named(LIST, "aland") == SQUARE
    assert held.named(LIST, "both-of-them") == {
        "type": "MultiPolygon",
        "coordinates": [*FAR["coordinates"], *SQUARE["coordinates"]],
    }
    assert held.named(LIST, "nowhere") is None
    assert held.named(LIST, "AA") is None, "a code is not a name"


def test_a_part_drawn_in_two_outlines_is_kept_once(tmp_path: Path) -> None:
    held = names(tmp_path, "one-place: [AA, AA-1]\n")
    assert held.named(LIST, "one-place") == SQUARE


def test_the_codes_themselves_are_a_list_that_needs_no_file(tmp_path: Path) -> None:
    held = load_outlines(write(tmp_path, outline("AA")))
    assert held.named("iso-3166-1-alpha-2", "AA") == SQUARE
    assert held.named("iso-3166-1-alpha-2", "ZZ") is None


def test_a_list_nobody_read_is_the_callers_fault(tmp_path: Path) -> None:
    held = load_outlines(write(tmp_path, outline("AA")))
    with pytest.raises(ValueError, match="no code list named gov-uk-names was read"):
        held.names(LIST)
    with pytest.raises(ValueError, match="no code list named gov-uk-names was read"):
        held.named(LIST, "aland")


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        pytest.param("", "no name", id="empty"),
        pytest.param("# Only a comment.\n", "no name", id="a comment and no row"),
        pytest.param("aland: [AA]\naland: [BB]\n", "aland is there twice", id="a name twice"),
        pytest.param("aland: [AA]\nbland: [AA]\n", "AA is under aland and bland", id="a code under two names"),
        pytest.param("aland: [AA, AA]\n", "AA is under aland and aland", id="a code twice in one row"),
        pytest.param("aland: [ZZ]\n", "aland means ZZ, which has no outline", id="a code with no outline"),
        pytest.param("aland: []\n", "line 1 is not a name and its codes", id="no code"),
        pytest.param("aland: AA\n", "line 1 is not a name and its codes", id="a code and no list"),
        pytest.param("Aland: [AA]\n", "line 1 is not a name and its codes", id="a capital"),
        pytest.param("a/../land: [AA]\n", "line 1 is not a name and its codes", id="a name that is a path"),
        pytest.param("aland: [AA]\n  bland: [BB]\n", "line 2 is not a name and its codes", id="a row set in"),
        pytest.param("aland: [AA] # home\n", "line 1 is not a name and its codes", id="a comment after a row"),
        pytest.param("aland:\n  - AA\n", "line 1 is not a name and its codes", id="YAML of another shape"),
    ],
)
def test_a_code_list_that_is_wrong_is_refused_whole(tmp_path: Path, text: str, problem: str) -> None:
    with pytest.raises(OutlinesError, match=problem):
        names(tmp_path, text)


def test_a_code_list_that_is_not_there_is_refused(tmp_path: Path) -> None:
    with pytest.raises(OutlinesError, match=r"missing\.yaml"):
        load_outlines(write(tmp_path, outline("AA")), {LIST: tmp_path / "missing.yaml"})


# The United Kingdom's names, as committed.


def test_every_outline_is_under_one_name_or_left_out_of_the_coverage(registry: Registry, outlines: Outlines) -> None:
    """So no part of what the source covers is a place it is never asked about."""
    source = registry["uk-fcdo-travel-advice"]
    assert source.coverage is not None
    assert source.coverage.kind == "world_except"
    rows = outlines.names(LIST)
    named = [code for codes in rows.values() for code in codes]
    assert len(named) == len(set(named)) == 231
    assert len(rows) == 226
    assert set(named) | set(source.coverage.codes) == countries(outlines)
    assert not set(named) & set(source.coverage.codes)


def test_a_country_with_a_part_drawn_apart_is_one_outline_with_no_part_twice(outlines: Outlines) -> None:
    for name, alone in (("portugal", "PT-20"), ("spain", "IC")):
        joined = outlines.named(LIST, name)
        assert joined is not None
        parts = joined["coordinates"]
        assert all(parts.count(part) == 1 for part in parts), name
        assert all(part in parts for part in (outlines.get(alone) or {})["coordinates"]), name
    assert touching(box(-25.9, 37.6, -25.1, 37.95))(outlines.named(LIST, "portugal") or {}), "the Azores"
    assert touching(box(-9.3, 38.6, -9.0, 38.9))(outlines.named(LIST, "portugal") or {}), "Lisbon"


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


# Placing a record by the whole of what its source covers.


def test_a_record_is_placed_by_every_country_its_source_covers(registry: Registry, outlines: Outlines) -> None:
    source = registry["us-dhs-ntas"]
    assert source.mapping is not None
    assert source.coverage is not None
    area = place(source.mapping, {}, None, outlines, source.coverage)
    assert area["type"] == "MultiPolygon"
    parts = [part for code in source.coverage.codes for part in (outlines.get(code) or {})["coordinates"]]
    assert area["coordinates"] == parts
    assert len(source.coverage.codes) == 6


def test_the_whole_of_a_coverage_touches_what_any_of_its_countries_does(registry: Registry, outlines: Outlines) -> None:
    source = registry["us-dhs-ntas"]
    assert source.mapping is not None
    area = place(source.mapping, {}, None, outlines, source.coverage)
    assert touching(box(-83, 27, -80, 29))(area), "Florida"
    assert touching(box(144.6, 13.2, 145.0, 13.7))(area), "Guam"
    assert touching(box(-66.5, 18.0, -66.0, 18.5))(area), "Puerto Rico"
    assert not touching(box(-40, 30, -39, 31))(area), "the Atlantic"
    assert not touching(box(-99.3, 19.2, -99.0, 19.6))(area), "Mexico City"


@pytest.mark.parametrize(
    ("coverage", "problem"),
    [
        pytest.param(None, "only where it lists countries", id="no coverage"),
        pytest.param(Coverage(kind="global", codes=()), "only where it lists countries", id="everywhere"),
        pytest.param(Coverage(kind="world_except", codes=("US",)), "only where it lists countries", id="the rest"),
        pytest.param(Coverage(kind="states", codes=("US-WA",)), "only where it lists countries", id="states"),
        pytest.param(Coverage(kind="countries", codes=("US", "ZZ")), "no outline is kept for ZZ", id="no outline"),
    ],
)
def test_a_coverage_that_cannot_be_drawn_is_a_fault_in_the_registry_not_the_source(
    registry: Registry, outlines: Outlines, coverage: Coverage | None, problem: str
) -> None:
    mapping = registry["us-dhs-ntas"].mapping
    assert mapping is not None
    with pytest.raises(ValueError, match=problem):
        place(mapping, {}, None, outlines, coverage)


def test_placing_by_coverage_without_the_outlines_is_the_callers_fault(registry: Registry) -> None:
    source = registry["us-dhs-ntas"]
    assert source.mapping is not None
    with pytest.raises(ValueError, match="needs the outlines"):
        place(source.mapping, {}, None, None, source.coverage)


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
