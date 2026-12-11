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

So far it asks by a box, or not about an area at all. It makes one request to
one address. Asking by a point or by codes and a second request each arrive
with the first source that needs it; until then an entry that asks for one
is refused before anything is sent.

How a record becomes a candidate finding is in common.py, and is the same
for every adapter.
"""

from collections.abc import Mapping
from typing import Any

from agents.sources.adapters import common
from agents.sources.answer import Answer, not_reached
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.reached import NotReached
from agents.sources.registry import Source

ADAPTER = "geojson"


def request(source: Source, envelope: Mapping[str, Any], window: Window) -> tuple[str, dict[str, str]]:
    """The address and the parameters of the one request that asks a source
    about an envelope and a span of time.

    Raises ValueError if the entry is not one this adapter can ask. That is a
    fault in the registry or the caller, not a failure of the source.
    """
    return common.named(source, ADAPTER, envelope, window)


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
        address, parameters = request(source, envelope, window)
        try:
            return await self._fetcher.fetch(
                source, address, parameters, "json", lambda fetched: read(source, fetched, envelope, self._outlines)
            )
        except NotReached as error:
            return not_reached(source.id, common.problem(error))
