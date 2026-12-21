"""arcgis.py: read a source that is an ArcGIS feature service.

The access pattern "arcgis" (ADR 0022). Each address in the entry is one
layer of a feature service. A layer is asked at <address>/query, and this
module asks it to answer as a GeoJSON feature collection, in degrees.

What the entry supplies:

  - each layer's address
  - the parameters sent on every request: which records ("where"), which
    fields ("outFields"), their order ("orderByFields"), and how far an
    outline may be simplified
  - the size of a page
  - the mapping, and the mapper where two layers name things differently

What this module knows, because the protocol fixes it:

  - The box goes in one parameter, "geometry", as west,south,east,north,
    with three more that say it is an envelope in degrees and that a record
    touching it is wanted.
  - A layer answers in pages. "resultOffset" and "resultRecordCount" ask for
    one, and the answer says "exceededTransferLimit" when there is more.
    Pages are only stable in a fixed order, so an entry without
    "orderByFields" is refused.
  - A feature service reports a failure with status 200 and an object named
    "error". That is not an answer, and never nothing.

One answer is every page of every layer. If any page fails, or a layer has
more pages than the client reads (manners.py), or the time budget runs out
part way, the source is not reached: part of an answer is not an answer.
No record is returned from the pages that did arrive.

It asks by a box. A span of time is not sent: the layers read so far hold
what is current.
"""

from collections.abc import Callable, Mapping
from typing import Any

from agents.sources.adapters import common
from agents.sources.answer import Answer, not_reached
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.outlines import Outlines
from agents.sources.question import Window, box_around
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import Source

ADAPTER = "arcgis"

# What the protocol needs said on every request. An entry may not set these.
_PROTOCOL = {"f": "geojson", "outSR": "4326", "returnGeometry": "true"}
_BOX = {"geometryType": "esriGeometryEnvelope", "inSR": "4326", "spatialRel": "esriSpatialRelIntersects"}
_PAGING = ("resultOffset", "resultRecordCount")
# What only the entry can say.
_NEEDED = ("where", "outFields", "orderByFields")


def request(
    source: Source, address: str, envelope: Mapping[str, Any], offset: int = 0, *, where: str | None = None
) -> tuple[str, dict[str, str]]:
    """The address and the parameters of the request for one page of one
    layer, starting after `offset` records. `where` says which records, for
    an entry that does not: the years a record of the past is counted over
    are worked out for each plan (ADR 0051).

    Raises ValueError if the entry is not one this adapter can ask.
    """
    access, query = common.entry(source, ADAPTER)
    if address not in access.addresses:
        raise ValueError(f"{address} is not an address of {source.id}")
    if query.page_size is None:
        raise ValueError(f"{source.id} does not give the size of a page")
    if access.area != "box":
        raise ValueError(f"{source.id} is asked by {access.area}; the {ADAPTER} adapter asks by a box")
    if query.window is not None:
        raise ValueError(f"{source.id} names parameters for a span of time; the {ADAPTER} adapter sends none yet")
    fixed = dict(query.fixed)
    if where is not None:
        if "where" in fixed:
            raise ValueError(f"{source.id} fixes where, and is asked with another")
        fixed["where"] = where
    missing = [name for name in _NEEDED if name not in fixed]
    if missing:
        raise ValueError(f"{source.id} must fix {', '.join(missing)}")
    taken = sorted(set(fixed) & ({*_PROTOCOL, *_BOX, *_PAGING, "geometry"}))
    if taken:
        raise ValueError(f"{source.id} fixes {', '.join(taken)}, which the {ADAPTER} adapter sets")
    box = box_around(envelope)
    corners = ",".join(common.degrees(value) for value in (box.west, box.south, box.east, box.north))
    parameters = {
        **fixed,
        **_PROTOCOL,
        **_BOX,
        "geometry": corners,
        "resultOffset": str(offset),
        "resultRecordCount": str(query.page_size),
    }
    return f"{address}/query", parameters


def read(source: Source, fetched: Fetched, first: int = 1) -> common.Page:
    """Read one response as one page. `first` is the number of its first
    record in the whole answer. Raises NotReached, or one of its kinds."""
    mapping = common.mapping_of(source)
    if mapping.nothing != "no-features":
        raise ValueError(f"{source.id}: the {ADAPTER} adapter does not know an empty answer named {mapping.nothing}")
    listed, more = features(fetched)
    return common.page(source, common.of_features(listed, first), fetched, first=first, more=more)


def features(fetched: Fetched) -> tuple[list[Any], bool]:
    """The features of one response, and whether the layer says there are
    more. Raises NotUnderstood for a response that is not a page."""
    body = common.parsed(fetched)
    if isinstance(body, Mapping) and "error" in body:
        raise NotUnderstood(f"the service answered with an error: {_said(body['error'])}")
    listed = common.features(body)
    properties = body.get("properties")
    more = isinstance(properties, Mapping) and properties.get("exceededTransferLimit") is True
    if more and not listed:
        raise NotUnderstood("the service says there is more and gave no record")
    return listed, more


def _said(error: Any) -> str:
    """A service's own account of its error, kept short."""
    if not isinstance(error, Mapping):
        return repr(error)[:200]
    details = error.get("details")
    words = [str(error.get("code", "")), str(error.get("message", ""))]
    if isinstance(details, list):
        words.extend(str(detail) for detail in details)
    return " ".join(word for word in words if word)[:200]


def _reader(source: Source, first: int) -> Callable[[Fetched], common.Page]:
    """What reads one page whose first record has this number."""

    def reader(fetched: Fetched) -> common.Page:
        return read(source, fetched, first)

    return reader


class ArcGIS:
    """Asks sources of the "arcgis" pattern, through a fetcher."""

    def __init__(self, fetcher: Fetcher, outlines: Outlines | None = None) -> None:
        # A feature service draws every record, so the outlines are not used.
        self._fetcher = fetcher

    async def ask(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer:
        """Ask every layer of a source about an envelope, page by page.

        A source that fails is an answer that says it was not reached, and
        why. Only a fault in the entry or the envelope raises.
        """
        access, _ = common.entry(source, ADAPTER)
        manners, clock = self._fetcher.manners, self._fetcher.clock
        for address in access.addresses:
            request(source, address, envelope)
        started = clock()
        pages: list[common.Page] = []
        count = 0
        try:
            for address in access.addresses:
                offset = 0
                for _ in range(manners.max_pages):
                    if (clock() - started).total_seconds() > manners.budget_seconds:
                        raise NotReached(f"the answer was not whole within {manners.budget_seconds:g} seconds")
                    where, parameters = request(source, address, envelope, offset)
                    one = await self._fetcher.fetch(source, where, parameters, "json", _reader(source, count + 1))
                    pages.append(one)
                    count += len(one.findings)
                    offset += len(one.findings)
                    if not one.more:
                        break
                else:
                    raise NotReached(f"a layer has more than {manners.max_pages} pages; it was not read to its end")
        except NotReached as error:
            return not_reached(source.id, common.problem(error))
        return common.answer(source, pages)
