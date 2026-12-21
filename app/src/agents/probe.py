"""probe.py: ask every source once, and say whether it answered (ADR 0022).

  uv run --locked python -m agents.probe

A source may refuse the address a cloud asks from, and look well from a
laptop. So this is run from each cloud, and its table is the record of which
sources answer there. It is run by hand from a laptop too, to see that the
sources are still as their entries say. No test and no check runs it: it asks
the live sources. It needs SOURCES_CONTACT, and it writes no file.

Each source is asked as a run asks it: through its own adapter, about a small
plan made up here, near the first place in the list below that it covers. So
an answer the app could not read is not an answer here.

| State             | Means                                                   |
| ----------------- | ------------------------------------------------------- |
| reached           | A whole answer arrived and was understood               |
| blocked           | The source refused the request, with 401, 403 or 451    |
| waiting for a key | It needs a key that is not in the environment           |
| not reached       | Anything else, with the reason                          |
| no access         | The registry does not yet say how it is asked           |

It ends with 1 if a source is blocked or not reached, so that a job in a
cloud fails when one does not answer.

Weather alerts name zones, whose outlines are kept in sources/shapes/. One
that is not kept is fetched. The number fetched is shown: any at all means
the outlines are due to be rebuilt, by scripts/build-zones.py (ADR 0043).
"""

import asyncio
import datetime
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from agents.envelope import Envelope, LegMargins, Margins, build, within
from agents.graph.facts import covered
from agents.graph.services import Adapters, fetcher
from agents.sources.answer import Answer
from agents.sources.clock import stamp
from agents.sources.facilities import Listed
from agents.sources.outlines import Outlines, load_outlines
from agents.sources.question import Window
from agents.sources.recorder import NotingClient
from agents.sources.registry import Registry, Source, load_registry

ROOT = Path(__file__).resolve().parents[3]

REACHED = "reached"
BLOCKED = "blocked"
NO_KEY = "waiting for a key"
NOT_REACHED = "not reached"
NO_ACCESS = "no access"


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    country: str
    longitude: float
    latitude: float


# Tried in order. Between them they are in a park, in each state with a work
# zone feed, and in a country the travel advice of others is about.
PLACES = (
    Place("Old Faithful, Wyoming", "US", -110.828, 44.460),
    Place("Minneapolis, Minnesota", "US", -93.265, 44.978),
    Place("Ellensburg, Washington", "US", -120.548, 46.997),
    Place("Madison, Wisconsin", "US", -89.401, 43.073),
)

# How far around the place to ask, and how far to look for a facility.
MARGINS = Margins(
    destination_radius_km=10,
    slack_before_hours=6,
    slack_after_hours=6,
    ingress=LegMargins(mode="drive", corridor_width_km=5, delay_hours=1, speed_kmh=40),
    egress=LegMargins(mode="drive", corridor_width_km=5, delay_hours=1, speed_kmh=40),
)
FACILITIES_M = 50_000.0


@dataclass(frozen=True, slots=True)
class Line:
    """One source's row of the table."""

    source: str
    state: str
    detail: str


def plan_at(place: Place, now: datetime.datetime) -> dict[str, Any]:
    """A day at the place, two days from now."""
    here = [place.longitude, place.latitude]
    near = [place.longitude + 0.02, place.latitude]
    arrive = now.replace(microsecond=0) + datetime.timedelta(days=2)
    return {
        "destination": [{"name": place.name, "geometry": {"type": "Point", "coordinates": here}}],
        "ingress": {"mode": "drive", "route": {"type": "LineString", "coordinates": [near, here]}},
        "egress": {"mode": "drive", "route": {"type": "LineString", "coordinates": [here, near]}},
        "window": {"arrive": stamp(arrive), "depart": stamp(arrive + datetime.timedelta(days=1))},
    }


def where(source: Source, envelopes: Mapping[Place, Envelope], outlines: Outlines) -> Place | None:
    """The first place the source covers."""
    for place, envelope in envelopes.items():
        if covered(source, place.country, envelope, outlines):
            return place
    return None


def line(source: str, answer: Answer | Listed) -> Line:
    """What an answer says of the source, as a row."""
    if not answer.reached:
        kind, _, reason = (answer.problem or "no reason given").partition(": ")
        if kind == "Blocked":
            return Line(source, BLOCKED, reason)
        if reason.startswith(NO_KEY):
            return Line(source, NO_KEY, reason.partition(": ")[2])
        return Line(source, NOT_REACHED, reason or kind)
    if isinstance(answer, Listed):
        return Line(source, REACHED, _count(len(answer.places), "place"))
    if answer.nothing:
        return Line(source, REACHED, "nothing to report")
    told = [_count(len(answer.findings), "finding")]
    if answer.left_out:
        told.append(f"{_count(len(answer.left_out), 'record')} left out")
    return Line(source, REACHED, ", ".join(told))


async def probe(
    registry: Registry,
    outlines: Outlines,
    numbers: Mapping[str, Any],
    client: NotingClient,
    now: datetime.datetime,
) -> tuple[list[Line], int]:
    """Ask every source that is asked, all at once, each one time. Returns a
    row for each, in the order of their ids, and how many zones that are not
    kept were fetched."""
    asker = Adapters(fetcher(client, lambda: now), outlines)
    plans = {place: plan_at(place, now) for place in PLACES}
    envelopes = {place: build(plan, MARGINS) for place, plan in plans.items()}

    async def one(source: Source) -> Line:
        if source.access is None:
            return Line(source.id, NO_ACCESS, "the registry does not say how it is asked")
        place = where(source, envelopes, outlines)
        if place is None:
            return Line(source.id, NOT_REACHED, "it covers none of the places asked about")
        if source.listing is not None:
            area = within(plans[place], FACILITIES_M)
            return line(source.id, await asker.places(source, dict.fromkeys(source.facilities, area)))
        envelope = envelopes[place]
        window = Window(start=envelope.start, end=envelope.end)
        if source.history is not None:
            return line(source.id, await asker.past(source, envelope.geojson(), window, numbers))
        return line(source.id, await asker.ask(source, envelope.geojson(), window))

    asked = registry.asked()
    lines = await asyncio.gather(*(one(source) for source in asked))
    return list(lines), _zones(asked, client)


def _zones(asked: Sequence[Source], client: NotingClient) -> int:
    """How many of the requests that were answered were for one zone."""
    services = [
        f"{source.access.query.zones.address}/"
        for source in asked
        if source.access and source.access.query and source.access.query.zones
    ]
    return sum(address.startswith(tuple(services)) for address, _, _ in client.noted)


def table(lines: Sequence[Line], zones: int, link_only: int) -> str:
    """The rows, as a Markdown table, and what else was found."""
    rows = ["| Source | State | Detail |", "| --- | --- | --- |"]
    rows += [f"| `{one.source}` | {one.state} | {one.detail.replace('|', '/')} |" for one in lines]
    states = (REACHED, BLOCKED, NO_KEY, NOT_REACHED, NO_ACCESS)
    counts = ", ".join(f"{sum(one.state == state for one in lines)} {state}" for state in states)
    rows += ["", f"{_count(len(lines), 'source')}: {counts}. Another {link_only} are link-only, and not asked."]
    rows.append(f"Weather zones that are not kept, and were fetched: {zones}.")
    return "\n".join(rows) + "\n"


def failed(lines: Sequence[Line]) -> bool:
    return any(one.state in (BLOCKED, NOT_REACHED) for one in lines)


def _count(number: int, name: str) -> str:
    return f"{number} {name}" if number == 1 else f"{number} {name}s"


async def _main() -> int:
    registry = load_registry(ROOT / "sources", ROOT / "schema" / "source.schema.json")
    shapes = ROOT / "sources" / "shapes"
    outlines = load_outlines(sorted(shapes.glob("*.geojson")), {"gov-uk-names": shapes / "gov-uk-names.yaml"})
    numbers = yaml.safe_load((ROOT / "policy/bundle/gonogo/baselines/data.yaml").read_text(encoding="utf-8"))
    now = datetime.datetime.now(datetime.UTC)
    async with NotingClient.from_environment() as client:
        lines, zones = await probe(registry, outlines, numbers, client, now)
    sys.stdout.write(table(lines, zones, len(registry.link_only())))
    return 1 if failed(lines) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
