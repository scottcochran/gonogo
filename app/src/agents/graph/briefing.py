"""briefing.py: the briefing, packaged and checked against its schema
(ADR 0020).

A run makes one briefing, whatever happened, except when admission refused
the request: then there is nothing to brief, and the run ends with the
refusal's plain reason. Each outcome has its sections (app/schemas/README.md):

| Outcome      | When                                   | Verdict and summary     |
| ------------ | -------------------------------------- | ----------------------- |
| assessed     | Policy reached a verdict               | Policy's, and the model's summary if release let it through |
| emergency    | Admission took the emergency path      | None                    |
| not-assessed | Policy could not be asked, or answered | do-not-proceed, reason  |
|              | outside its schema                     | policy-unavailable      |

Every briefing is checked against briefing.v1 before it is kept. One that
fails is a fault in this code, and is raised, never stored.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from agents.envelope import route_length_m, route_minutes
from agents.graph import facts
from agents.graph.services import Services

BRIEFING = "urn:gonogo:schema:briefing:v1"


class Unpackable(Exception):  # noqa: N818 - says what the briefing is
    """The briefing this code made does not match its schema."""


def provenance(state: Mapping[str, Any], services: Services) -> dict[str, Any]:
    models = []
    for used in state.get("models", []):
        if used not in models:
            models.append(used)
    about = services.about
    return {
        "policy": {"digest": about.digest, "contract": about.contract},
        "decisions": list(state.get("decisions", [])),
        "models": models,
        "cloud": about.cloud,
        "app": {"version": about.version},
    }


def ledger(
    services: Services,
    asked: Sequence[str],
    link_only: Sequence[str],
    reports: Sequence[Mapping[str, Any]],
    statuses: Mapping[str, str] | None,
) -> list[dict[str, Any]]:
    """One line for each source asked and each listed for the user to check.
    The status is policy's; without one, only a link-only source has any."""
    by_id = {report["id"]: report for report in reports}
    lines = []
    for identifier in sorted(set(asked) | set(link_only)):
        source = services.registry[identifier]
        line: dict[str, Any] = {
            "id": identifier,
            "name": source.name,
            "link": source.link,
            "domains": list(source.domains),
        }
        if identifier in link_only:
            line["status"] = "link-only"
        else:
            if statuses is not None and identifier in statuses:
                line["status"] = statuses[identifier]
            report = by_id.get(identifier, {"covered": True, "reached": False})
            line["facts"] = facts.ledger_facts(report)
        lines.append(line)
    return lines


_ROUND = ("distance_m", "duration_minutes", "avoids")


def routes(
    plan: Mapping[str, Any],
    margins: Mapping[str, Any],
    ways_out: Sequence[Mapping[str, Any]],
    routed: Mapping[str, Any],
    rounds: Mapping[str, Any],
) -> dict[str, Any]:
    """The plan's own way for each leg, and the second way out, or why there
    is none (ADR 0052). A way out that goes round a closure is drawn as it
    goes, and names the closures it avoids (ADR 0053). A way the router drew
    has the router's length and time. One drawn by hand has its own length,
    at the speed policy assumes."""
    lost = {way["role"]: way["lost"] for way in ways_out}
    found: dict[str, Any] = {}
    for leg in ("ingress", "egress"):
        route = plan[leg]["route"]
        measured = routed.get(leg) or {
            "distance_m": round(route_length_m(route)),
            "duration_minutes": route_minutes(route, margins[leg]["speed_kmh"]),
        }
        line: dict[str, Any] = {"id": f"{leg}-primary", "role": "primary", "geometry": route, **measured}
        if leg == "egress":
            line["lost"] = lost.get("primary", False)
        found[leg] = [line]
    second = routed.get("second")
    if second is not None:
        found["egress"].append(
            {
                "id": "egress-alternate",
                "role": "alternate",
                "geometry": second["route"],
                "distance_m": second["distance_m"],
                "duration_minutes": second["duration_minutes"],
                "lost": lost.get("alternate", False),
                "independent": True,
            }
        )
    for line in found["egress"]:
        way = rounds.get(line["role"])
        if way is not None:
            line.update({"geometry": way["route"], **{key: way[key] for key in _ROUND}})
    for key in ("no_second_way", "data_date"):
        if key in routed:
            found[key] = routed[key]
    return found


def emergency_plan(
    decision: Mapping[str, Any],
    triggers: Sequence[Mapping[str, str]],
    check_ins: Sequence[str],
    facilities: Sequence[Mapping[str, Any]],
    lists: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """The emergency plan: the nearest places the facility sources listed,
    and each list that was asked (ADR 0050). A kind that policy requires and
    no list gave is a shortfall on the verdict."""
    return {
        "facilities": [dict(place) for place in facilities],
        "lists": [dict(line) for line in lists],
        "numbers": list(decision.get("numbers", [])),
        "instructions": list(decision.get("instructions", [])),
        "triggers": list(triggers),
        "communications": {"gaps": []},
        "check_ins": list(check_ins),
    }


def check(briefing: Mapping[str, Any], services: Services) -> dict[str, Any]:
    """The briefing, once it matches its schema. Raises Unpackable if not."""
    faults = services.documents.faults(BRIEFING, briefing)
    if faults:
        raise Unpackable("the briefing does not match briefing.v1: " + "; ".join(faults))
    return dict(briefing)
