"""test_tiles.py: the points a forecast is asked at (ADR 0047).

The whole of the envelope that is land must be in some square, and no more
squares may be asked about than the client allows.
"""

import json
from typing import Any

import pytest
import shapely
from shapely.geometry import LineString, Point, mapping, shape

from agents.sources.outlines import Outlines
from agents.sources.registry import Coverage
from agents.sources.tiles import Tile, covering
from support import box

US = Coverage(kind="countries", codes=("US",))
# Minneapolis to Grand Portage, about 450 km, and 12 km either side.
NORTH_SHORE: dict[str, Any] = json.loads(
    json.dumps(mapping(LineString([(-93.27, 44.98), (-92.1, 46.8), (-89.7, 47.95)]).buffer(0.12)))
)


def test_a_place_inside_one_square_is_asked_about_once(outlines: Outlines) -> None:
    place = box(-92.2, 46.8, -92.1, 46.9)
    (tile,) = covering(place, outlines.land_touching(place, US), 8)
    assert (tile.west, tile.south, tile.side) == (-92.25, 46.75, 0.25)
    assert shape(place).contains(Point(tile.longitude, tile.latitude))
    assert tile.point == f"{round(tile.latitude, 4):g},{round(tile.longitude, 4):g}"


def test_a_long_way_is_covered_by_larger_squares_and_no_land_is_left_out(outlines: Outlines) -> None:
    land = outlines.land_touching(NORTH_SHORE, US)
    tiles = covering(NORTH_SHORE, land, 8)
    assert 4 < len(tiles) <= 8
    (side,) = {tile.side for tile in tiles}
    assert 0.5 < side < 2
    assert len(covering(NORTH_SHORE, land, 1000)) > 8, "the smallest squares would be too many"
    shared = shapely.union_all([shape(dict(one)).intersection(shape(NORTH_SHORE)) for one in land])
    squares = shapely.union_all([shape(tile.geometry()) for tile in tiles])
    assert shared.difference(squares).area == pytest.approx(0, abs=1e-9)
    for tile in tiles:
        point = Point(tile.longitude, tile.latitude)
        assert shape(tile.geometry()).contains(point)
        assert shared.contains(point), "each point is on the way, and on land"


def test_the_same_square_is_used_whatever_the_plan(outlines: Outlines) -> None:
    """The grid is fixed on the globe."""
    one, other = box(-92.2, 46.8, -92.1, 46.9), box(-92.15, 46.8, -92.05, 46.9)
    first, second = (covering(place, outlines.land_touching(place, US), 8) for place in (one, other))
    assert [tile.geometry() for tile in first] == [tile.geometry() for tile in second]


@pytest.mark.parametrize(
    ("envelope", "codes"),
    [
        pytest.param(box(-40, 30, -39, 31), ("US",), id="open sea"),
        pytest.param(box(-87.1, 43.9, -86.9, 44.1), ("US",), id="the middle of Lake Michigan"),
        pytest.param(box(-79.5, 43.6, -79.3, 43.75), ("US",), id="another country"),
        pytest.param(box(-170.8, -14.4, -170.6, -14.2), ("US", "GU"), id="a territory that is not covered"),
        pytest.param(box(-93.35, 44.9, -93.15, 45.05), ("PR",), id="a state, for a source that covers a territory"),
    ],
)
def test_what_is_not_covered_land_has_no_point(
    outlines: Outlines, envelope: dict[str, Any], codes: tuple[str, ...]
) -> None:
    land = outlines.land_touching(envelope, Coverage(kind="countries", codes=codes))
    assert covering(envelope, land, 8) == ()


def test_a_territory_is_covered_by_its_own_code(outlines: Outlines) -> None:
    guam = box(144.7, 13.4, 144.8, 13.5)
    assert outlines.land_touching(guam, US) == ()
    assert covering(guam, outlines.land_touching(guam, Coverage(kind="countries", codes=("GU",))), 8)


def test_land_is_found_only_for_a_coverage_that_lists_countries(outlines: Outlines) -> None:
    with pytest.raises(ValueError, match="lists countries"):
        outlines.land_touching(NORTH_SHORE, Coverage(kind="global", codes=()))


def test_fewer_than_four_points_cannot_be_promised() -> None:
    with pytest.raises(ValueError, match="at least four"):
        covering(box(0, 0, 1, 1), [box(0, 0, 1, 1)], 3)


def test_a_corner_where_four_squares_meet_is_four_points_and_no_more() -> None:
    around = box(-0.1, -0.1, 0.1, 0.1)
    assert len(covering(around, [around], 4)) == 4


@pytest.mark.parametrize(
    ("latitude", "longitude", "written"),
    [(46.85, -92.15, "46.85,-92.15"), (45.0, -93.123456, "45,-93.1235"), (-0.00001, 0.0, "0,0")],
)
def test_a_point_is_written_to_four_decimals_at_most(latitude: float, longitude: float, written: str) -> None:
    assert Tile(west=0, south=0, side=1, longitude=longitude, latitude=latitude).point == written
