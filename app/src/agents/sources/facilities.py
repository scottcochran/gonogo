"""facilities.py: read a facility source (ADR 0021, 0031, 0050).

A facility source lists places: hospitals, shelters, stations. It reports no
hazard, so it has no levels and gives no findings. Its entry has a listing
where another source has a mapping (registry.py), and what comes back is a
list of places, each a kind, a name and a point.

A facility source is asked like any other, through the fetcher: the cache,
the limiter, the breaker and the evidence store are the same (ADR 0022). So
far every facility source is a feature service, and the requests are those
of the arcgis adapter. What differs is the question and the reading:

  - Each layer lists one kind, and is asked about that kind's area: a box
    around everywhere a place of that kind may be and still count. Policy
    sets how far that is, by profile (ADR 0031), and the caller gives the
    areas. A kind the caller gives no area for is not asked about.
  - Every record becomes a place or the whole answer fails. A record with no
    name or no point is not understood. Part of a list is not a list: the
    place left out might be the nearest.
  - A source that says whether a place is open names the values that mean it
    is. A record with any other value fails the answer. A shelter that is
    not open must never be listed, and a value nobody has seen must be
    noticed.

A box has corners, so some places in an answer are farther off than the
area allows. Measuring each and keeping the near ones is the caller's work
(graph/facilities.py).
"""

import datetime
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from agents.sources.adapters import arcgis, common
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import Listing, Source


@dataclass(frozen=True, slots=True)
class Listed:
    """What a facility source answered: its places, or why it was not
    reached. No place is never read as a failure, and a failure never as no
    place."""

    source: str
    reached: bool
    # When this cloud retrieved the answer: its oldest page's time.
    fetched: datetime.datetime | None
    # Each place: its kind, its name, and its point as GeoJSON.
    places: tuple[Mapping[str, Any], ...]
    problem: str | None


@dataclass(frozen=True, slots=True)
class _Page:
    fetched: datetime.datetime
    places: tuple[Mapping[str, Any], ...]
    more: bool


def not_listed(source: str, problem: str) -> Listed:
    return Listed(source=source, reached=False, fetched=None, places=(), problem=problem)


def listing_of(source: Source) -> Listing:
    """How a source's records become facilities. Raises ValueError for a
    source that has no listing: a fault in the caller, not in the source."""
    if source.listing is None:
        raise ValueError(f"{source.id} has no listing")
    return source.listing


def read(source: Source, address: str, fetched: Fetched, first: int = 1) -> _Page:
    """Read one response of one layer as one page of places. `first` is the
    number of its first record in the layer's answer. Raises NotReached, or
    one of its kinds."""
    listing = listing_of(source)
    kind = listing.kind(address)
    features, more = arcgis.features(fetched)
    places = []
    for number, (record, geometry) in enumerate(common.of_features(features, first), first):
        if listing.open is not None and not listing.open.holds(record):
            said = record.get(listing.open.field)
            raise NotUnderstood(f"record {number} has a {listing.open.field} the entry does not know: {said!r}")
        name = record.get(listing.name)
        if not isinstance(name, str) or not name.strip():
            raise NotUnderstood(f"record {number} has no {listing.name}")
        places.append({"kind": kind, "name": " ".join(name.split()), "location": _point(number, geometry)})
    return _Page(fetched=fetched.response.fetched, places=tuple(places), more=more)


def _point(number: int, geometry: Any) -> dict[str, Any]:
    """A record's point, as GeoJSON, to six decimal places: about a tenth of
    a metre. Raises NotUnderstood for anything else."""
    position = geometry.get("coordinates") if isinstance(geometry, Mapping) else None
    if (
        not isinstance(geometry, Mapping)
        or geometry.get("type") != "Point"
        or not isinstance(position, list)
        or len(position) < 2
        or not all(isinstance(value, int | float) and not isinstance(value, bool) for value in position[:2])
        or not all(math.isfinite(value) for value in position[:2])
        or not (-180 <= position[0] <= 180 and -90 <= position[1] <= 90)
    ):
        raise NotUnderstood(f"record {number} has no point on the globe")
    return {"type": "Point", "coordinates": [round(float(position[0]), 6), round(float(position[1]), 6)]}


def _reader(source: Source, address: str, first: int) -> Callable[[Fetched], _Page]:
    def reader(fetched: Fetched) -> _Page:
        return read(source, address, fetched, first)

    return reader


async def ask(fetcher: Fetcher, source: Source, areas: Mapping[str, Mapping[str, Any]]) -> Listed:
    """Ask a facility source for the places of each kind in that kind's
    area, layer by layer and page by page.

    A source that fails is an answer that says it was not reached, and why.
    Only a fault in the entry or an area raises.
    """
    listing = listing_of(source)
    asked = [(address, kind) for address, kind in listing.layers if kind in areas]
    for address, kind in asked:
        arcgis.request(source, address, areas[kind])
    if not asked:
        return not_listed(source.id, "none of its kinds was asked for")
    manners, clock = fetcher.manners, fetcher.clock
    started = clock()
    pages: list[_Page] = []
    try:
        for address, kind in asked:
            offset = 0
            for _ in range(manners.max_pages):
                if (clock() - started).total_seconds() > manners.budget_seconds:
                    raise NotReached(f"the answer was not whole within {manners.budget_seconds:g} seconds")
                where, parameters = arcgis.request(source, address, areas[kind], offset)
                one = await fetcher.fetch(source, where, parameters, "json", _reader(source, address, offset + 1))
                pages.append(one)
                offset += len(one.places)
                if not one.more:
                    break
            else:
                raise NotReached(f"a layer has more than {manners.max_pages} pages; it was not read to its end")
    except NotReached as error:
        return not_listed(source.id, common.problem(error))
    return Listed(
        source=source.id,
        reached=True,
        fetched=min(one.fetched for one in pages),
        places=tuple(place for one in pages for place in one.places),
        problem=None,
    )
