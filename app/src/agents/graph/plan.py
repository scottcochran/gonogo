"""plan.py: from intake's answer to a confirmed plan (ADR 0017, 0018, 0044).

Intake gives the plan as far as the request states it, with places by name.
The rest comes from the user, at an interrupt: every place is marked on the
map, and every route is one the router offered or one drawn by hand (ADR 0024,
0044). The graph does not ask which. So a run always stops once, to show the user the draft and
ask for what it lacks, and resumes with the whole plan.

The answer the user gives is checked against the confirmed plan in
plan.v1. One that is short or wrong is not guessed at: the user is asked
again, and told what is wrong by place and rule.

Code fills in a way out that was not given, as the way in reversed, before
a plan exists (plan.v1).
"""

import datetime
from collections.abc import Mapping
from typing import Any

from agents.graph.services import Documents

CONFIRMED = "urn:gonogo:schema:plan:v1#/$defs/confirmed"

# What a confirmed plan needs, by the name the question gives each part.
PARTS = (
    "profile",
    "destination",
    "destination.location",
    "ingress.place",
    "ingress.location",
    "ingress.mode",
    "ingress.route",
    "egress.place",
    "egress.location",
    "egress.mode",
    "egress.route",
    "window.arrive",
    "window.depart",
    "window.time_zone",
)


def draft(answer: Mapping[str, Any] | None) -> dict[str, Any]:
    """The draft plan from intake's answer, or an empty one when intake
    gave none. Times are written as the plan writes them; one that cannot be
    is left out, to be asked for."""
    given = dict(answer.get("plan", {})) if answer else {}
    plan: dict[str, Any] = {}
    if "profile" in given:
        plan["profile"] = given["profile"]
    if given.get("destination"):
        plan["destination"] = [{"name": place["name"]} for place in given["destination"]]
    for leg in ("ingress", "egress"):
        if given.get(leg):
            plan[leg] = {key: value for key, value in given[leg].items() if key in ("place", "mode")}
    if "egress" not in plan and "ingress" in plan:
        plan["egress"] = dict(plan["ingress"])
    window = {}
    for key in ("arrive", "depart"):
        moment = _utc(given.get("window", {}).get(key))
        if moment is not None:
            window[key] = moment
    if "time_zone" in given.get("window", {}):
        window["time_zone"] = given["window"]["time_zone"]
    if window:
        plan["window"] = window
    return plan


def missing(plan: Mapping[str, Any]) -> list[str]:
    """The parts a confirmed plan needs that this one lacks, in order."""
    lacking = []
    if "profile" not in plan:
        lacking.append("profile")
    places = plan.get("destination", [])
    if not places:
        lacking.append("destination")
    elif any("geometry" not in place for place in places):
        lacking.append("destination.location")
    for leg in ("ingress", "egress"):
        part = plan.get(leg, {})
        if "place" not in part:
            lacking.append(f"{leg}.place")
        elif "geometry" not in part["place"]:
            lacking.append(f"{leg}.location")
        for key in ("mode", "route"):
            if key not in part:
                lacking.append(f"{leg}.{key}")
    for key in ("arrive", "depart", "time_zone"):
        if key not in plan.get("window", {}):
            lacking.append(f"window.{key}")
    return lacking


def question(plan: Mapping[str, Any], problem: str | None) -> dict[str, Any]:
    """What the run asks the user at the interrupt: the draft, what it
    lacks, and what was wrong with the last answer."""
    asked: dict[str, Any] = {"ask": "plan", "draft": dict(plan), "missing": missing(plan)}
    if problem:
        asked["problem"] = problem
    return asked


def confirm(answer: Any, documents: Documents) -> tuple[dict[str, Any] | None, str | None]:
    """The user's answer as a confirmed plan, or the problem with it."""
    if not isinstance(answer, dict) or not isinstance(answer.get("plan"), dict):
        return None, "the answer is not a plan"
    plan = answer["plan"]
    faults = documents.faults(CONFIRMED, plan)
    if faults:
        return None, "the plan is not whole: " + "; ".join(faults)
    if plan["window"]["depart"] <= plan["window"]["arrive"]:
        return None, "the plan leaves before it arrives"
    return plan, None


def _utc(text: Any) -> str | None:
    """A time with an offset, in UTC to the second with Z, or None."""
    if not isinstance(text, str):
        return None
    try:
        moment = datetime.datetime.fromisoformat(text.upper())
    except ValueError:
        return None
    if moment.tzinfo is None:
        return None
    return moment.astimezone(datetime.UTC).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
