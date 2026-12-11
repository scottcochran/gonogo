"""choose.py: the adapter that reads a source, by the pattern its entry names.

The entry says which access pattern a source follows (ADR 0022). This is the
one place that turns that name into code, so the caller asks any source the
same way and never names an adapter.

Every pattern the schema lists has an adapter. A source that is not asked
has none, and asking for its adapter is a fault in the caller.
"""

from collections.abc import Callable, Mapping
from typing import Any, Protocol

from agents.sources.adapters.arcgis import ArcGIS
from agents.sources.adapters.geojson import GeoJSON
from agents.sources.adapters.plainjson import PlainJSON
from agents.sources.adapters.xmlfeed import XMLFeed
from agents.sources.answer import Answer
from agents.sources.fetch import Fetcher
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.registry import Source


class Adapter(Protocol):
    async def ask(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer: ...


ADAPTERS: Mapping[str, Callable[[Fetcher, Outlines | None], Adapter]] = {
    "arcgis": ArcGIS,
    "geojson": GeoJSON,
    "json": PlainJSON,
    "xml": XMLFeed,
}


def adapter_for(source: Source, fetcher: Fetcher, outlines: Outlines | None = None) -> Adapter:
    """The adapter for a source. Raises ValueError for a source that is not
    asked, or whose pattern has no adapter yet. The outlines are for a
    source that names a country and draws nothing."""
    if source.access is None:
        raise ValueError(f"{source.id} does not say how it is asked")
    if source.access.adapter not in ADAPTERS:
        raise ValueError(f"{source.id} follows the {source.access.adapter} pattern, which has no adapter yet")
    return ADAPTERS[source.access.adapter](fetcher, outlines)
