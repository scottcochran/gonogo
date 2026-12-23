"""build.py: joins the two open lists of place names into one file for one
state (ADR 0054). scripts/build-names.sh fetches them and runs this:

  python -m agents.names.build code <state>
  python -m agents.names.build make <state> <usgs.zip> <geonames.zip> <counties.txt> <out>

GeoNames is the list. A name of the USGS is added when GeoNames has no such
name within SAME_PLACE_M. Names marked historical are left out: the place is
gone. Both lists are read as data, and a row that lacks a name or a position
is passed over.

The kinds are in plain words, for a user to read. The lists have hundreds of
codes; those not named here are called by their broad class.
"""

import csv
import datetime
import io
import json
import math
import sqlite3
import sys
import zipfile
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import shapely

from agents.names.gazetteer import folded

SAME_PLACE_M = 1_000.0
MOST_OTHERS = 40

STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA", "colorado": "CO",
    "connecticut": "CT", "delaware": "DE", "district-of-columbia": "DC", "florida": "FL", "georgia": "GA",
    "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI",
    "minnesota": "MN", "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new-hampshire": "NH", "new-jersey": "NJ", "new-mexico": "NM", "new-york": "NY", "north-carolina": "NC",
    "north-dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
    "rhode-island": "RI", "south-carolina": "SC", "south-dakota": "SD", "tennessee": "TN", "texas": "TX",
    "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA", "west-virginia": "WV",
    "wisconsin": "WI", "wyoming": "WY",
}  # fmt: skip

# How a place ranks among others that match as well: towns, the outdoors and
# ways to travel, the rest, and the areas of local government.
TOWN, OUTDOORS, REST, CIVIL = range(4)

# GeoNames' broad classes, for a code not named below.
CLASSES = {
    "A": ("area of local government", CIVIL),
    "H": ("water", OUTDOORS),
    "L": ("area", OUTDOORS),
    "P": ("town or settlement", TOWN),
    "R": ("road or trail", OUTDOORS),
    "S": ("building or site", REST),
    "T": ("landform", OUTDOORS),
    "V": ("woods or plants", OUTDOORS),
}
CODES = {
    "AIRF": ("airfield", OUTDOORS), "AIRP": ("airport", OUTDOORS), "AIRQ": ("closed airfield", REST),
    "BAY": ("bay", OUTDOORS), "BCH": ("beach", OUTDOORS), "CAPE": ("point of land", OUTDOORS),
    "CH": ("church", REST), "CLF": ("cliff", OUTDOORS), "CMP": ("campground or camp", OUTDOORS),
    "CMTY": ("cemetery", REST), "CNL": ("canal or ditch", REST), "DAM": ("dam", OUTDOORS),
    "FLLS": ("waterfall", OUTDOORS), "FRST": ("forest", OUTDOORS), "HSP": ("hospital or clinic", REST),
    "HTL": ("hotel", REST), "ISL": ("island", OUTDOORS), "LIBR": ("library", REST), "LK": ("lake", OUTDOORS),
    "MALL": ("shopping centre", REST), "MAR": ("marina", OUTDOORS), "MT": ("mountain or hill", OUTDOORS),
    "MUS": ("museum", REST), "PO": ("post office", REST), "PRK": ("park", OUTDOORS), "RDGE": ("ridge", OUTDOORS),
    "RDJCT": ("road junction", OUTDOORS), "RSRT": ("resort", OUTDOORS), "RSV": ("reservoir", OUTDOORS),
    "RESN": ("nature reserve", OUTDOORS), "RESW": ("wildlife reserve", OUTDOORS), "RPDS": ("rapids", OUTDOORS),
    "SCH": ("school", REST), "SPNG": ("spring", OUTDOORS), "STM": ("river or stream", OUTDOORS),
    "SWMP": ("swamp", OUTDOORS), "TOWR": ("tower", REST), "TRL": ("trail", OUTDOORS), "VAL": ("valley", OUTDOORS),
    "BLDG": ("building", REST),
}  # fmt: skip
# Places that are no longer there.
GONE = {"PPLH", "PPLQ", "PPLW"}

# The classes of the USGS.
USGS = {
    "Bay": ("bay", OUTDOORS), "Beach": ("beach", OUTDOORS), "Canal": ("canal or ditch", REST),
    "Cape": ("point of land", OUTDOORS), "Census": ("census area", CIVIL),
    "Civil": ("area of local government", CIVIL), "Cliff": ("cliff", OUTDOORS), "Falls": ("waterfall", OUTDOORS),
    "Island": ("island", OUTDOORS), "Lake": ("lake", OUTDOORS), "Military": ("military site", REST),
    "Populated Place": ("town or settlement", TOWN), "Rapids": ("rapids", OUTDOORS),
    "Reservoir": ("reservoir", OUTDOORS), "Ridge": ("ridge", OUTDOORS), "Spring": ("spring", OUTDOORS),
    "Stream": ("river or stream", OUTDOORS), "Summit": ("mountain or hill", OUTDOORS),
    "Swamp": ("swamp", OUTDOORS), "Valley": ("valley", OUTDOORS),
}  # fmt: skip

SCHEMA = """
CREATE TABLE made (about TEXT NOT NULL);
CREATE TABLE place (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, folded TEXT NOT NULL, others TEXT NOT NULL, kind TEXT NOT NULL,
  rank INTEGER NOT NULL, area TEXT NOT NULL, lon REAL NOT NULL, lat REAL NOT NULL, population INTEGER NOT NULL,
  town TEXT, town_m INTEGER
);
CREATE VIRTUAL TABLE words USING fts5(names, area, content='', prefix='2 3 4');
"""


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    others: tuple[str, ...]
    kind: str
    rank: int
    # The county and the state, for a user, and the state's code to match.
    area: str
    code: str
    at: tuple[float, float]
    population: int = 0


def titled(state: str) -> str:
    return " ".join(word if word == "of" else word.title() for word in state.split("-"))


CODE_OF = {titled(state): code for state, code in STATES.items()}


def geonames(lines: Iterable[str], state: str, counties: dict[str, str]) -> Iterator[Place]:
    """The places of one state in GeoNames' country file."""
    code = STATES[state]
    for line in lines:
        row = line.rstrip("\n").split("\t")
        if len(row) < 15 or row[10] != code or row[7] in GONE or _gone(row[1]):
            continue
        at = _position(row[5], row[4])
        if at is None or not folded(row[1]):
            continue
        kind, rank = CODES.get(row[7]) or CLASSES.get(row[6]) or ("place", REST)
        others = tuple(dict.fromkeys(each for each in row[3].split(",") if folded(each) not in ("", folded(row[1]))))
        area = _area(counties.get(f"US.{code}.{row[11]}"), titled(state))
        yield Place(row[1], others[:MOST_OTHERS], kind, rank, area, code, at, int(row[14] or 0))


def usgs(lines: Iterable[str], counties: dict[str, str]) -> Iterator[Place]:
    """The places in the USGS's file for one state. A few lie over the
    border, on water the state shares, and keep their own state."""
    for row in csv.DictReader(lines, delimiter="|", quoting=csv.QUOTE_NONE):
        code = CODE_OF.get(row["state_name"])
        at = _position(row["prim_long_dec"], row["prim_lat_dec"])
        if code is None or at is None or _gone(row["feature_name"]) or not folded(row["feature_name"]):
            continue
        kind, rank = USGS.get(row["feature_class"], (row["feature_class"].lower(), OUTDOORS))
        area = _area(counties.get(f"US.{code}.{row['county_numeric']}"), row["state_name"])
        yield Place(row["feature_name"], (), kind, rank, area, code, at)


def joined(first: Iterable[Place], second: Iterable[Place]) -> list[Place]:
    """The first list, and what only the second has."""
    places = list(first)
    known: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for place in places:
        known[folded(place.name)].append(place.at)
    return places + [
        place
        for place in second
        if not any(_apart_m(place.at, at) <= SAME_PLACE_M for at in known.get(folded(place.name), ()))
    ]


def towns(places: Sequence[Place]) -> list[tuple[str, int] | None]:
    """The nearest town to each place, and how far it is. It tells two lakes
    of one name in one county apart. A town with no known population is not
    one: the lists call a trailer park a populated place too. A town has none
    itself."""
    known = [place for place in places if _town(place)]
    if not known:
        return [None] * len(places)
    # Near enough over one state: a degree east is taken as long as it is in
    # the middle of it.
    narrow = math.cos(math.radians(sum(town.at[1] for town in known) / len(known)))
    tree = shapely.STRtree(shapely.points([(town.at[0] * narrow, town.at[1]) for town in known]))
    nearest = tree.nearest(shapely.points([(place.at[0] * narrow, place.at[1]) for place in places]))
    return [
        None if _town(place) else (known[index].name, round(_apart_m(place.at, known[index].at)))
        for place, index in zip(places, nearest.tolist(), strict=True)
    ]


def _town(place: Place) -> bool:
    return place.rank == TOWN and place.population > 0


def write(places: Sequence[Place], about: dict[str, object], out: Path) -> int:
    """Writes the file the gazetteer reads. Returns how many places it holds."""
    out.unlink(missing_ok=True)
    held = sqlite3.connect(out)
    try:
        held.executescript(SCHEMA)
        held.execute("INSERT INTO made VALUES (?)", (json.dumps(about, ensure_ascii=False),))
        count = 0
        for count, (place, town) in enumerate(zip(places, towns(places), strict=True), start=1):
            own = folded(place.name)
            others = json.dumps(place.others, ensure_ascii=False)
            held.execute(
                "INSERT INTO place VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (count, place.name, own, others, place.kind, place.rank, place.area, *place.at, place.population)
                + (town or (None, None)),
            )
            names = " ".join([own, *(folded(other) for other in place.others)])
            held.execute(
                "INSERT INTO words (rowid, names, area) VALUES (?, ?, ?)",
                (count, names, f"{folded(place.area)} {place.code.lower()}"),
            )
        held.execute("INSERT INTO words (words) VALUES ('optimize')")
        held.commit()
        held.execute("VACUUM")
    finally:
        held.close()
    return count


def make(state: str, usgs_zip: Path, geonames_zip: Path, counties_txt: Path, out: Path) -> int:
    counties = {
        row[0]: row[1]
        for row in (line.rstrip("\n").split("\t") for line in counties_txt.read_text(encoding="utf-8").splitlines())
        if len(row) > 1 and row[0].startswith("US.")
    }
    with _member(geonames_zip, "US.txt") as (lines, dated):
        first, first_dated = list(geonames(lines, state, counties)), dated
    with _member(usgs_zip, f"Text/DomesticNames_{STATES[state]}.txt") as (lines, dated):
        second, second_dated = list(usgs(lines, counties)), dated
    for name, found in (("GeoNames", first), ("the USGS", second)):
        if not found:
            raise SystemExit(f"{name} gives no places for {titled(state)}")
    about: dict[str, object] = {
        "covers": titled(state),
        "sources": [
            {"name": "GeoNames (CC BY 4.0)", "data_date": first_dated.isoformat()},
            {"name": "U.S. Geological Survey", "data_date": second_dated.isoformat()},
        ],
    }
    return write(joined(first, second), about, out)


class _member:  # noqa: N801 - used as a function
    """One text file in a zip, by lines, and the day it was written."""

    def __init__(self, path: Path, name: str) -> None:
        self._zip = zipfile.ZipFile(path)
        self._name = name

    def __enter__(self) -> tuple[Iterable[str], datetime.date]:
        dated = datetime.date(*self._zip.getinfo(self._name).date_time[:3])
        return io.TextIOWrapper(self._zip.open(self._name), encoding="utf-8-sig", newline="\n"), dated

    def __exit__(self, *_: object) -> None:
        self._zip.close()


def _gone(name: str) -> bool:
    return "(historical)" in name.lower()


def _area(county: str | None, state: str) -> str:
    return f"{county}, {state}" if county else state


def _position(lon: str | None, lat: str | None) -> tuple[float, float] | None:
    """The position, or None. The USGS writes an unknown one as zeros."""
    try:
        at = (float(lon or 0), float(lat or 0))
    except ValueError:
        return None
    return at if at != (0.0, 0.0) and abs(at[0]) <= 180 and abs(at[1]) <= 90 else None


def _apart_m(one: tuple[float, float], other: tuple[float, float]) -> float:
    """How far apart two places are, near enough for a kilometre."""
    east = (one[0] - other[0]) * math.cos(math.radians(one[1]))
    return math.hypot(east, one[1] - other[1]) * 111_195


def main(arguments: list[str]) -> None:
    match arguments:
        case ["code", state] if state in STATES:
            print(STATES[state])  # noqa: T201 - the script reads it
        case ["make", state, *paths] if state in STATES and len(paths) == 4:
            a, b, c, out = map(Path, paths)
            print(f"{make(state, a, b, c, out)} places")  # noqa: T201
        case ["code" | "make", state, *_] if state not in STATES:
            raise SystemExit(f"no such state: {state}. Write it as minnesota or new-mexico")
        case _:
            raise SystemExit("usage: python -m agents.names.build code|make <state> ...")


if __name__ == "__main__":
    main(sys.argv[1:])
