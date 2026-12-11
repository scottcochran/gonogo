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

The module is not named json.py: that is the standard library's name.
"""

from collections.abc import Callable, Mapping
from typing import Any

from agents.sources.adapters import common
from agents.sources.answer import Answer, not_reached
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import Source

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
    mapping = common.mapping_of(source)
    if mapping.records is None or mapping.nothing != "no-records":
        raise ValueError(f"{source.id}: the {ADAPTER} adapter needs the name of the list of records")
    body = common.parsed(fetched)
    if not isinstance(body, Mapping):
        raise NotUnderstood("the body is not an object")
    held = body.get(mapping.records)
    if isinstance(held, Mapping):
        listed = list(held.values())
    elif isinstance(held, list):
        listed = held
    else:
        raise NotUnderstood(f"the body has no list named {mapping.records}")
    for number, record in enumerate(listed, 1):
        if not isinstance(record, Mapping):
            raise NotUnderstood(f"record {number} is not an object")
    one = common.page(source, ((record, None) for record in listed), fetched, outlines=outlines)
    return common.answer(source, [one], envelope)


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
