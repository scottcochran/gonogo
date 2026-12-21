"""nearest.py: the nearest hospital, shelter and station, as code knows
them (ADR 0031, 0050).

Code reports facts; policy judges them. Policy says how far a place of each
kind may be, by profile: admission returns the table. Code looks that far and
no farther, measures each place it is told of, and reports the nearest.

| Fact          | Reported                                                     |
| ------------- | ------------------------------------------------------------ |
| Which lists   | Every facility source that is read and covers the            |
|               | destination's country                                        |
| Where         | For each kind, everywhere within the profile's distance of   |
|               | the destination. A source is asked about a box around that   |
| How far       | In a straight line, from the nearest part of the             |
|               | destination, in whole metres. There is no router yet         |
| Which places  | Of each kind, the nearest three within the profile's         |
|               | distance. A box has corners; a place in one is not listed    |
| A list        | Reached or not, and when. One that was not reached lists     |
|               | nothing, and the briefing says that it did not answer        |

A facility source is not a line of the ledger (ADR 0021). The briefing
names each list that was asked in its emergency plan.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from agents.envelope import Envelope, distances_m, within
from agents.graph import facts
from agents.sources.clock import stamp
from agents.sources.facilities import Listed
from agents.sources.outlines import Outlines
from agents.sources.registry import Registry, Source

# How many places of one kind are listed. The nearest may be the wrong one:
# the lists do not say which hospital has an emergency department.
NEAREST = 3

# vocabulary.facilities, in the order the briefing lists them.
KINDS = ("hospital", "shelter", "station")


def sources(registry: Registry, country: str | None, envelope: Envelope, outlines: Outlines) -> list[Source]:
    """The facility sources to ask: each is read, and covers the plan."""
    return [source for source in registry.listed() if facts.covered(source, country, envelope, outlines)]


def areas(plan: Mapping[str, Any], table: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """For each kind the profile has a row for, everywhere a place of that
    kind may be: within the row's distance of the destination."""
    return {kind: within(plan, _reach_m(table[kind])) for kind in KINDS if kind in table}


def report(answer: Listed, source: Source, plan: Mapping[str, Any], table: Mapping[str, Any]) -> dict[str, Any]:
    """One list's facts, and the nearest places it gave of each kind."""
    facts_: dict[str, Any] = {"id": source.id, "reached": answer.reached, "places": []}
    if not answer.reached:
        if answer.problem:
            facts_["problem"] = answer.problem
        return facts_
    if answer.fetched is not None:
        facts_["fetched"] = stamp(answer.fetched)
    measured = distances_m(plan, [place["location"]["coordinates"] for place in answer.places])
    near: list[dict[str, Any]] = []
    for kind in KINDS:
        if kind not in table:
            continue
        of_kind = [
            {**place, "distance_m": round(metres)}
            for place, metres in zip(answer.places, measured, strict=True)
            if place["kind"] == kind and metres <= _reach_m(table[kind])
        ]
        near.extend(sorted(of_kind, key=_order)[:NEAREST])
    facts_["places"] = near
    return facts_


def facilities(reports: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The nearest places of each kind, from every list that answered, as
    the briefing's emergency plan holds them."""
    found: list[dict[str, Any]] = []
    for kind in KINDS:
        of_kind = [
            {**place, "source": one["id"], "fetched": one["fetched"]}
            for one in reports
            if one["reached"]
            for place in one["places"]
            if place["kind"] == kind
        ]
        found.extend(sorted(of_kind, key=_order)[:NEAREST])
    return found


def for_policy(found: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The facilities as the emergency and verdict decisions read them."""
    return [{key: place[key] for key in ("kind", "distance_m", "source", "fetched")} for place in found]


def lists(reports: Sequence[Mapping[str, Any]], registry: Registry) -> list[dict[str, Any]]:
    """Each list that was asked, as the briefing names it, in the order of
    the ids."""
    lines = []
    for one in sorted(reports, key=lambda report: str(report["id"])):
        source = registry[one["id"]]
        line: dict[str, Any] = {
            "id": source.id,
            "name": source.name,
            "link": source.link,
            "kinds": [kind for kind in KINDS if kind in source.facilities],
            "reached": one["reached"],
        }
        if "fetched" in one:
            line["fetched"] = one["fetched"]
        lines.append(line)
    return lines


def _reach_m(row: Mapping[str, Any]) -> float:
    return float(row["max_distance_km"]) * 1000.0


def _order(place: Mapping[str, Any]) -> tuple[int, str, list[float]]:
    """Nearest first, and places at one distance always in the same order."""
    return place["distance_m"], place["name"], place["location"]["coordinates"]
