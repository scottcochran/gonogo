"""words.py: the plain words the pack's PDF uses for the names policy uses.

The same words as the web app's, in web/src/lib/briefing.ts, so a briefing
reads the same on paper as on screen. tests/test_pack.py fails if the two
differ. Both are provisional until a person reviews them (ADR 0020).
"""

from collections.abc import Mapping
from typing import Any

FAILURE_WORD = "Not recommended"
FAILURE_SENTENCE = (
    "Not recommended, because the assessment could not be completed. No source is behind this answer: "
    "the part of the service that applies the rules did not answer."
)
FAILURE_NOTICE = (
    "No assessment was made. This briefing holds what the run had gathered before it stopped. "
    "The absence of a warning in it means nothing."
)

# In place of the summary, when the pack leaves a source's results out. The
# notice policy has for a missing summary gives another reason, one that
# would be untrue here.
SUMMARY_LEFT_OUT = (
    "No summary is in this pack, because it tells results that may not be passed on. "
    "The verdict is complete without it."
)

VERDICT_WORDS = {
    "proceed": "No reason found not to go",
    "insufficient-information": "Not enough information",
    "do-not-proceed": "Not recommended",
}

DOMAIN_WORDS = {
    "advisories": "Advisories",
    "weather": "Weather",
    "hazards": "Hazards",
    "access-and-traffic": "Access and traffic",
    "health": "Health",
    "security": "Security",
    "seasonal-and-historical": "Seasonal and historical",
}

STATUS_WORDS = {
    "answered": "Answered",
    "empty": "Answered, with nothing for this plan",
    "stale": "Too old to rely on",
    "unreachable": "Could not be reached",
    "not-covered": "Does not cover this plan",
    "link-only": "Not asked: check it yourself",
}


def status(line: Mapping[str, Any]) -> str:
    """What a ledger line says, as the web app's. A line policy gave no
    status is described from its facts."""
    if "status" in line:
        return STATUS_WORDS[line["status"]]
    facts = line.get("facts")
    if facts is None:
        return STATUS_WORDS["link-only"]
    if not facts["covered"]:
        return STATUS_WORDS["not-covered"]
    if not facts["reached"]:
        return STATUS_WORDS["unreachable"]
    return STATUS_WORDS["empty" if facts.get("reported") == "nothing" else "answered"]


def left_out(line: Mapping[str, Any]) -> str:
    """How many of a source's records can tell nothing about a risk, as the
    web app says it (ADR 0048). Nothing where there is none."""
    count = line.get("facts", {}).get("left_out", 0)
    if not count:
        return ""
    if count == 1:
        return "1 record here cannot tell of a risk, and is not listed."
    return f"{count} records here cannot tell of a risk, and are not listed."


def distance(metres: float) -> str:
    """As the web app writes it: in kilometres and in miles."""
    if metres < 1000:
        return f"{metres:g} m"
    return f"{metres / 1000:.1f} km ({metres / 1609.344:.1f} mi)"


def duration(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min" if rest else f"{hours} h"


# The lists do not say whether a station is staffed (ADR 0050).
FACILITY_WORDS = {
    "hospital": "Hospital",
    "shelter": "Shelter",
    "station": "Station",
}

FACILITY_PLURALS = {"hospital": "hospitals", "shelter": "open shelters", "station": "stations"}

# What the lists cannot tell, said wherever a place is listed (ADR 0050).
FACILITY_LIMITS = (
    "Distances are in a straight line. The way by road is longer. The lists do not say which hospital has an "
    "emergency department, or whether a station is staffed. Check before you rely on one."
)


def none_listed(plan: Mapping[str, Any]) -> list[str]:
    """For each kind with no place listed, why, as the web app says it: no
    list covers the place, the list did not answer, or it answered and
    nothing is near enough. A pack says when it left them out. A briefing made before the lists were named does
    not say which, and neither does this."""
    facilities = plan.get("facilities", [])
    if "lists" not in plan:
        return [] if facilities else ["No hospital, shelter or station is listed."]
    said = []
    for kind, plural in FACILITY_PLURALS.items():
        if any(each["kind"] == kind for each in facilities):
            continue
        lists = [each for each in plan["lists"] if kind in each["kinds"]]
        silent = [each["name"] for each in lists if not each["reached"]]
        withheld = [each["name"] for each in lists if each.get("withheld")]
        if withheld:
            said.append(f"The {plural} are left out of this copy: {', '.join(withheld)} may not be passed on.")
        elif not lists:
            said.append(f"No list of {plural} covers this place.")
        elif len(silent) == len(lists):
            said.append(
                f"The list of {plural} did not answer: {', '.join(silent)}. None is shown, and some may be near."
            )
        else:
            rest = f" {', '.join(silent)} did not answer." if silent else ""
            said.append(f"No {plural} were found within the distance this kind of plan allows.{rest}")
    return said


PROFILE_WORDS = {
    "travel": "Travel",
    "camping": "Camping",
    "event": "An event",
    "mission": "A mission",
    "emergency-response": "Emergency response",
}

MODE_WORDS = {"drive": "by car", "cycle": "by bicycle", "walk": "on foot"}

ELEMENT_WORDS = {
    "egress-primary": "a main way out",
    "egress-alternate": "a second way out that stands apart from the first",
    "hospital": "a hospital within reach",
    "shelter": "a shelter",
    "station": "a staffed station",
    "numbers": "emergency numbers",
    "check-ins": "times to check in",
}

# Why there is no second way out (ADR 0052).
NO_SECOND_WAY_WORDS = {
    "drawn-by-hand": "No second way out was looked for, because the way out was drawn by hand.",
    "none-found": "No second way out was found that stands apart from the first.",
    "not-looked-for": "No second way out was looked for, because the router could not be asked.",
}

BLOCK_WORDS = {
    "verdict.blocks.closure": "An official closure covers the plan.",
    "verdict.blocks.any-closure": "A closure covers the plan.",
    "verdict.blocks.evacuation": "An evacuation order covers the plan.",
    "verdict.blocks.do-not-travel": "An advisory says not to travel to the destination.",
    "verdict.blocks.history": "What happened here in past years blocks this plan.",
    "verdict.blocks.threshold": "Its levels reach this kind of plan's limit.",
    "verdict.blocks.egress-lost": "Every way out is lost: a closure lies on each, with no way round.",
}

CONDITION_WORDS = {
    "verdict.condition.expired": "It has expired. It is listed so that you can check.",
    "verdict.condition.in-margin": "It is near the plan, not on it.",
    "verdict.condition.extracted": "Its levels were read from the source's own words, so it cannot block alone.",
    "verdict.condition.baseline": "It is about past years, not now.",
    "verdict.condition.low-tier": "Its source is not one that can block alone.",
    "verdict.condition.below-severity": "It is below this kind of plan's limit for severity.",
    "verdict.condition.below-certainty": "It is below this kind of plan's limit for certainty.",
}


def blocker(rule: str) -> str:
    return BLOCK_WORDS.get(rule, f"It blocks this plan ({rule}).")


def condition(rule: str) -> str:
    return CONDITION_WORDS.get(rule, f"It does not block, and still matters ({rule}).")


def shortfall(entry: Mapping[str, str], headline: str | None) -> str:
    """One sentence for what a shortfall says is missing, as the web app's."""
    rule = entry["rule"]
    if rule == "verdict.short.domain":
        domain = entry.get("domain")
        if domain is None:
            return "Not enough sources answered."
        return f"Not enough sources answered for {DOMAIN_WORDS[domain].lower()}."
    if rule == "verdict.short.emergency":
        return f"The emergency plan is missing {ELEMENT_WORDS.get(entry.get('element', ''), 'a part it needs')}."
    if rule == "verdict.short.emergency-not-judged":
        return "The emergency plan could not be checked."
    if rule == "verdict.short.sources-not-judged":
        return "Whether enough sources answered could not be checked."
    if rule == "verdict.short.profile-limits-not-defined":
        return "This kind of plan has no limits set yet, so no source can settle it either way."
    if rule == "verdict.short.unsettled":
        return "A finding could not be weighed." if headline is None else f"A finding could not be weighed: {headline}"
    return f"Something is missing ({rule})."
