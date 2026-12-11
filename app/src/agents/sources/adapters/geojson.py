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
one address. Asking by a point or by codes, a further page and a second
request each arrive with the first source that needs it; until then an entry
that asks for one is refused before anything is sent.

Every record becomes a candidate finding or the whole answer fails. A record
is never skipped: the one skipped might be the warning (ADR 0022).
"""

import json
from collections.abc import Mapping
from typing import Any

from agents.sources.answer import Answer, not_reached
from agents.sources.clock import stamp
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.fieldmap import map_record
from agents.sources.question import Window, box_around
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import FieldMap, Source
from agents.sources.resolvers import resolve

ADAPTER = "geojson"


def _degrees(value: float) -> str:
    """A number of degrees as a parameter: six decimal places at most, about
    a tenth of a metre, and no exponent."""
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def request(source: Source, envelope: Mapping[str, Any], window: Window) -> tuple[str, dict[str, str]]:
    """The address and the parameters of the one request that asks a source
    about an envelope and a span of time.

    Raises ValueError if the entry is not one this adapter can ask. That is a
    fault in the registry or the caller, not a failure of the source.
    """
    access = source.access
    if access is None or access.query is None or access.adapter != ADAPTER:
        raise ValueError(f"{source.id} is not a source the {ADAPTER} adapter reads")
    if len(access.addresses) != 1:
        raise ValueError(f"{source.id} has {len(access.addresses)} addresses; the {ADAPTER} adapter asks one")
    query = access.query
    parameters = dict(query.fixed)
    if access.area == "box":
        if query.box is None:
            raise ValueError(f"{source.id} is asked by a box and names no parameters for one")
        box = box_around(envelope)
        parameters[query.box.west] = _degrees(box.west)
        parameters[query.box.south] = _degrees(box.south)
        parameters[query.box.east] = _degrees(box.east)
        parameters[query.box.north] = _degrees(box.north)
    elif access.area != "none":
        raise ValueError(f"{source.id} is asked by {access.area}; the {ADAPTER} adapter cannot yet")
    if query.window is not None:
        parameters[query.window.start] = stamp(window.start)
        parameters[query.window.end] = stamp(window.end)
    return access.addresses[0], parameters


def _candidate(
    source: Source, mapping: FieldMap, number: int, feature: Any, fetched: Fetched
) -> tuple[dict[str, Any], tuple[str, ...]]:
    """One feature as a candidate finding, and each level it could not give."""
    if not isinstance(feature, Mapping) or not isinstance(feature.get("properties"), Mapping):
        raise NotUnderstood(f"record {number} is not a feature with properties")
    mapped = map_record(mapping, feature["properties"])
    area: dict[str, Any] = {"geometry": resolve(mapping.area, feature)}
    if mapped.name is not None:
        area = {"name": mapped.name, **area}
    candidate: dict[str, Any] = {
        # Names the finding within one briefing. A source's id is its own, so
        # no two sources give the same.
        "id": f"{source.id}-{number}",
        "source": {"id": source.id, "tier": source.tier},
        **mapped.parts,
        "area": area,
        "fetched": stamp(fetched.response.fetched),
        "evidence": {"sha256": fetched.evidence.sha256, "location": fetched.evidence.location},
        "method": "mapped",
    }
    return candidate, mapped.unknown


def read(source: Source, fetched: Fetched) -> Answer:
    """Read one response as the source's answer. Raises NotReached, or one of
    its kinds, if it is not one."""
    mapping = source.mapping
    if mapping is None:
        raise ValueError(f"{source.id} has no mapping")
    try:
        body = json.loads(fetched.response.body)
    except ValueError as error:
        raise NotUnderstood(f"the body is not JSON: {error}") from error
    if not isinstance(body, Mapping) or body.get("type") != "FeatureCollection":
        raise NotUnderstood("the body is not a FeatureCollection")
    features = body.get("features")
    if not isinstance(features, list):
        raise NotUnderstood("the FeatureCollection has no list of features")

    findings: list[Mapping[str, Any]] = []
    unknown: list[str] = []
    for number, feature in enumerate(features, 1):
        candidate, missed = _candidate(source, mapping, number, feature, fetched)
        findings.append(candidate)
        unknown.extend(missed)
    if mapping.nothing != "no-features":
        raise ValueError(f"{source.id}: the {ADAPTER} adapter does not know an empty answer named {mapping.nothing}")
    return Answer(
        source=source.id,
        reached=True,
        fetched=fetched.response.fetched,
        findings=tuple(findings),
        nothing=not findings,
        unknown=tuple(unknown),
        problem=None,
    )


class GeoJSON:
    """Asks sources of the "geojson" pattern, through a fetcher."""

    def __init__(self, fetcher: Fetcher) -> None:
        self._fetcher = fetcher

    async def ask(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer:
        """Ask a source about an envelope and a span of time.

        A source that fails is an answer too: one that says it was not
        reached, and why. Only a fault in the entry or the envelope raises.
        """
        address, parameters = request(source, envelope, window)
        try:
            return await self._fetcher.fetch(source, address, parameters, "json", lambda fetched: read(source, fetched))
        except NotReached as error:
            return not_reached(source.id, f"{type(error).__name__}: {error}")
