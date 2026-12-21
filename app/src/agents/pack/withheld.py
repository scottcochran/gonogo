"""withheld.py: what a pack leaves out, and says it left out (ADR 0021, 0037).

A source whose terms forbid passing its results on, or whose terms nobody has
read, cannot have its results in a pack. Its findings, its emergency points
and its coverage gaps are taken out of the pack's copy of the briefing, which
still meets the briefing schema. What was taken out is named by source, with
how many and where to check, on the PDF's first page and in the read-me.

The verdict and policy's sentence stay: they are gonogo's own. The summary
goes when anything is left out. It tells the results again in its own words,
and cutting single sentences out of it could change what the rest say. The
schema wants a notice in its place, and the notice gives the true reason.
"""

import copy
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from agents.pack.words import SUMMARY_LEFT_OUT
from agents.sources.registry import Registry


@dataclass(slots=True)
class Left:
    """One source's results left out of a pack."""

    source: str
    name: str
    link: str
    findings: int = 0
    facilities: int = 0
    gaps: int = 0
    domains: set[str] = field(default_factory=set)


def may_pass_on(source: str, registry: Registry) -> bool:
    """Whether a source's results may go into a pack: its terms were read,
    and allow it."""
    found = registry.get(source)
    if found is None or found.licence is None or found.licence.reading is None:
        return False
    return found.licence.reading.redistribute


def for_the_pack(briefing: Mapping[str, Any], registry: Registry) -> tuple[dict[str, Any], list[Left]]:
    """The pack's copy of the briefing, and what was left out of it, in the
    order of the ledger."""
    kept = copy.deepcopy(dict(briefing))
    ledger = {line["id"]: line for line in briefing.get("sources", [])}
    left: dict[str, Left] = {}

    def leave(source: str) -> Left:
        line = ledger.get(source, {})
        known = registry.get(source)
        name = line.get("name") or (known.name if known else source)
        link = line.get("link") or (known.link if known else "")
        return left.setdefault(source, Left(source=source, name=name, link=link))

    findings = []
    for finding in kept.get("findings", []):
        source = finding["source"]["id"]
        if may_pass_on(source, registry):
            findings.append(finding)
        else:
            entry = leave(source)
            entry.findings += 1
            entry.domains.add(finding["domain"])
    kept["findings"] = findings

    plan = kept.get("emergency_plan")
    if plan is not None:
        facilities = []
        taken = set()
        for facility in plan.get("facilities", []):
            if may_pass_on(facility["source"], registry):
                facilities.append(facility)
            else:
                leave(facility["source"]).facilities += 1
                taken.add(facility["source"])
        plan["facilities"] = facilities
        # A list whose places were taken out says so: no shelter here must
        # not read as none found (ADR 0050).
        for listed in plan.get("lists", []):
            if listed["id"] in taken:
                listed["withheld"] = True
        gaps = []
        for gap in plan.get("communications", {}).get("gaps", []):
            if may_pass_on(gap["source"], registry):
                gaps.append(gap)
            else:
                leave(gap["source"]).gaps += 1
        if "communications" in plan:
            plan["communications"]["gaps"] = gaps

    if left and kept.pop("summary", None) is not None:
        kept["notices"] = [*kept.get("notices", []), {"key": "summary-withheld", "text": SUMMARY_LEFT_OUT}]

    order = list(ledger)
    return kept, sorted(left.values(), key=lambda each: order.index(each.source) if each.source in order else 0)
