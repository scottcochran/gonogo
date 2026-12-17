"""geojson.py: read a source that answers with a GeoJSON feature collection.

The access pattern "geojson" (ADR 0022): one request, answered with a
FeatureCollection (RFC 7946). Each feature is one record. Its properties are
the fields the entry's mapping names, and its geometry is its area.

What the entry supplies, and this module does not know:

  - the address, and the parameters sent on every request
  - the names of the parameters that carry the box and the span of time
  - the mapping from a record to the parts of a finding

What this module knows:

  - A box is sent as four numbers of degrees, and a time in UTC to the
    second, written with Z.
  - An answer is understood only if it parses as JSON, is a FeatureCollection
    and has a list of features, each with properties. Anything else is not an
    answer (reached.py).
  - An empty list of features is the source saying there is nothing. No other
    response is.

It asks by a box, or not about an area at all, with one request to one
address. Or it asks by the Weather Service's zones (ADR 0043):

  - The zones the envelope touches are found in the outlines kept in the
    repository. The first two letters of each one's code, a state or a
    marine area, go in the parameter the entry names, in one request. An
    envelope that touches no zone is not asked about, and the source is not
    reached: nothing was said.
  - A record that draws its own area is placed by it. One that does not is
    placed on the zones it names.
  - A zone that is not kept is fetched, from the address the entry names,
    before any record is placed. It must arrive and be the zone asked for,
    with an outline, or the source is not reached. Its response is evidence
    like any other.
  - The first request and the zones fetched are no more than the client's
    manners allow pages, and all within its budget of time.

Or it asks at points (ADR 0047), for a source that forecasts one place at a
time:

  - The points are spread over the envelope, on the land the source speaks
    for (tiles.py). Each is two requests: what the source says of the point,
    and then the address that answer gives.
  - The second answer is one document. The entry's layout takes its records
    out (layouts.py), and each is placed on the square its point stands for.
  - A record about another time than the one asked about is left out. If
    every one is, the forecast does not reach the plan, and the source is
    not reached.
  - A record the entry calls quiet is not a finding. An answer in which every
    record about the time asked is quiet is the source saying there is
    nothing.
  - A point the source says is at sea has no forecast, and is passed over.
    If all are, the source is not reached.

A source that lists its records as points may draw each one's area in an
answer of its own. Every outline is fetched before any record is placed, only
from the address the entry names, and all must arrive (drawn.py).

Asking by the codes of states arrives with the first source that needs it;
until then an entry that asks for one is refused before anything is sent.

How a record becomes a candidate finding is in common.py, and is the same
for every adapter.
"""

import datetime
from collections.abc import Callable, Mapping
from typing import Any

import httpx

from agents.sources import drawn
from agents.sources.adapters import common
from agents.sources.answer import Answer, not_reached
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.fieldmap import map_record
from agents.sources.layouts import LAYOUTS
from agents.sources.mappers import MAPPERS
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import Source
from agents.sources.resolvers import resolve, zones_named
from agents.sources.tiles import Tile, covering

ADAPTER = "geojson"


type Records = list[tuple[Mapping[str, Any], Any]]


def request(
    source: Source,
    envelope: Mapping[str, Any],
    window: Window,
    outlines: Outlines | None = None,
    now: datetime.datetime | None = None,
) -> tuple[str, dict[str, str]]:
    """The address and the parameters of the one request that asks a source
    about an envelope and a span of time.

    Raises ValueError if the entry is not one this adapter can ask. That is a
    fault in the registry or the caller, not a failure of the source. Raises
    NotReached for a source asked by zones and an envelope that touches none.
    """
    return common.named(source, ADAPTER, envelope, window, outlines, now)


def records(fetched: Fetched) -> tuple[Fetched, Records]:
    """One response's features, each as a record and its geometry."""
    return fetched, list(common.of_features(common.features(common.parsed(fetched))))


def missing(source: Source, held: Records, outlines: Outlines) -> list[str]:
    """The zones the records name that are not kept, in order."""
    mapping = common.mapping_of(source)
    wanted: set[str] = set()
    for record, geometry in held:
        if mapping.mapper is not None:
            record, geometry = MAPPERS[mapping.mapper](record, geometry)
        wanted.update(zones_named(mapping, record, geometry))
    return sorted(zone for zone in wanted if outlines.get(zone) is None)


def zone(fetched: Fetched, wanted: str) -> Mapping[str, Any]:
    """The outline of one zone, from the source's own geometry service.
    Raises NotUnderstood if it is not that zone, or has no outline."""
    body = common.parsed(fetched)
    properties = body.get("properties") if isinstance(body, Mapping) else None
    if not isinstance(properties, Mapping) or body.get("type") != "Feature":
        raise NotUnderstood(f"the outline of {wanted} is not a feature")
    if properties.get("id") != wanted.partition("/")[2]:
        raise NotUnderstood(f"the answer for {wanted} is about {properties.get('id')!r}")
    geometry = body.get("geometry")
    if not isinstance(geometry, Mapping) or geometry.get("type") not in ("Polygon", "MultiPolygon"):
        raise NotUnderstood(f"the outline of {wanted} has no area")
    drawn = resolve("geometry", {"geometry": geometry})
    return drawn if drawn["type"] == "MultiPolygon" else {"type": "MultiPolygon", "coordinates": [drawn["coordinates"]]}


def read(
    source: Source, fetched: Fetched, envelope: Mapping[str, Any] | None = None, outlines: Outlines | None = None
) -> Answer:
    """Read one response as the source's answer. Raises NotReached, or one of
    its kinds, if it is not one. Given the envelope, the records of a source
    that answers with everything are set aside where they are about
    somewhere else."""
    mapping = common.mapping_of(source)
    if mapping.nothing != "no-features":
        raise ValueError(f"{source.id}: the {ADAPTER} adapter does not know an empty answer named {mapping.nothing}")
    listed = common.features(common.parsed(fetched))
    return common.answer(
        source, [common.page(source, common.of_features(listed), fetched, outlines=outlines)], envelope
    )


def outline_of(source: Source, record: Mapping[str, Any], geometry: Any) -> tuple[str, tuple[tuple[str, str], ...]]:
    """Where one record's own outline is fetched: the address and the
    parameters. The address is in the record, so it is fetched text: one that
    is not the address the entry names is not followed."""
    _, query = common.entry(source, ADAPTER)
    mapping = common.mapping_of(source)
    if query.outlines is None or mapping.outline is None:
        raise ValueError(f"{source.id} does not say where outlines are fetched from")
    if mapping.mapper is not None:
        record, geometry = MAPPERS[mapping.mapper](record, geometry)
    named = record.get(mapping.outline)
    try:
        url = httpx.URL(named) if isinstance(named, str) else None
    except httpx.InvalidURL:
        url = None
    if url is None or url.fragment or str(url.copy_with(query=None)) != query.outlines.address:
        raise NotUnderstood(f"a record's outline is not where the entry says outlines are: {named!r}")
    return query.outlines.address, tuple(url.params.multi_items())


def _outline_reader(source: Source, parameters: Mapping[str, str]) -> Callable[[Fetched], Mapping[str, Any]]:
    _, query = common.entry(source, ADAPTER)
    without = query.outlines.without if query.outlines is not None else None
    return lambda fetched: drawn.area(common.features(common.parsed(fetched)), without, parameters)


def about_point(source: Source, fetched: Fetched) -> tuple[Mapping[str, Any], str | None]:
    """What a source says of one point, and the address of its forecast.
    None for a point the source says is at sea: it has no forecast there."""
    _, query = common.entry(source, ADAPTER)
    body = common.parsed(fetched)
    properties = body.get("properties") if isinstance(body, Mapping) else None
    if not isinstance(properties, Mapping) or body.get("type") != "Feature":
        raise NotUnderstood("the answer for a point is not a feature with properties")
    if properties.get("type") == "marine":
        return properties, None
    address = properties.get(query.follow or "")
    if not isinstance(address, str) or not address:
        raise NotUnderstood("the source has no forecast for a point")
    return properties, address


def forecast(
    source: Source, fetched: Fetched, tile: Tile, about: Mapping[str, Any], window: Window
) -> tuple[Records, bool]:
    """Read one point's forecast: the records that are findings, each with
    its square, and whether any of the forecast is about the time asked."""
    mapping = common.mapping_of(source)
    if mapping.nothing != "all-quiet" or mapping.layout is None or mapping.quiet is None:
        raise ValueError(f"{source.id} is asked at points, which needs a layout and the values that are quiet")
    body = common.parsed(fetched)
    properties = body.get("properties") if isinstance(body, Mapping) else None
    if not isinstance(properties, Mapping) or body.get("type") != "Feature":
        raise NotUnderstood("the forecast is not a feature with properties")
    laid_out = LAYOUTS[mapping.layout](tile.point, about, properties)
    timely = [record for record in laid_out if _meets(source, record, window)]
    return [(record, tile.geometry()) for record in timely if not mapping.quiet.holds(record)], bool(timely)


def _meets(source: Source, record: Mapping[str, Any], window: Window) -> bool:
    """Whether a record's period shares an instant with the time asked
    about. One with no start or no end is not understood: a forecast with no
    time could be about any."""
    parts = map_record(common.mapping_of(source), record).parts
    if "effective" not in parts or "expires" not in parts:
        raise NotUnderstood("a record of the forecast does not say when it is for")
    begins, ends = (datetime.datetime.fromisoformat(parts[name]) for name in ("effective", "expires"))
    return begins <= window.end and ends >= window.start


def _zone_reader(wanted: str) -> Callable[[Fetched], Mapping[str, Any]]:
    return lambda fetched: zone(fetched, wanted)


class GeoJSON:
    """Asks sources of the "geojson" pattern, through a fetcher."""

    def __init__(self, fetcher: Fetcher, outlines: Outlines | None = None) -> None:
        self._fetcher = fetcher
        self._outlines = outlines

    async def ask(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer:
        """Ask a source about an envelope and a span of time.

        A source that fails is an answer too: one that says it was not
        reached, and why. Only a fault in the entry or the envelope raises.
        """
        access, query = common.entry(source, ADAPTER)
        try:
            if access.area == "point":
                return await self._at_points(source, envelope, window)
            address, parameters = request(source, envelope, window, self._outlines, self._fetcher.clock())
            if access.area == "zones":
                return await self._by_zones(source, envelope, address, parameters)
            if query.outlines is not None:
                return await self._with_outlines(source, envelope, address, parameters)
            return await self._fetcher.fetch(
                source, address, parameters, "json", lambda fetched: read(source, fetched, envelope, self._outlines)
            )
        except NotReached as error:
            return not_reached(source.id, common.problem(error))

    async def _by_zones(
        self, source: Source, envelope: Mapping[str, Any], address: str, parameters: dict[str, str]
    ) -> Answer:
        """Ask once, fetch each zone named that is not kept, then place every
        record. Raises NotReached if any of it fails."""
        _, query = common.entry(source, ADAPTER)
        mapping = common.mapping_of(source)
        if self._outlines is None or query.zones is None or mapping.nothing != "no-features":
            raise ValueError(f"{source.id} is asked by zones, which needs the outlines and a feature collection")
        manners, clock = self._fetcher.manners, self._fetcher.clock
        started = clock()
        fetched, held = await self._fetcher.fetch(source, address, parameters, "json", records)
        wanted = missing(source, held, self._outlines)
        if 1 + len(wanted) > manners.max_pages:
            raise NotReached(
                f"the records name {len(wanted)} zones that are not kept; "
                f"more than {manners.max_pages - 1} are not fetched"
            )
        found: dict[str, Mapping[str, Any]] = {}
        for name in wanted:
            if (clock() - started).total_seconds() > manners.budget_seconds:
                raise NotReached(f"the answer was not whole within {manners.budget_seconds:g} seconds")
            found[name] = await self._fetcher.fetch(
                source, f"{query.zones.address}/{name}", {}, "json", _zone_reader(name)
            )
        outlines = self._outlines.adding(found) if found else self._outlines
        return common.answer(source, [common.page(source, held, fetched, outlines=outlines)], envelope)

    async def _with_outlines(
        self, source: Source, envelope: Mapping[str, Any], address: str, parameters: dict[str, str]
    ) -> Answer:
        """Ask once, fetch the outline of every record, then place them all.
        Raises NotReached if any of it fails."""
        manners, clock = self._fetcher.manners, self._fetcher.clock
        started = clock()
        fetched, held = await self._fetcher.fetch(source, address, parameters, "json", records)
        left = manners.budget_seconds - (clock() - started).total_seconds()
        wanted = [outline_of(source, record, geometry) for record, geometry in held]
        once = list(dict.fromkeys(wanted))
        if 1 + len(once) > manners.max_pages:
            raise NotReached(
                f"the answer has {len(once)} records to draw; more than {manners.max_pages - 1} are not fetched"
            )
        drawings = await common.together(
            [
                self._fetcher.fetch(source, where, dict(asked), "json", _outline_reader(source, dict(asked)))
                for where, asked in once
            ],
            max(left, 0),
        )
        found = dict(zip(once, drawings, strict=True))
        placed = [(record, found[one]) for (record, _), one in zip(held, wanted, strict=True)]
        return common.answer(source, [common.page(source, placed, fetched)], envelope)

    async def _at_points(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer:
        """Ask about each square of the envelope at its point. Raises
        NotReached if any of it fails."""
        access, query = common.entry(source, ADAPTER)
        if self._outlines is None or query.follow is None or len(access.addresses) != 1:
            raise ValueError(
                f"{source.id} is asked at points, which needs one address, what to follow and the outlines"
            )
        manners = self._fetcher.manners
        tiles = covering(envelope, self._outlines.land_touching(envelope, source.coverage), manners.max_points)
        if not tiles:
            raise NotReached("the envelope touches no land this source is asked about")
        asked = await common.together([self._at(source, tile, window) for tile in tiles], manners.budget_seconds)
        given = [one for one in asked if one is not None]
        if not given:
            raise NotReached("every point of the envelope is at sea, where this source has no forecast")
        if not any(timely for _, _, timely in given):
            raise NotReached("the forecast does not reach the time asked about")
        pages: list[common.Page] = []
        for fetched, held, _ in given:
            first = 1 + sum(len(one.findings) for one in pages)
            pages.append(common.page(source, held, fetched, first=first))
        return common.answer(source, pages)

    async def _at(self, source: Source, tile: Tile, window: Window) -> tuple[Fetched, Records, bool] | None:
        """One square: what the source says of its point, and the forecast
        that leads to. None if the source says the point is at sea."""
        access, query = common.entry(source, ADAPTER)
        about, following = await self._fetcher.fetch(
            source, f"{access.addresses[0]}/{tile.point}", {}, "json", lambda fetched: about_point(source, fetched)
        )
        if following is None:
            return None

        def read_forecast(fetched: Fetched) -> tuple[Fetched, Records, bool]:
            held, timely = forecast(source, fetched, tile, about, window)
            return fetched, held, timely

        return await self._fetcher.fetch(source, following, dict(query.fixed), "json", read_forecast)
