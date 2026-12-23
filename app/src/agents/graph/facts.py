"""facts.py: what code reports to policy, and nothing it does not know
(ADR 0018, 0029, 0031).

Code reports facts; policy judges them. Where code does not know a fact it
says so, and policy counts the part as missing. Nothing is assumed:

| Fact            | Reported                                                    |
| --------------- | ----------------------------------------------------------- |
| The country     | The outline that holds the destination's first point. None |
|                 | when no outline does                                        |
| Coverage        | From the source's coverage and the country. A country that  |
|                 | is not known counts as covered, so a source that would      |
|                 | speak and did not is a shortfall, never a gap passed over.  |
|                 | One that speaks only for sites covers a plan that touches   |
|                 | one of them (ADR 0049)                                      |
| A source        | Reached or not, when, and whether it reported findings or   |
|                 | that there is nothing. Findings outside the envelope are    |
|                 | counted and dropped. So are the records that can tell       |
|                 | nothing about a risk (ADR 0048)                             |
| The ways out    | The route in the plan, primary, and the second way code     |
|                 | found, if any (ADR 0052). Each is said to be open only when |
|                 | a source for access and traffic answered that speaks for    |
|                 | more than sites (ADR 0049), and lost when a closure lies on |
|                 | it and there is no way round (ADR 0053). Otherwise not      |
|                 | listed: policy counts it as missing                         |
| Check-ins       | From the window, at the profile's longest gap               |
"""

import datetime
from collections.abc import Mapping, Sequence
from typing import Any

import shapely
from shapely.geometry import shape

from agents.envelope import Envelope, lies_on, near, place
from agents.sources.answer import Answer
from agents.sources.clock import stamp
from agents.sources.outlines import Outlines
from agents.sources.registry import Registry, Source

# The keys of a finding that the verdict decision reads (its input schema).
VERDICT_KEYS = ("id", "source", "kind", "severity", "certainty", "response", "method", "relation", "meets", "expires")


def country(outlines: Outlines, plan: Mapping[str, Any]) -> str | None:
    """The ISO 3166-1 code of the country that holds the destination's first
    point, or None."""
    point = shape(dict(plan["destination"][0]["geometry"])).representative_point()
    for code in sorted(outlines.codes):
        if len(code) != 2:
            continue
        outline = outlines.get(code)
        if outline is not None and shapely.contains(shape(dict(outline)), point):
            found: str = code
            return found
    return None


def covered(source: Source, where: str | None, envelope: Envelope, outlines: Outlines) -> bool:
    """Whether the source's coverage includes the envelope (ADR 0021). A
    coverage of states must contain all of it: a state's roads feed knows
    nothing of the next state's. A source that speaks only for sites, such as
    parks, covers an envelope that touches one (ADR 0049)."""
    coverage = source.coverage
    if coverage is None or coverage.kind == "global":
        return True
    if coverage.kind == "states":
        return outlines.within_states(envelope.geojson(), coverage.codes)
    if coverage.kind == "sites":
        return bool(outlines.sites_touching(envelope.geojson(), coverage.codes[0]))
    if where is None:
        return True
    if coverage.kind == "countries":
        return where in coverage.codes
    return where not in coverage.codes


def report(answer: Answer | None, source: Source, is_covered: bool, envelope: Envelope) -> dict[str, Any]:
    """One source's facts, and the findings it gives that fall in the
    envelope. A source that does not cover it was not asked."""
    facts: dict[str, Any] = {"id": source.id, "covered": is_covered, "reached": False, "findings": []}
    if not is_covered or answer is None or not answer.reached:
        if answer is not None and answer.problem:
            facts["problem"] = answer.problem
        return facts
    placed = [found for found in (place(candidate, envelope) for candidate in answer.findings) if found is not None]
    left_out = sum(place(record, envelope) is not None for record in answer.left_out)
    facts["reached"] = True
    facts["fetched"] = stamp(answer.fetched) if answer.fetched else None
    if answer.findings or not answer.nothing:
        facts["reported"] = "findings"
        everything = len(answer.findings) + len(answer.left_out) + answer.set_aside
        facts["outside"] = everything - len(placed) - left_out
        if left_out:
            facts["left_out"] = left_out
    else:
        facts["reported"] = "nothing"
    facts["findings"] = placed
    return facts


def ledger_facts(report_: Mapping[str, Any]) -> dict[str, Any]:
    """A report's facts as the briefing's ledger writes them."""
    keys = ("covered", "reached", "fetched", "reported", "outside", "left_out")
    return {key: report_[key] for key in keys if key in report_}


def policy_facts(report_: Mapping[str, Any]) -> dict[str, Any]:
    """A report's facts as the sufficiency and verdict decisions read them."""
    return {key: report_[key] for key in ("id", "covered", "reached", "fetched", "reported") if key in report_}


def findings(reports: Sequence[Mapping[str, Any]], domains: Sequence[str]) -> list[dict[str, Any]]:
    """Every finding placed in the envelope, once each, in the order of the
    domains and then of their ids."""
    seen: dict[str, dict[str, Any]] = {}
    for one in reports:
        for found in one["findings"]:
            seen.setdefault(found["id"], dict(found))
    return sorted(seen.values(), key=lambda found: (domains.index(found["domain"]), found["id"]))


def for_verdict(found: Mapping[str, Any]) -> dict[str, Any]:
    """A finding as the verdict decision reads it."""
    return {key: found[key] for key in VERDICT_KEYS if key in found}


def ways_out(
    found: Sequence[Mapping[str, Any]],
    reports: Sequence[Mapping[str, Any]],
    registry: Registry,
    envelope: Envelope,
    rounds: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """The ways out code can speak for: the plan's own, and the second one
    code found, which stands apart from it (ADR 0052). Each is lost when a
    closure lies on it (ADR 0031) and `rounds` holds no way round it
    (ways.py), open when a source for access and traffic answered, and
    otherwise not listed. A closure of another road is a condition.

    A source that speaks only for sites never opens one. A park's alerts say
    nothing of the road outside the park (ADR 0049)."""
    closures = [one for one in found if one["kind"] == "closure"]
    answered = any(one["reached"] and _speaks_for_roads(registry[one["id"]]) for one in reports)
    rounds = rounds or {}
    listed: list[dict[str, Any]] = []
    for way, says in (
        (envelope.way_out, {"role": "primary"}),
        (envelope.second_way_out, {"role": "alternate", "independent": True}),
    ):
        if way is None:
            continue
        lost = says["role"] not in rounds and any(lies_on(one, way, envelope) for one in closures)
        if lost or answered:
            listed.append({**says, "lost": lost})
    return listed


def leave_by(found: Mapping[str, Any], ways: Sequence[Mapping[str, Any]], envelope: Envelope) -> str:
    """The way out to take if a condition comes about (ADR 0031): the second
    one, when it is open and the finding is near the first and not near it.
    Otherwise the plan's own."""
    second = envelope.second_way_out
    opened = any(way["role"] == "alternate" and not way["lost"] for way in ways)
    if second is not None and opened and near(found, envelope.way_out, envelope) and not near(found, second, envelope):
        return "egress-alternate"
    return "egress-primary"


def _speaks_for_roads(source: Source) -> bool:
    if "access-and-traffic" not in source.domains:
        return False
    return source.coverage is None or source.coverage.kind != "sites"


def check_ins(start: str, end: str, gap_hours: float) -> list[str]:
    """Check-in times from the window's start, one each gap, and the end
    itself, so no stretch is longer than the gap."""
    first, last = _time(start), _time(end)
    step = datetime.timedelta(hours=gap_hours)
    times = []
    moment = first + step
    while moment < last:
        times.append(stamp(moment))
        moment += step
    times.append(stamp(last))
    return times


def _time(text: str) -> datetime.datetime:
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC)
