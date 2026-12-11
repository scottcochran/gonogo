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

Where the file is is the caller's to say, as with the registry.
"""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any


class OutlinesError(Exception):
    """The file of outlines cannot be used."""


class Outlines:
    def __init__(self, outlines: Mapping[str, Mapping[str, Any]]) -> None:
        self._outlines = dict(outlines)

    def get(self, code: str) -> Mapping[str, Any] | None:
        """The outline for a code, as a GeoJSON MultiPolygon, or None."""
        return self._outlines.get(code)

    @property
    def codes(self) -> frozenset[str]:
        return frozenset(self._outlines)

    def __len__(self) -> int:
        return len(self._outlines)


def load_outlines(path: Path) -> Outlines:
    """Read the outlines. Raises OutlinesError if the file is not what
    scripts/build-shapes.py writes."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise OutlinesError(f"{path.name}: {error}") from error
    features = document.get("features") if isinstance(document, Mapping) else None
    if not isinstance(features, list) or not features:
        raise OutlinesError(f"{path.name}: no list of features")
    outlines: dict[str, Mapping[str, Any]] = {}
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
    return Outlines(outlines)
