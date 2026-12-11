"""plainjson.py: read a source that answers with JSON of its own shape.

The access pattern "json" (ADR 0022): one request, answered with one JSON
object that holds a list of records under a name of the source's choosing.
The entry's mapping says which name. Each record is an object.

What this module knows:

  - An answer is understood only if it parses as JSON, is an object, and
    holds a list under the name the entry gives, each item an object.
    Anything else is not an answer (reached.py). A service that answers an
    error in JSON has no such list, so it is never read as nothing.
  - An empty list there is the source saying there is nothing. No other
    response is.

A record of this pattern has no geometry of its own, as a GeoJSON feature
has. A source whose records hold a position names a mapper that makes one
(mappers.py).

It asks like the geojson adapter: by a box whose parameters the entry names,
or not about an area at all, with one request to one address.

The module is not named json.py: that is the standard library's name.
"""

from collections.abc import Mapping
from typing import Any

from agents.sources.adapters import common
from agents.sources.answer import Answer, not_reached
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.question import Window
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import Source

ADAPTER = "json"


def request(source: Source, envelope: Mapping[str, Any], window: Window) -> tuple[str, dict[str, str]]:
    """The address and the parameters of the one request. Raises ValueError
    if the entry is not one this adapter can ask."""
    return common.named(source, ADAPTER, envelope, window)


def read(source: Source, fetched: Fetched) -> Answer:
    """Read one response as the source's answer. Raises NotReached, or one of
    its kinds, if it is not one."""
    mapping = common.mapping_of(source)
    if mapping.records is None or mapping.nothing != "no-records":
        raise ValueError(f"{source.id}: the {ADAPTER} adapter needs the name of the list of records")
    body = common.parsed(fetched)
    if not isinstance(body, Mapping):
        raise NotUnderstood("the body is not an object")
    listed = body.get(mapping.records)
    if not isinstance(listed, list):
        raise NotUnderstood(f"the body has no list named {mapping.records}")
    for number, record in enumerate(listed, 1):
        if not isinstance(record, Mapping):
            raise NotUnderstood(f"record {number} is not an object")
    return common.answer(source, [common.page(source, ((record, None) for record in listed), fetched)])


class PlainJSON:
    """Asks sources of the "json" pattern, through a fetcher."""

    def __init__(self, fetcher: Fetcher) -> None:
        self._fetcher = fetcher

    async def ask(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer:
        """Ask a source about an envelope and a span of time. A source that
        fails is an answer that says it was not reached, and why."""
        address, parameters = request(source, envelope, window)
        try:
            return await self._fetcher.fetch(source, address, parameters, "json", lambda fetched: read(source, fetched))
        except NotReached as error:
            return not_reached(source.id, common.problem(error))
