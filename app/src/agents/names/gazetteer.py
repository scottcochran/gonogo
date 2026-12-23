"""gazetteer.py: finds places by name (ADR 0024, 0054).

One SQLite file holds the places of one state, written by build.py. A lookup
returns candidates, each with what it is and where, and the user picks one.
Nothing is picked here, even when one place matches.

Every word given must begin a word of the place's name, its other names, its
county or its state, and one of them must be in a name: "Cook" finds what is
called Cook, not all of Cook County. The exact name comes first, then towns by
population, then the outdoors, then the rest.

A lookup is never logged: it says where someone is going (ADR 0039).
"""

import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self

# No county of Minnesota has more than 18 places of one name, so a name and a
# county reach every one of them.
MOST = 20
# Words past this are not read. No place has so long a name.
MOST_WORDS = 12

_SHORT = {"st": "saint", "mt": "mount", "ft": "fort"}

_MATCHING = """
  FROM words JOIN place ON place.id = words.rowid
  WHERE words MATCH :match
"""
_FIND = f"""
  SELECT place.name, place.kind, place.area, place.lon, place.lat, place.others, place.folded,
    place.town, place.town_m
  {_MATCHING}
  ORDER BY
    CASE
      WHEN place.folded = :asked THEN 0
      WHEN substr(:asked, 1, length(place.folded) + 1) = place.folded || ' ' THEN 1
      WHEN substr(place.folded, 1, length(:asked)) = :asked THEN 2
      ELSE 3
    END,
    place.rank, place.population DESC, place.folded, place.area, place.id
  LIMIT :most
"""


def folded(text: str) -> str:
    """The words of a name, without capitals, accents or punctuation, and
    with the short forms written out."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    words = re.findall(r"[a-z0-9]+", plain.replace("'", ""))
    return " ".join(_SHORT.get(word, word) for word in words)


@dataclass(frozen=True, slots=True)
class Candidate:
    name: str
    kind: str
    area: str
    at: tuple[float, float]
    # The nearest town and how far it is in metres, unless this is one.
    near: tuple[str, int] | None
    # The other name that matched, when the name itself did not.
    also: str | None

    def as_json(self) -> dict[str, Any]:
        found: dict[str, Any] = {"name": self.name, "kind": self.kind, "area": self.area, "at": list(self.at)}
        if self.near is not None:
            found["near"] = {"name": self.near[0], "distance_m": self.near[1]}
        if self.also is not None:
            found["also"] = self.also
        return found


class Gazetteer:
    """The places in one file. Use as `with Gazetteer(path) as names`."""

    def __init__(self, path: Path) -> None:
        if not path.is_file():
            raise FileNotFoundError(f"{path} is missing: run scripts/build-names.sh")
        self._held = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
        try:
            about = json.loads(self._held.execute("SELECT about FROM made").fetchone()[0])
        except (sqlite3.DatabaseError, TypeError) as error:
            self._held.close()
            raise ValueError(f"{path} was not written by scripts/build-names.sh") from error
        self.covers: str = about["covers"]
        # Who made the lists, to credit where a name is offered, and their dates.
        self.sources: list[dict[str, str]] = about["sources"]

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self._held.close()

    def find(self, name: str) -> tuple[list[Candidate], int]:
        """The first places that match, and how many there are."""
        words = folded(name).split()[:MOST_WORDS]
        if not words:
            return [], 0
        # A word is letters and digits only, so none can be read as FTS syntax.
        begins = [f'"{word}"*' for word in words]
        match = f"names : ({' OR '.join(begins)}) AND {' AND '.join(begins)}"
        asked = " ".join(words)
        total: int = self._held.execute(f"SELECT count(*) {_MATCHING}", {"match": match}).fetchone()[0]
        rows = self._held.execute(_FIND, {"match": match, "asked": asked, "most": MOST})
        return [
            Candidate(
                called, kind, area, (lon, lat), (town, town_m) if town else None, _also(words, own, json.loads(others))
            )
            for called, kind, area, lon, lat, others, own, town, town_m in rows
        ], total


def _also(words: list[str], own: str, others: list[str]) -> str | None:
    """The other name that holds the most of the words, when it holds more of
    them than the place's own."""

    def held(text: str) -> int:
        return sum(any(each.startswith(word) for each in text.split()) for word in words)

    best = max(others, key=lambda other: held(folded(other)), default=None)
    return best if best is not None and held(folded(best)) > held(own) else None
