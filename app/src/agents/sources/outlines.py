"""outlines.py: the outline of a country, by its code.

Some sources name a country and draw nothing (ADR 0021). The outlines are
kept in the repository, in sources/shapes/countries.geojson, written by
scripts/build-shapes.py from Natural Earth. This module reads that file and
gives the outline for a code.

The file is checked as it is read: a collection of features, each with a
code that appears once and a MultiPolygon. A file that is wrong is refused
whole, like a registry that is wrong: with half the outlines, half the
countries would be records that cannot be placed, and the cause would be
far from the symptom.

The outlines of the Weather Service's zones are kept the same way, in three
more files written by scripts/build-zones.py (ADR 0043). A zone's code is its
kind and its code as the alerts name it, such as forecast/MNZ060, so it
cannot be taken for a country's. The zones an envelope touches are found
here, from an index built the first time it is asked for.

The outlines of the national parks are kept the same way, written by
scripts/build-parks.py (ADR 0049). A park's code is "park/" and its code as
the alerts name it, such as park/yell. A source that speaks only for sites is
asked about the ones an envelope touches, and its records name no place in
words, so a site's own name is kept with its outline.

Some sources name a country in words of their own and give no code. Each
such source has a code list beside the outlines: a file of its names, and
the codes of the outlines each name means. A name that means several is
given all of them as one outline.

A code list is YAML of one shape, a name and its codes to a line:

  cote-d-ivoire: [CI]
  spain: [ES, IC]

It is read line by line, and no other YAML is accepted: a name written
twice is then seen, where a YAML reader would keep the last and say nothing.
A list that is wrong is refused whole, like the outlines.

Where the files are is the caller's to say, as with the registry.
"""

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import shapely
from shapely.geometry import shape

from agents.sources.registry import Coverage


class OutlinesError(Exception):
    """The file of outlines cannot be used."""


# The codes of ISO 3166-1, two letters. The outlines are kept under them.
ISO = "iso-3166-1-alpha-2"

# The places the Weather Service has counties for that are not in the country
# US: each has an ISO 3166-1 code of its own, and the service uses the same one.
# A state's code can be a country's too, such as PA, so the list is written out.
_TERRITORIES = frozenset({"AS", "FM", "GU", "MH", "MP", "PR", "PW", "VI"})

# The kinds of the Weather Service's zones, as an alert names them (ADR 0043).
ZONE_KINDS = ("forecast", "fire", "county")

# One row of a code list. A name is a part of an address, so it is lower
# case letters, digits and hyphens, and nothing else.
_ROW = re.compile(r"([a-z0-9]+(?:-[a-z0-9]+)*): \[([A-Z0-9-]+(?:, [A-Z0-9-]+)*)\]")


class Outlines:
    def __init__(
        self,
        outlines: Mapping[str, Mapping[str, Any]],
        names: Mapping[str, Mapping[str, tuple[str, ...]]] | None = None,
        called: Mapping[str, str] | None = None,
    ) -> None:
        self._outlines = dict(outlines)
        self._called = dict(called or {})
        self._names = {listed: dict(rows) for listed, rows in (names or {}).items()}
        # A name that means several outlines has them joined once, here.
        self._joined = {
            (listed, name): self._join(codes)
            for listed, rows in self._names.items()
            for name, codes in rows.items()
            if len(codes) > 1
        }
        self._index: tuple[shapely.STRtree, tuple[str, ...]] | None = None

    def adding(self, more: Mapping[str, Mapping[str, Any]]) -> "Outlines":
        """These outlines, and more: zones fetched for one answer. The
        outlines kept are not changed."""
        made = Outlines.__new__(Outlines)
        made._outlines = {**self._outlines, **more}
        made._called = self._called
        made._names = self._names
        made._joined = self._joined
        made._index = None
        return made

    def zones_touching(self, envelope: Mapping[str, Any]) -> tuple[str, ...]:
        """The kept zones that share a point with an envelope, in order."""
        return self._touching(envelope, ZONE_KINDS)

    def sites_touching(self, envelope: Mapping[str, Any], kind: str) -> tuple[str, ...]:
        """The codes of the kept sites of one kind that share a point with an
        envelope, in order: yell, for park/yell."""
        return tuple(code.partition("/")[2] for code in self._touching(envelope, (kind,)))

    def called(self, code: str) -> str | None:
        """The name kept with an outline, or None."""
        return self._called.get(code)

    def _touching(self, envelope: Mapping[str, Any], kinds: Sequence[str]) -> tuple[str, ...]:
        """The outlines of some kinds that share a point with an envelope."""
        if self._index is None:
            codes = tuple(sorted(code for code in self._outlines if "/" in code))
            self._index = (shapely.STRtree([shape(dict(self._outlines[code])) for code in codes]), codes)
        tree, codes = self._index
        area = shape(dict(envelope))
        if not area.is_valid:
            area = shapely.make_valid(area)
        touched = (codes[found] for found in tree.query(area, predicate="intersects"))
        return tuple(sorted(code for code in touched if code.partition("/")[0] in kinds))

    def land_touching(self, envelope: Mapping[str, Any], coverage: Coverage | None) -> tuple[Mapping[str, Any], ...]:
        """The land an envelope touches that a source covers, as the outlines
        of the Weather Service's counties (ADR 0043, 0047). A county's code
        begins with its state, or with the code of its territory."""
        if coverage is None or coverage.kind != "countries":
            raise ValueError("land is found for a coverage that lists countries")

        def covered(zone: str) -> bool:
            state = zone.partition("/")[2][:2]
            return (state if state in _TERRITORIES else "US") in coverage.codes

        return tuple(
            self._outlines[zone]
            for zone in self.zones_touching(envelope)
            if zone.startswith("county/") and covered(zone)
        )

    def within_states(self, envelope: Mapping[str, Any], states: Sequence[str]) -> bool:
        """Whether an envelope lies wholly in some states, such as US-MN, by
        the outlines of the counties (ADR 0021, 0043). It must touch a county
        of theirs, and none of another state's, and no other country. Near a
        border the outlines may say it does not when it does."""
        touched = {zone.partition("/")[2][:2] for zone in self.zones_touching(envelope) if zone.startswith("county/")}
        if not touched or not touched <= {code.removeprefix("US-") for code in states if code.startswith("US-")}:
            return False
        area = shape(dict(envelope))
        area = area if area.is_valid else shapely.make_valid(area)
        return not any(
            shapely.intersects(shape(dict(outline)), area)
            for code, outline in self._outlines.items()
            if len(code) == 2 and code != "US"
        )

    def get(self, code: str) -> Mapping[str, Any] | None:
        """The outline for a code, as a GeoJSON MultiPolygon, or None."""
        return self._outlines.get(code)

    def names(self, listed: str) -> Mapping[str, tuple[str, ...]]:
        """A source's own names for places, and the codes each one means.
        Raises ValueError if no code list of that name was read: a fault in
        the caller, not in a source."""
        if listed not in self._names:
            raise ValueError(f"no code list named {listed} was read")
        return self._names[listed]

    def named(self, listed: str, name: str) -> Mapping[str, Any] | None:
        """The outline of the place a code list calls by this name, or
        None. Every outline the name means, as one MultiPolygon."""
        if listed == ISO:
            return self.get(name)
        codes = self.names(listed).get(name)
        if codes is None:
            return None
        return self._outlines[codes[0]] if len(codes) == 1 else self._joined[listed, name]

    def _join(self, codes: tuple[str, ...]) -> Mapping[str, Any]:
        """Several outlines as one. A part drawn in two of them, as the
        Azores are in Portugal and alone, is kept once."""
        parts: list[Any] = []
        for code in codes:
            parts.extend(part for part in self._outlines[code]["coordinates"] if part not in parts)
        return {"type": "MultiPolygon", "coordinates": parts}

    @property
    def codes(self) -> frozenset[str]:
        return frozenset(self._outlines)

    def __len__(self) -> int:
        return len(self._outlines)


def _names(path: Path, outlines: Mapping[str, Any]) -> dict[str, tuple[str, ...]]:
    """Read one code list. Every code in it must have an outline, and be
    under one name only: a place with two names would be asked about twice."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError) as error:
        raise OutlinesError(f"{path.name}: {error}") from error
    rows: dict[str, tuple[str, ...]] = {}
    under: dict[str, str] = {}
    for number, line in enumerate(lines, 1):
        if not line.strip() or line.startswith("#"):
            continue
        row = _ROW.fullmatch(line)
        if row is None:
            raise OutlinesError(f"{path.name}: line {number} is not a name and its codes")
        name, codes = row[1], tuple(row[2].split(", "))
        if name in rows:
            raise OutlinesError(f"{path.name}: {name} is there twice")
        for code in codes:
            if code not in outlines:
                raise OutlinesError(f"{path.name}: {name} means {code}, which has no outline")
            if code in under:
                raise OutlinesError(f"{path.name}: {code} is under {under[code]} and {name}")
            under[code] = name
        rows[name] = codes
    if not rows:
        raise OutlinesError(f"{path.name}: no name")
    return rows


def load_outlines(paths: Path | Sequence[Path], names: Mapping[str, Path] | None = None) -> Outlines:
    """Read the outlines, from one file or several, and each code list
    given by its name. Raises OutlinesError if a file of outlines is not what
    the scripts that build them write, a code is in two files, or a code list
    is not a name and its codes to a line."""
    outlines: dict[str, Mapping[str, Any]] = {}
    called: dict[str, str] = {}
    for path in [paths] if isinstance(paths, Path) else paths:
        _read(path, outlines, called)
    return Outlines(outlines, {listed: _names(where, outlines) for listed, where in (names or {}).items()}, called)


def _read(path: Path, outlines: dict[str, Mapping[str, Any]], called: dict[str, str]) -> None:
    """Read one file of outlines, and their names, into those read so far."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise OutlinesError(f"{path.name}: {error}") from error
    features = document.get("features") if isinstance(document, Mapping) else None
    if not isinstance(features, list) or not features:
        raise OutlinesError(f"{path.name}: no list of features")
    for number, feature in enumerate(features, 1):
        properties = feature.get("properties") if isinstance(feature, Mapping) else None
        geometry = feature.get("geometry") if isinstance(feature, Mapping) else None
        code = properties.get("code") if isinstance(properties, Mapping) else None
        if not isinstance(code, str) or not code:
            raise OutlinesError(f"{path.name}: outline {number} has no code")
        if code in outlines:
            raise OutlinesError(f"{path.name}: {code} is there twice")
        if (
            not isinstance(geometry, Mapping)
            or geometry.get("type") != "MultiPolygon"
            or not isinstance(geometry.get("coordinates"), list)
            or not geometry["coordinates"]
        ):
            raise OutlinesError(f"{path.name}: {code} is not a MultiPolygon")
        outlines[code] = geometry
        name = properties.get("name") if isinstance(properties, Mapping) else None
        if isinstance(name, str) and name.strip():
            called[code] = name
