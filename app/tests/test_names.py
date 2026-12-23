"""test_names.py: a place looked up by name (ADR 0024, 0054).

The lists are a few lines of the real ones (tests/names), put in zips as they
are published and joined by the same code scripts/build-names.sh runs.
"""

import sqlite3
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from agents.names import build
from agents.names.gazetteer import MOST, Candidate, Gazetteer, folded

LISTS = Path(__file__).parent / "names"


def zipped(path: Path, name: str, text: str, day: tuple[int, int, int]) -> Path:
    with zipfile.ZipFile(path, "w") as made:
        made.writestr(zipfile.ZipInfo(name, (*day, 3, 51, 0)), text)
    return path


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("names")
    # The USGS file opens with a byte order mark.
    ours = "﻿" + (LISTS / "usgs.txt").read_text(encoding="utf-8")
    usgs = zipped(folder / "usgs.zip", "Text/DomesticNames_MN.txt", ours, (2026, 11, 2))
    theirs = (LISTS / "geonames.txt").read_text(encoding="utf-8")
    geonames = zipped(folder / "geonames.zip", "US.txt", theirs, (2026, 12, 21))
    build.make("minnesota", usgs, geonames, LISTS / "counties.txt", folder / "names.sqlite")
    return folder / "names.sqlite"


@pytest.fixture
def names(built: Path) -> Iterator[Gazetteer]:
    with Gazetteer(built) as held:
        yield held


def called(names: Gazetteer, asked: str) -> list[str]:
    return [each.name for each in names.find(asked)[0]]


def test_the_file_says_what_it_covers_and_whom_to_credit(names: Gazetteer) -> None:
    assert names.covers == "Minnesota"
    assert names.sources == [
        {"name": "GeoNames (CC BY 4.0)", "data_date": "2026-12-21"},
        {"name": "U.S. Geological Survey", "data_date": "2026-11-02"},
    ]


def test_a_town_comes_before_what_is_named_after_it(names: Gazetteer) -> None:
    found, total = names.find("Grand Marais")
    assert total == len(found) == 4, "the USGS's own Grand Marais is the same place"
    assert found[0] == Candidate(
        "Grand Marais", "town or settlement", "Cook County, Minnesota", (-90.33427, 47.75045), None, None
    )
    assert [each.name for each in found[1:]] == ["Grand Marais", "Grand Marais Campground", "City of Grand Marais"]
    assert found[2].kind == "campground or camp"


@pytest.mark.parametrize(
    ("asked", "first"),
    [
        ("grand marais, MN", "Grand Marais"),
        ("Grand Marais, Minnesota", "Grand Marais"),
        ("GRAND  MARAIS!", "Grand Marais"),
        ("Grand Mar", "Grand Marais"),
        ("St. Paul", "Saint Paul"),
        ("Saint Paul airport", "St. Paul Downtown Airport"),
        ("Lac d'Itasca State Park", None),
        ("Itasca State Park", "Itasca State Park"),
        ("Grand Marias", None),
        ("Hennepin", None),
        ("Lutsen, Ramsey County", None),
    ],
)
def test_words_are_matched_in_the_name_the_county_and_the_state(
    names: Gazetteer, asked: str, first: str | None
) -> None:
    found = called(names, asked)
    assert (found[0] if found else None) == first


def test_a_county_narrows_one_name_that_is_many_places(names: Gazetteer) -> None:
    found, total = names.find("Long Lake, Itasca County")
    assert total == 3
    assert {each.area for each in found} == {"Itasca County, Minnesota"}
    # All three are in one county. The nearest town tells them apart.
    towns = [each.near for each in found]
    assert all(town is not None for town in towns)
    assert len(set(towns)) == 3
    lake = next(each for each in found if each.at == (-93.68585, 47.13263))
    assert lake.near is not None
    assert lake.near[0] == "Deer River"
    assert lake.near[1] == pytest.approx(23_700, rel=0.02)


def test_the_usgs_adds_a_name_that_geonames_lacks(names: Gazetteer) -> None:
    assert called(names, "Bde Maka Ska") == ["Bde Maka Ska"]
    assert called(names, "Lake Calhoun") == ["Lake Calhoun"]
    # Found by another name, a place says which.
    [lake] = names.find("Mde Maka Ska")[0]
    assert (lake.name, lake.also) == ("Lake Calhoun", "Mde Maka Ska")
    # A place over the border keeps its own state.
    assert [each.area for each in names.find("Blood Run")[0]] == ["Lyon County, Iowa"]
    assert "Pierce County, Wisconsin" in {each.area for each in names.find("Lake Pepin")[0]}


def test_a_place_that_is_gone_is_left_out(names: Gazetteer) -> None:
    assert "historical" in (LISTS / "geonames.txt").read_text(encoding="utf-8")
    assert "historical" in (LISTS / "usgs.txt").read_text(encoding="utf-8")
    assert called(names, "historical") == []
    assert called(names, "Taconite Harbor") == []


@pytest.mark.parametrize(
    "asked", ["", "   ", "!!!", "ᐊᐃ", '"', "* OR *", "NEAR(a b)", "names : x", "'; DROP TABLE place"]
)
def test_what_is_typed_is_only_ever_words(names: Gazetteer, asked: str) -> None:
    names.find(asked)
    assert called(names, "Lutsen")[0] == "Lutsen"


def test_no_more_than_a_few_are_given_and_the_rest_are_counted(tmp_path: Path) -> None:
    place = build.Place("Mud Lake", (), "lake", build.OUTDOORS, "Cook County, Minnesota", "MN", (-90.0, 47.0))
    build.write([place] * 30, {"covers": "Minnesota", "sources": []}, tmp_path / "names.sqlite")
    with Gazetteer(tmp_path / "names.sqlite") as names:
        found, total = names.find("mud lake")
    assert (len(found), total) == (MOST, 30)
    assert found[0].near is None, "no town is known"


def test_a_list_with_nothing_for_the_state_is_refused(tmp_path: Path) -> None:
    lines = (LISTS / "geonames.txt").read_text(encoding="utf-8")
    header = (LISTS / "usgs.txt").read_text(encoding="utf-8").splitlines()[0]
    usgs = zipped(tmp_path / "usgs.zip", "Text/DomesticNames_MN.txt", header + "\n", (2026, 11, 2))
    geonames = zipped(tmp_path / "geonames.zip", "US.txt", lines, (2026, 12, 21))
    with pytest.raises(SystemExit, match="the USGS gives no places for Minnesota"):
        build.make("minnesota", usgs, geonames, LISTS / "counties.txt", tmp_path / "names.sqlite")
    with pytest.raises(SystemExit, match="no such state"):
        build.main(["code", "Minnesota"])


def test_a_file_that_is_not_the_list_is_refused(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match=r"build-names\.sh"):
        Gazetteer(tmp_path / "none.sqlite")
    (tmp_path / "text.sqlite").write_text("not a database, but long enough to be read as one", encoding="utf-8")
    sqlite3.connect(tmp_path / "other.sqlite").close()
    for name in ("text", "other"):
        with pytest.raises(ValueError, match="was not written by"):
            Gazetteer(tmp_path / f"{name}.sqlite")


def test_names_are_folded() -> None:
    assert folded("Mt. Désor / O'Neill's") == "mount desor oneills"
    assert folded("Ft Snelling") == "fort snelling"
