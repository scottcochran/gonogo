"""history.py: count what happened here in past years (ADR 0025, 0051).

Some sources are a record of the past: earthquakes, wildfires, disasters. A
record of one fire years ago is not a warning, so none becomes a finding of
its own. This module asks such a source about a place, counts the years in
which something happened there, and gives one finding for each category that
has any. The count and the levels are code's work. No model takes part.

The entry has a `history` where another source has a mapping (registry.py).
It says which field holds when an event began, what category it is, and how
large it was. Policy says the rest, in the baselines table the source plan
returns: how many years to ask about, how much wider than the plan's dates to
look, the smallest event that counts, and what a count means. No number of
that kind is held here.

Which years are counted. A year is one stretch of time, and it either has an
event in it or has not:

  a part of the year   The plan's dates, widened, moved back one year at a
                       time. The first is the latest that is wholly past
  the whole year       Where policy widens the dates to a year or more, as it
                       does for earthquakes. Twelve months back from now,
                       and so on back
  calendar years       Where the source gives an event's year and no date. It
                       cannot say in which part of a year anything happened,
                       so the whole of each year counts, and the finding says
                       "at any time of year"

A source whose record is whole only to some year is asked about the years to
that one, and the finding says so. The years after it have few events because
nobody has written them down, and must not be counted as quiet.

What "here" is. A source that draws its events is asked by a box, and an
event counts when it shares a point with the envelope. A source that lists
events by county is asked by the states the envelope touches, and an event
counts when it names a county the envelope touches, or the whole state.

Any failure is the whole source not reached, as for every source (ADR 0022).
An event that cannot be read is not left out: the count would be low, and
nobody would know.
"""

import datetime
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from agents.sources.adapters import arcgis, common
from agents.sources.answer import Answer, not_reached
from agents.sources.clock import stamp
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import PAST, History, Source
from agents.sources.touches import touching

# A stretch this long or longer is the whole of a year.
_YEAR = datetime.timedelta(days=365)
_WEEK = datetime.timedelta(weeks=1)

# What the finding says happened, by category, for a source that draws its
# events and for one that lists them by county. {least} is policy's number.
_DRAWN = {
    "Fire": "A wildfire of {least} acres or more burned here",
    "Geo": "An earthquake of magnitude {least} or more happened here",
}
_BY_COUNTY = {
    "Fire": "A disaster was declared for a fire, in a county this plan touches,",
    "Met": "A disaster was declared for a storm or a flood, in a county this plan touches,",
}


@dataclass(frozen=True, slots=True)
class Years:
    """The years one count is over: each a stretch of time, the latest first,
    and the words that say which they are."""

    stretches: tuple[tuple[datetime.datetime, datetime.datetime], ...]
    words: str

    def having(self, events: Sequence["Event"]) -> int:
        """How many of the years have an event in them."""
        return sum(any(one.began < end and one.ended >= start for one in events) for start, end in self.stretches)


@dataclass(frozen=True, slots=True)
class Event:
    """One event that happened here: its category, and from when to when."""

    category: str
    began: datetime.datetime
    ended: datetime.datetime


@dataclass(frozen=True, slots=True)
class _Page:
    fetched: Fetched
    # How many records the response holds, counted or not.
    size: int
    events: tuple[Event, ...]
    more: bool


def history_of(source: Source) -> History:
    """How a source's records are counted. Raises ValueError for a source
    that has no history: a fault in the caller, not in the source."""
    if source.history is None:
        raise ValueError(f"{source.id} has no history")
    return source.history


# ---- Which years ------------------------------------------------------------------


def years(history: History, row: Mapping[str, Any], window: Window, now: datetime.datetime) -> Years:
    """The years a category is counted over, by policy's row for it."""
    count, weeks = row["years"], row["widen_weeks"]
    whole_to = history.whole_to
    if history.began.format == "year":
        last = min(whole_to if whole_to is not None else now.year - 1, now.year - 1)
        stretches = tuple((_january(year), _january(year + 1)) for year in range(last, last - count, -1))
        return Years(stretches, f"in {{count}} of the {count} years to {last}, at any time of year")
    until = min(now, _january(whole_to + 1)) if whole_to is not None else now
    recent = f"the last {count} years" if whole_to is None else f"the {count} years to {whole_to}"
    start, end = window.start - weeks * _WEEK, window.end + weeks * _WEEK
    if end - start >= _YEAR:
        ends = [_back(until, number) for number in range(count + 1)]
        return Years(tuple((ends[i + 1], ends[i]) for i in range(count)), f"in {{count}} of {recent}")
    first = 1
    while _back(end, first) > until:
        first += 1
    stretches = tuple((_back(start, number), _back(end, number)) for number in range(first, first + count))
    near = f"within {weeks} weeks of these dates" if weeks else "on these dates"
    return Years(stretches, f"in {{count}} of {recent}, {near}")


def _january(year: int) -> datetime.datetime:
    return datetime.datetime(year, 1, 1, tzinfo=datetime.UTC)


def _back(moment: datetime.datetime, number: int) -> datetime.datetime:
    """The same day some years before. 29 February is the 28th."""
    try:
        return moment.replace(year=moment.year - number)
    except ValueError:
        return moment.replace(year=moment.year - number, day=28)


# ---- One record --------------------------------------------------------------------


def _moment(history: History, field: str, record: Mapping[str, Any], *, last: bool = False) -> datetime.datetime:
    """One of an event's times. A year alone is its first instant, or its
    last. Raises NotUnderstood for anything that is not a time."""
    value = record.get(field)
    try:
        match history.began.format:
            case "year":
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValueError
                return _january(value + 1) - datetime.timedelta(seconds=1) if last else _january(value)
            case "epoch-ms":
                if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
                    raise ValueError
                return datetime.datetime.fromtimestamp(value / 1000, tz=datetime.UTC)
            case "rfc3339":
                if not isinstance(value, str) or "T" not in value:
                    raise ValueError
                moment = datetime.datetime.fromisoformat(value)
                if moment.tzinfo is None:
                    raise ValueError
                return moment.astimezone(datetime.UTC)
            case other:
                raise AssertionError(f"no time format is named {other}")
    except (ValueError, OverflowError, OSError) as error:
        raise NotUnderstood(f"a record's {field} is not a time: {value!r}") from error


def _category(history: History, record: Mapping[str, Any]) -> str | None:
    """The category of an event, or None for one the entry does not count. A
    value the entry does not name is not understood: it might be a storm."""
    if history.category.value is not None:
        return history.category.value
    field = history.category.field or ""
    value = record.get(field)
    if history.category.table is not None and isinstance(value, str) and value in history.category.table:
        return history.category.table[value]
    if value in history.not_counted:
        return None
    raise NotUnderstood(f"a record's {field} is one the entry has no row for: {value!r}")


def _too_small(history: History, record: Mapping[str, Any], row: Mapping[str, Any]) -> bool:
    """Whether an event is smaller than policy counts. One whose record gives
    no size is not: nobody has said that it was small."""
    if history.size is None or history.size.number not in row:
        return False
    value = record.get(history.size.field)
    if value is None:
        return False
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise NotUnderstood(f"a record's {history.size.field} is not a size: {value!r}")
    return bool(value < row[history.size.number])


def _event(history: History, record: Mapping[str, Any], numbers: Mapping[str, Any]) -> Event | None:
    """A record as an event that counts, or None."""
    if history.without is not None and history.without.holds(record):
        return None
    category = _category(history, record)
    if category is None or _too_small(history, record, numbers[category]):
        return None
    began = _moment(history, history.began.field, record)
    ended = began
    if history.ended is not None and record.get(history.ended) is not None:
        ended = _moment(history, history.ended, record)
    elif history.began.format == "year":
        ended = _moment(history, history.began.field, record, last=True)
    if ended < began:
        raise NotUnderstood("a record ends before it began")
    return Event(category=category, began=began, ended=ended)


# ---- What is asked -------------------------------------------------------------------


def categories(source: Source) -> tuple[str, ...]:
    """The categories a source's events are counted under, in order."""
    category = history_of(source).category
    return (category.value,) if category.value is not None else tuple(sorted(set((category.table or {}).values())))


def _since(spans: Mapping[str, Years]) -> int:
    """The first year to ask for: one before the earliest counted, since an
    event may begin in December and last into the year that is counted."""
    return min(span.stretches[-1][0].year for span in spans.values()) - 1


def _counties(envelope: Mapping[str, Any], outlines: Outlines | None) -> tuple[str, ...]:
    """The codes of the counties an envelope touches, such as COC065: the
    state, a C, and the number the census gives the county."""
    if outlines is None:
        raise ValueError("a source that lists events by county needs the outlines, and none were given")
    prefix = "county/"
    return tuple(zone.removeprefix(prefix) for zone in outlines.zones_touching(envelope) if zone.startswith(prefix))


def _drawn(
    source: Source, envelope: Mapping[str, Any], numbers: Mapping[str, Any]
) -> Callable[[Sequence[tuple[Mapping[str, Any], Any]]], list[Event]]:
    """Reads the events a source draws: those that share a point with the
    envelope."""
    history, touches = history_of(source), touching(envelope)

    def events(records: Sequence[tuple[Mapping[str, Any], Any]]) -> list[Event]:
        found = []
        for number, (record, geometry) in enumerate(records, 1):
            event = _event(history, record, numbers)
            if event is None:
                continue
            if not isinstance(geometry, Mapping):
                raise NotUnderstood(f"record {number} has no place")
            if touches(geometry):
                found.append(event)
        return found

    return events


async def _catalogue(
    fetcher: Fetcher,
    source: Source,
    envelope: Mapping[str, Any],
    numbers: Mapping[str, Any],
    spans: Mapping[str, Years],
) -> list[_Page]:
    """A catalogue of the geojson pattern: one answer, asked by a box, from a
    first day. The catalogue refuses a question with too many answers, so an
    answer is whole."""
    history = history_of(source)
    if history.since is None:
        raise ValueError(f"{source.id} names no parameter for the first day asked about")
    window = Window(start=fetcher.clock(), end=fetcher.clock())
    address, parameters = common.named(source, "geojson", envelope, window)
    parameters[history.since] = f"{_since(spans)}-01-01"
    if history.size is not None and history.size.parameter is not None:
        parameters[history.size.parameter] = f"{numbers[categories(source)[0]][history.size.number]:g}"
    events = _drawn(source, envelope, numbers)

    def read(fetched: Fetched) -> _Page:
        records = list(common.of_features(common.features(common.parsed(fetched))))
        return _Page(fetched, len(records), tuple(events(records)), more=False)

    return [await fetcher.fetch(source, address, parameters, "json", read)]


def _where(history: History, row: Mapping[str, Any], span: Years) -> str:
    """The records a feature service is asked for: the years counted, and the
    events large enough or of no stated size."""
    field = history.began.field
    first, last = span.stretches[-1][0].year, span.stretches[0][0].year
    where = f"{field} >= {first} AND {field} <= {last}"
    if history.size is not None:
        size = history.size.field
        where += f" AND ({size} >= {row[history.size.number]:g} OR {size} IS NULL)"
    return where


async def _layer(
    fetcher: Fetcher,
    source: Source,
    envelope: Mapping[str, Any],
    numbers: Mapping[str, Any],
    spans: Mapping[str, Years],
) -> list[_Page]:
    """A layer of a feature service, asked by a box, page by page."""
    history = history_of(source)
    if history.began.format != "year" or len(spans) != 1:
        raise ValueError(f"{source.id}: a feature service is counted by a field that holds a year, in one category")
    access, _ = common.entry(source, "arcgis")
    ((category, span),) = spans.items()
    where = _where(history, numbers[category], span)
    events = _drawn(source, envelope, numbers)

    def read(fetched: Fetched) -> _Page:
        features, more = arcgis.features(fetched)
        records = list(common.of_features(features))
        return _Page(fetched, len(records), tuple(events(records)), more)

    pages: list[_Page] = []
    for address in access.addresses:
        offset = 0
        for _ in range(fetcher.manners.max_pages):
            to, parameters = arcgis.request(source, address, envelope, offset, where=where)
            one = await fetcher.fetch(source, to, parameters, "json", read)
            pages.append(one)
            offset += one.size
            if not one.more:
                break
        else:
            raise NotReached(f"a layer has more than {fetcher.manners.max_pages} pages; it was not read to its end")
    return pages


async def _by_state(
    fetcher: Fetcher,
    source: Source,
    counties: Sequence[str],
    numbers: Mapping[str, Any],
    spans: Mapping[str, Years],
) -> list[_Page]:
    """A list of the json pattern, asked for every event of each state the
    envelope touches. The whole state is asked for, so the answer in the
    cache serves the next plan there too. The parameters are those of
    OpenFEMA, the one source asked this way."""
    history = history_of(source)
    access, query = common.entry(source, "json")
    by = history.county
    if by is None or history.records is None:
        raise ValueError(f"{source.id} does not say where its records are, or which county each is about")
    since = f"{_since(spans)}-01-01T00:00:00.000Z"
    records_at = history.records

    def reader(state: str) -> Callable[[Fetched], _Page]:
        def read(fetched: Fetched) -> _Page:
            body = common.parsed(fetched)
            records = body.get(records_at) if isinstance(body, Mapping) else None
            about = body.get("metadata") if isinstance(body, Mapping) else None
            count = about.get("count") if isinstance(about, Mapping) else None
            if not isinstance(records, list) or not isinstance(count, int) or isinstance(count, bool):
                raise NotUnderstood(f"the answer has no {records_at}, or does not say how many there are")
            if len(records) != count:
                raise NotReached(f"the answer holds {len(records)} records of {count}")
            found = []
            for number, record in enumerate(records, 1):
                if not isinstance(record, Mapping):
                    raise NotUnderstood(f"record {number} is not a record")
                if record.get(by.state) != state:
                    raise NotUnderstood(f"record {number} is not about {state}")
                event = _event(history, record, numbers)
                here = f"{state}C{record.get(by.county)}" in counties or by.statewide.holds(record)
                if event is not None and here:
                    found.append(event)
            return _Page(fetched, len(records), tuple(found), more=False)

        return read

    asked = []
    for state in sorted({county[:2] for county in counties}):
        parameters = {
            **query.fixed,
            "$filter": f"{by.state} eq '{state}' and {history.began.field} ge '{since}'",
        }
        asked.append(fetcher.fetch(source, access.addresses[0], parameters, "json", reader(state)))
    return await common.together(asked, fetcher.manners.budget_seconds)


# ---- The findings -----------------------------------------------------------------------


def _levels(row: Mapping[str, Any], count: int) -> Mapping[str, str]:
    """What a count means: the first band it reaches."""
    for band in row["bands"]:
        if count >= band["min_years"]:
            found: Mapping[str, str] = band
            return found
    raise ValueError("no band takes a single year; the policy bundle's tests see to that")


def _said(source: Source, category: str, row: Mapping[str, Any]) -> str:
    history = history_of(source)
    if history.county is not None:
        return _BY_COUNTY[category]
    least = row[history.size.number] if history.size is not None else 0
    return _DRAWN[category].format(least=f"{least:g}")


async def ask(
    fetcher: Fetcher,
    source: Source,
    envelope: Mapping[str, Any],
    window: Window,
    numbers: Mapping[str, Any],
    outlines: Outlines | None = None,
) -> Answer:
    """Ask a source what happened here in past years, and count it. `numbers`
    is the baselines table the source plan returned.

    A source that fails is an answer that says it was not reached, and why.
    Only a fault in the entry, the table or the envelope raises.
    """
    history, now = history_of(source), fetcher.clock()
    spans = {category: years(history, numbers[category], window, now) for category in categories(source)}
    area: dict[str, Any] = {"geometry": envelope}
    try:
        if history.county is not None:
            counties = _counties(envelope, outlines)
            if not counties or outlines is None:
                raise NotReached("the envelope touches no county this source is asked about")
            area = _of_counties(counties, outlines)
            pages = await _by_state(fetcher, source, counties, numbers, spans)
        elif source.access is not None and source.access.adapter == "arcgis":
            pages = await _layer(fetcher, source, envelope, numbers, spans)
        else:
            pages = await _catalogue(fetcher, source, envelope, numbers, spans)
    except NotReached as error:
        return not_reached(source.id, common.problem(error))
    fetched = min(one.fetched.response.fetched for one in pages)
    findings = []
    for category, span in spans.items():
        holding = [page for page in pages if span.having([e for e in page.events if e.category == category])]
        if not holding:
            continue
        count = span.having([event for page in holding for event in page.events if event.category == category])
        band = _levels(numbers[category], count)
        # The first response that holds an event of the count.
        evidence = holding[0].fetched.evidence
        findings.append(
            {
                "id": f"{source.id}-{category.lower()}",
                "source": {"id": source.id, "tier": source.tier},
                "kind": "baseline",
                "domain": PAST,
                "category": category,
                "severity": band["severity"],
                # It may happen again while the plan lasts. Nothing says when.
                "urgency": "Future",
                "certainty": band["certainty"],
                "response": "None",
                "area": area,
                "fetched": stamp(fetched),
                "headline": f"{_said(source, category, numbers[category])} {span.words.format(count=count)}",
                "link": source.link,
                "evidence": {"sha256": evidence.sha256, "location": evidence.location},
                "method": "mapped",
            }
        )
    return Answer(
        source=source.id,
        reached=True,
        fetched=fetched,
        findings=tuple(findings),
        nothing=not findings,
        unknown=(),
        problem=None,
    )


def _of_counties(counties: Sequence[str], outlines: Outlines) -> dict[str, Any]:
    """The counties an envelope touches, as one area, named while there are
    few."""
    codes = [f"county/{county}" for county in counties]
    parts = [part for code in codes for part in (outlines.get(code) or {}).get("coordinates", [])]
    area: dict[str, Any] = {"geometry": {"type": "MultiPolygon", "coordinates": parts}}
    names = [f"{outlines.called(code)}, {code.partition('/')[2][:2]}" for code in codes if outlines.called(code)]
    if len(names) == len(codes) and len(codes) <= 3:
        area["name"] = "; ".join(names)
    return area
