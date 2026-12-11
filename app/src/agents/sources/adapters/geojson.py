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

Asking by a point or by the codes of states arrives with the first source
that needs it; until then an entry that asks for one is refused before
anything is sent.

How a record becomes a candidate finding is in common.py, and is the same
for every adapter.
"""

from collections.abc import Callable, Mapping
from typing import Any

from agents.sources.adapters import common
from agents.sources.answer import Answer, not_reached
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.mappers import MAPPERS
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import Source
from agents.sources.resolvers import resolve, zones_named

ADAPTER = "geojson"


type Records = list[tuple[Mapping[str, Any], Any]]


def request(
    source: Source, envelope: Mapping[str, Any], window: Window, outlines: Outlines | None = None
) -> tuple[str, dict[str, str]]:
    """The address and the parameters of the one request that asks a source
    about an envelope and a span of time.

    Raises ValueError if the entry is not one this adapter can ask. That is a
    fault in the registry or the caller, not a failure of the source. Raises
    NotReached for a source asked by zones and an envelope that touches none.
    """
    return common.named(source, ADAPTER, envelope, window, outlines)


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
        access, _ = common.entry(source, ADAPTER)
        try:
            address, parameters = request(source, envelope, window, self._outlines)
            if access.area == "zones":
                return await self._by_zones(source, envelope, address, parameters)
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
