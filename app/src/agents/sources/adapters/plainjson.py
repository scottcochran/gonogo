"""plainjson.py: read a source that answers with JSON of its own shape.

The access pattern "json" (ADR 0022): one request, answered with one JSON
object that holds the records under a name of the source's choosing. The
entry's mapping says which name. Each record is an object. The records are a
list, or an object with one record under each key, in the order written: a
file of every country keyed by its code is the second kind.

What this module knows:

  - An answer is understood only if it parses as JSON, is an object, and
    holds the records under the name the entry gives, each one an object.
    Anything else is not an answer (reached.py). A service that answers an
    error in JSON has no records there, so it is never read as nothing.
  - No record there, in a list or an object that is empty, is the source
    saying there is nothing. No other response is.

A record of this pattern has no geometry of its own, as a GeoJSON feature
has. A source whose records hold a position names a mapper that makes one
(mappers.py).

It asks like the geojson adapter: by a box whose parameters the entry names,
or not about an area at all, with one request to one address.

Or it asks by country. A source with a page for each country is asked once
for each country the envelope touches: the address, and then the source's
name for the country (ADR 0022). Each answer is one record, the whole of it,
and such a source never says there is nothing. What this module knows of it:

  - Every page asked for must arrive and be read, or the source is not
    reached. Part of an answer is not an answer.
  - A page must be about the country it was asked for. A page about
    somewhere else would leave that country with no advice, and look whole.
  - An envelope that touches no country the source names is not asked
    about. Nothing was said, so the source is not reached: it is never
    "nothing found". Whether the source covers the envelope is worked out
    elsewhere.
  - No more countries are asked about than the client's manners allow
    pages, and all within its budget of time.

Or it asks about the sites the envelope touches (ADR 0049), such as the
national parks, for a source that speaks for those and nowhere else:

  - The sites are found in the outlines kept in the repository. Their codes go
    in the parameter the entry names, joined by commas, in one request. An
    envelope that touches none is not asked about, and the source is not
    reached.
  - Each record says which site it is about, and is placed on the whole of
    it. One about a site that was not asked about is not understood.

Or it asks at points (ADR 0047), for a source that answers about one place at
a time. The points are those a forecast is asked at (tiles.py), and each is
one request, with the point in the parameters the entry names:

  - The entry's layout takes the records out (layouts.py). A point the source
    says it has nothing to say of gives no record, and is passed over. If
    every point is, the source is not reached.
  - The same record given for several squares is one record, on all of them: a
    monitor answers for every point near it.
  - A record the entry calls quiet is not a finding. If all are, that is the
    source saying there is nothing.

Where the entry names the property that says how many records there are, an
answer that holds another number was cut off, and is not an answer.

The module is not named json.py: that is the standard library's name.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from agents.sources.adapters import common
from agents.sources.answer import Answer, not_reached
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.layouts import LAYOUTS
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import Source
from agents.sources.tiles import Tile, covering

ADAPTER = "json"


def request(source: Source, envelope: Mapping[str, Any], window: Window) -> tuple[str, dict[str, str]]:
    """The address and the parameters of the one request. Raises ValueError
    if the entry is not one this adapter can ask."""
    return common.named(source, ADAPTER, envelope, window)


def requests(
    source: Source, envelope: Mapping[str, Any], window: Window, outlines: Outlines | None
) -> list[tuple[str, str, dict[str, str]]]:
    """For a source asked by country: the name, the address and the
    parameters of each request. Raises ValueError if the entry is not one
    this adapter can ask that way."""
    return common.by_country(source, ADAPTER, envelope, window, outlines)


def read_one(source: Source, fetched: Fetched, name: str, number: int, outlines: Outlines | None) -> common.Page:
    """Read one response that is one record, about the country asked for by
    this name. Raises NotReached, or one of its kinds, if it is not that."""
    mapping = common.mapping_of(source)
    if mapping.nothing != "never" or mapping.code_list is None or outlines is None:
        raise ValueError(f"{source.id}: the {ADAPTER} adapter reads one record only where it is placed by a country")
    body = common.parsed(fetched)
    if not isinstance(body, Mapping):
        raise NotUnderstood("the body is not an object")
    one = common.page(source, [(body, None)], fetched, first=number, outlines=outlines)
    if one.findings[0]["area"]["geometry"] != outlines.named(mapping.code_list, name):
        raise NotUnderstood(f"the answer for {name} is about somewhere else")
    return one


def _reader(source: Source, name: str, number: int, outlines: Outlines | None) -> Callable[[Fetched], common.Page]:
    return lambda fetched: read_one(source, fetched, name, number, outlines)


def read(
    source: Source, fetched: Fetched, envelope: Mapping[str, Any] | None = None, outlines: Outlines | None = None
) -> Answer:
    """Read one response as the source's answer. Raises NotReached, or one of
    its kinds, if it is not one. Given the envelope, the records of a source
    that answers with everything are set aside where they are about
    somewhere else."""
    one = common.page(source, ((record, None) for record in listed(source, fetched)), fetched, outlines=outlines)
    return common.answer(source, [one], envelope)


def listed(source: Source, fetched: Fetched) -> Sequence[Mapping[str, Any]]:
    """The records of one response, under the name the entry gives."""
    mapping = common.mapping_of(source)
    if mapping.records is None or mapping.nothing != "no-records":
        raise ValueError(f"{source.id}: the {ADAPTER} adapter needs the name of the list of records")
    body = common.parsed(fetched)
    if not isinstance(body, Mapping):
        raise NotUnderstood("the body is not an object")
    held = body.get(mapping.records)
    if isinstance(held, Mapping):
        found = list(held.values())
    elif isinstance(held, list):
        found = held
    else:
        raise NotUnderstood(f"the body has no list named {mapping.records}")
    for number, record in enumerate(found, 1):
        if not isinstance(record, Mapping):
            raise NotUnderstood(f"record {number} is not an object")
    if mapping.total is not None and str(body.get(mapping.total)) != str(len(found)):
        raise NotUnderstood(f"the source has {body.get(mapping.total)!r} records, and sent {len(found)}")
    return found


def about_sites(source: Source, fetched: Fetched, kind: str, asked: Sequence[str], outlines: Outlines) -> Answer:
    """Read one response whose records are each about one of the sites asked
    about. The site's own name joins the record as "site": the source gives
    its code alone."""
    _, query = common.entry(source, ADAPTER)
    if query.sites is None:
        raise ValueError(f"{source.id} does not say which field names a record's site")
    placed: list[tuple[Mapping[str, Any], Any]] = []
    for record in listed(source, fetched):
        code = record.get(query.sites.field)
        if code not in asked:
            raise NotUnderstood(f"a record is about a site that was not asked about: {code!r}")
        outline = f"{kind}/{code}"
        placed.append(({**record, "site": outlines.called(outline)}, outlines.get(outline)))
    return common.answer(source, [common.page(source, placed, fetched)])


def readings(source: Source, fetched: Fetched, tile: Tile) -> Sequence[Mapping[str, Any]]:
    """The records of one point's answer."""
    mapping = common.mapping_of(source)
    if mapping.nothing != "all-quiet" or mapping.layout is None or mapping.quiet is None:
        raise ValueError(f"{source.id} is asked at points, which needs a layout and the values that are quiet")
    return LAYOUTS[mapping.layout](tile.point, {}, common.parsed(fetched))


def on_squares(tiles: Sequence[Tile]) -> dict[str, Any]:
    """Several squares as one area."""
    if len(tiles) == 1:
        return tiles[0].geometry()
    return {"type": "MultiPolygon", "coordinates": [tile.geometry()["coordinates"] for tile in tiles]}


class PlainJSON:
    """Asks sources of the "json" pattern, through a fetcher."""

    def __init__(self, fetcher: Fetcher, outlines: Outlines | None = None) -> None:
        self._fetcher = fetcher
        self._outlines = outlines

    async def ask(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer:
        """Ask a source about an envelope and a span of time. A source that
        fails is an answer that says it was not reached, and why."""
        access, _ = common.entry(source, ADAPTER)
        if access.area == "countries":
            return await self._by_country(source, envelope, window)
        if access.area in ("sites", "point"):
            ask = self._about_sites if access.area == "sites" else self._at_points
            try:
                return await ask(source, envelope)
            except NotReached as error:
                return not_reached(source.id, common.problem(error))
        address, parameters = request(source, envelope, window)
        try:
            return await self._fetcher.fetch(
                source, address, parameters, "json", lambda fetched: read(source, fetched, envelope, self._outlines)
            )
        except NotReached as error:
            return not_reached(source.id, common.problem(error))

    async def _by_country(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer:
        """Ask about each country the envelope touches, one after another."""
        asked = requests(source, envelope, window, self._outlines)
        manners, clock = self._fetcher.manners, self._fetcher.clock
        started = clock()
        pages: list[common.Page] = []
        try:
            if not asked:
                raise NotReached("the envelope touches no country this source is asked about")
            if len(asked) > manners.max_pages:
                raise NotReached(
                    f"the envelope touches {len(asked)} countries; more than {manners.max_pages} are not asked about"
                )
            for number, (name, address, parameters) in enumerate(asked, 1):
                if (clock() - started).total_seconds() > manners.budget_seconds:
                    raise NotReached(f"the answer was not whole within {manners.budget_seconds:g} seconds")
                reader = _reader(source, name, number, self._outlines)
                pages.append(await self._fetcher.fetch(source, address, parameters, "json", reader))
        except NotReached as error:
            return not_reached(source.id, common.problem(error))
        return common.answer(source, pages)

    async def _about_sites(self, source: Source, envelope: Mapping[str, Any]) -> Answer:
        """Ask once about every site the envelope touches. Raises NotReached
        if it touches none, or the answer cannot be read."""
        access, query = common.entry(source, ADAPTER)
        coverage, outlines = source.coverage, self._outlines
        if coverage is None or coverage.kind != "sites" or query.sites is None or outlines is None:
            raise ValueError(f"{source.id} is asked about sites, which needs a coverage of them and the outlines")
        kind = coverage.codes[0]
        asked = outlines.sites_touching(envelope, kind)
        if not asked:
            raise NotReached(f"the envelope touches no {kind} this source speaks for")
        return await self._fetcher.fetch(
            source,
            access.addresses[0],
            {**query.fixed, query.sites.parameter: ",".join(asked)},
            "json",
            lambda fetched: about_sites(source, fetched, kind, asked, outlines),
        )

    async def _at_points(self, source: Source, envelope: Mapping[str, Any]) -> Answer:
        """Ask about each square of the envelope at its point. Raises
        NotReached if any of it fails."""
        access, query = common.entry(source, ADAPTER)
        names, quiet, outlines = query.point, common.mapping_of(source).quiet, self._outlines
        if outlines is None or names is None or quiet is None:
            raise ValueError(f"{source.id} is asked at points, which needs the names of a point and the outlines")
        manners = self._fetcher.manners
        tiles = covering(envelope, outlines.land_touching(envelope, source.coverage), manners.max_points)
        if not tiles:
            raise NotReached("the envelope touches no land this source is asked about")

        def asking(tile: Tile) -> dict[str, str]:
            latitude, _, longitude = tile.point.partition(",")
            return {**query.fixed, names.latitude: latitude, names.longitude: longitude}

        def reader(tile: Tile) -> Callable[[Fetched], tuple[Fetched, Sequence[Mapping[str, Any]]]]:
            return lambda fetched: (fetched, readings(source, fetched, tile))

        answers = await common.together(
            [self._fetcher.fetch(source, access.addresses[0], asking(tile), "json", reader(tile)) for tile in tiles],
            manners.budget_seconds,
        )
        if not any(records for _, records in answers):
            raise NotReached("the source has nothing to say of any point of the envelope")
        # Each record, with the first answer that gave it and every square.
        once: dict[str, tuple[int, Mapping[str, Any], list[Tile]]] = {}
        for number, (tile, (_, records)) in enumerate(zip(tiles, answers, strict=True)):
            for record in records:
                _, _, squares = once.setdefault(json.dumps(record, sort_keys=True), (number, record, []))
                squares.append(tile)
        pages: list[common.Page] = []
        for number, (fetched, _) in enumerate(answers):
            held = [
                (record, on_squares(squares))
                for first, record, squares in once.values()
                if first == number and not quiet.holds(record)
            ]
            pages.append(common.page(source, held, fetched, first=1 + sum(len(one.findings) for one in pages)))
        return common.answer(source, pages)
