"""common.py: what every adapter does the same way.

An adapter knows one protocol: how its pattern is asked, and where the
records are in an answer. The rest is here, once: how the entry's named
parameters are filled, how a body is parsed, how one record becomes a
candidate finding, and how the pages of an answer become the answer.

One record becomes one candidate, in four steps: the named mapper prepares
it, if the entry names one (mappers.py); the field map fills the parts
(fieldmap.py); the resolver gives it an area (resolvers.py); and the source,
the time and the evidence are written on it.

Every record becomes a candidate or the whole answer fails. No record is
dropped: the one dropped might be the warning (ADR 0022). One the entry says
can tell nothing about a risk is kept apart with its area and its times, so
that it is counted and not listed (ADR 0048).
"""

import asyncio
import datetime
import json
from collections.abc import Coroutine, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from agents.sources.answer import Answer
from agents.sources.clock import stamp
from agents.sources.fetch import Fetched
from agents.sources.fieldmap import map_record, times
from agents.sources.mappers import MAPPERS
from agents.sources.outlines import Outlines
from agents.sources.question import Window, box_around
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import Access, FieldMap, Query, Source
from agents.sources.resolvers import place
from agents.sources.touches import touching


@dataclass(frozen=True, slots=True)
class Page:
    """What one response gave: its candidates, each level a record could not
    give, and whether the source says there is more to ask for."""

    fetched: datetime.datetime
    findings: tuple[Mapping[str, Any], ...]
    unknown: tuple[str, ...]
    more: bool
    # The area and the times of each record the entry leaves out (ADR 0048).
    left_out: tuple[Mapping[str, Any], ...] = ()


def degrees(value: float) -> str:
    """A number of degrees as a parameter: six decimal places at most, about
    a tenth of a metre, and no exponent."""
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def entry(source: Source, adapter: str) -> tuple[Access, Query]:
    """How a source of this pattern is asked. Raises ValueError if the entry
    is not one the adapter reads: a fault in the registry or the caller, not
    a failure of the source."""
    access = source.access
    if access is None or access.query is None or access.adapter != adapter:
        raise ValueError(f"{source.id} is not a source the {adapter} adapter reads")
    return access, access.query


def mapping_of(source: Source) -> FieldMap:
    if source.mapping is None:
        raise ValueError(f"{source.id} has no mapping")
    return source.mapping


def named(
    source: Source,
    adapter: str,
    envelope: Mapping[str, Any],
    window: Window,
    outlines: Outlines | None = None,
    now: datetime.datetime | None = None,
) -> tuple[str, dict[str, str]]:
    """The one address and the parameters of a request whose box, zones and
    span of time go in parameters the entry names.

    `now` is needed only by a source that is asked about recent days. It
    lists what has happened, so it is asked about the days up to today, and
    never about the plan's own, which have not come.

    Raises NotReached for a source asked by zones and an envelope that
    touches none: nothing can be asked, so nothing was said."""
    access, query = entry(source, adapter)
    if len(access.addresses) != 1:
        raise ValueError(f"{source.id} has {len(access.addresses)} addresses; the {adapter} adapter asks one")
    parameters = dict(query.fixed)
    if access.area == "box":
        if query.box is None:
            raise ValueError(f"{source.id} is asked by a box and names no parameters for one")
        box = box_around(envelope)
        parameters[query.box.west] = degrees(box.west)
        parameters[query.box.south] = degrees(box.south)
        parameters[query.box.east] = degrees(box.east)
        parameters[query.box.north] = degrees(box.north)
    elif access.area == "zones":
        if query.zones is None:
            raise ValueError(f"{source.id} is asked by zones and names no parameter for them")
        if outlines is None:
            raise ValueError(f"{source.id} is asked by zones, which needs the outlines, and none were given")
        areas = sorted({zone.partition("/")[2][:2] for zone in outlines.zones_touching(envelope)})
        if not areas:
            raise NotReached("the envelope touches no zone this source is asked about")
        parameters[query.zones.parameter] = ",".join(areas)
    elif access.area != "none":
        raise ValueError(f"{source.id} is asked by {access.area}; the {adapter} adapter cannot yet")
    if query.window is not None:
        parameters[query.window.start] = stamp(window.start)
        parameters[query.window.end] = stamp(window.end)
    if query.recent is not None:
        if now is None:
            raise ValueError(f"{source.id} is asked about recent days, which needs the time, and none was given")
        today = now.astimezone(datetime.UTC).date()
        parameters[query.recent.start] = (today - datetime.timedelta(days=query.recent.days)).isoformat()
        parameters[query.recent.end] = today.isoformat()
    return access.addresses[0], parameters


def by_country(
    source: Source, adapter: str, envelope: Mapping[str, Any], window: Window, outlines: Outlines | None
) -> list[tuple[str, str, dict[str, str]]]:
    """The requests of a source asked by the countries the envelope
    touches: for each, the source's name for the country, the address and
    the parameters. In the order of the names. The name is one more part of
    the address.

    None, for an envelope that touches no country the source names.
    """
    access, query = entry(source, adapter)
    if access.area != "countries" or query.countries is None:
        raise ValueError(f"{source.id} is not asked by the countries the envelope touches")
    if len(access.addresses) != 1:
        raise ValueError(f"{source.id} has {len(access.addresses)} addresses; the {adapter} adapter asks one")
    if outlines is None:
        raise ValueError(f"{source.id} is asked by country, which needs the outlines, and none were given")
    parameters = dict(query.fixed)
    if query.window is not None:
        parameters[query.window.start] = stamp(window.start)
        parameters[query.window.end] = stamp(window.end)
    touches = touching(envelope)
    names = sorted(
        name
        for name, codes in outlines.names(query.countries).items()
        if any(touches(outlines.get(code) or {}) for code in codes)
    )
    return [(name, f"{access.addresses[0]}/{name}", dict(parameters)) for name in names]


async def together[T](work: Sequence[Coroutine[Any, Any, T]], seconds: float) -> list[T]:
    """Run the requests of one answer at the same time, and return what each
    gave, in order. The limiter still starts them one gap apart, so a source
    is asked no more often: only the waiting overlaps. Some sources take
    seconds over each answer.

    The first that fails stops the rest, and is raised: part of an answer is
    not an answer. So does running out of time.
    """
    tasks: list[asyncio.Task[T]] = []
    try:
        async with asyncio.timeout(seconds), asyncio.TaskGroup() as group:
            tasks.extend(group.create_task(one) for one in work)
    except TimeoutError as error:
        raise NotReached("the answer was not whole in the time one source is given") from error
    except ExceptionGroup as failures:
        raise failures.exceptions[0] from failures
    return [task.result() for task in tasks]


def parsed(fetched: Fetched) -> Any:
    """The body as JSON. A body that is not JSON is not an answer."""
    try:
        return json.loads(fetched.response.body)
    except ValueError as error:
        raise NotUnderstood(f"the body is not JSON: {error}") from error


def features(body: Any) -> list[Any]:
    """The features of a GeoJSON feature collection (RFC 7946)."""
    if not isinstance(body, Mapping) or body.get("type") != "FeatureCollection":
        raise NotUnderstood("the body is not a FeatureCollection")
    listed = body.get("features")
    if not isinstance(listed, list):
        raise NotUnderstood("the FeatureCollection has no list of features")
    return listed


def of_features(listed: Iterable[Any], first: int = 1) -> Iterable[tuple[Mapping[str, Any], Any]]:
    """Each feature as a record and its geometry."""
    for number, feature in enumerate(listed, first):
        if not isinstance(feature, Mapping) or not isinstance(feature.get("properties"), Mapping):
            raise NotUnderstood(f"record {number} is not a feature with properties")
        yield feature["properties"], feature.get("geometry")


def page(
    source: Source,
    records: Iterable[tuple[Mapping[str, Any], Any]],
    fetched: Fetched,
    *,
    first: int = 1,
    more: bool = False,
    outlines: Outlines | None = None,
) -> Page:
    """One response's records as candidates. `first` is the number of its
    first record within the whole answer: it names each finding. `outlines`
    are needed only by a source that names a country and draws nothing."""
    mapping = mapping_of(source)
    findings: list[Mapping[str, Any]] = []
    left_out: list[Mapping[str, Any]] = []
    unknown: list[str] = []
    for number, (record, geometry) in enumerate(records, first):
        if mapping.mapper is not None:
            record, geometry = MAPPERS[mapping.mapper](record, geometry)
        area: dict[str, Any] = {"geometry": place(mapping, record, geometry, outlines, source.coverage)}
        if mapping.leave_out is not None and mapping.leave_out.holds(record):
            left_out.append({"area": area, **times(mapping, record)})
            continue
        mapped = map_record(mapping, record)
        if mapped.name is not None:
            area = {"name": mapped.name, **area}
        findings.append(
            {
                # Names the finding within one briefing. A source's id is its
                # own, so no two sources give the same.
                "id": f"{source.id}-{number}",
                "source": {"id": source.id, "tier": source.tier},
                # A source whose records have no page of their own links to
                # its own page.
                "link": source.link,
                **mapped.parts,
                "area": area,
                "fetched": stamp(fetched.response.fetched),
                "evidence": {"sha256": fetched.evidence.sha256, "location": fetched.evidence.location},
                "method": "mapped",
            }
        )
        unknown.extend(mapped.unknown)
    return Page(
        fetched=fetched.response.fetched,
        findings=tuple(findings),
        unknown=tuple(unknown),
        more=more,
        left_out=tuple(left_out),
    )


def answer(source: Source, pages: Sequence[Page], envelope: Mapping[str, Any] | None = None) -> Answer:
    """Every page of an answer, as the answer. Its time is the oldest
    page's: no part of it is newer than that.

    A source that is not asked about an area answers with everything, and
    one asked by zones with everything in their states and marine areas.
    Given the envelope, the records about somewhere else are set aside here,
    and counted (ADR 0022, 0043). An answer that is whole and has nothing left is the
    source saying there is nothing in the envelope. One with only records the
    entry leaves out is not: they say nothing about a risk, so they do not
    say that there is none (ADR 0048).
    """
    findings = tuple(finding for one in pages for finding in one.findings)
    left_out = tuple(record for one in pages for record in one.left_out)
    set_aside = 0
    if envelope is not None and source.access is not None and source.access.area in ("none", "zones"):
        touches = touching(envelope)
        kept = tuple(finding for finding in findings if touches(finding["area"]["geometry"]))
        near = tuple(record for record in left_out if touches(record["area"]["geometry"]))
        set_aside = len(findings) - len(kept) + len(left_out) - len(near)
        findings, left_out = kept, near
    return Answer(
        source=source.id,
        reached=True,
        fetched=min(one.fetched for one in pages),
        findings=findings,
        nothing=not findings and not left_out,
        unknown=tuple(missed for one in pages for missed in one.unknown),
        problem=None,
        set_aside=set_aside,
        left_out=left_out,
    )


def problem(error: Exception) -> str:
    """Why a source was not reached, for the log and the ledger."""
    return f"{type(error).__name__}: {error}"
