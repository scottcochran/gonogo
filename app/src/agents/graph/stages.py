"""stages.py: the stages of the assessment graph, in order (ADR 0018).

Each stage reads the state, asks what it must, and says which stage comes
next. The order is fixed here, in code:

  admit_request   phrases, the classifier and admission, at the request
  intake          the model's plan, and admission again on a suggestion
  complete_plan   the user marks places, draws routes, fills what is left
  admit_plan      admission at the plan: the profile's margins and limits
  envelope        the second way out, the envelope over both, and
                  admission at its size
  source_plan     policy lists the sources; the specialists fan out
  specialist      one per domain, in parallel, each asking its sources,
                  and one more for the lists of hospitals, shelters and
                  stations
  sufficiency     policy judges what came back
  emergency       code's facts, policy's check of the emergency plan
  verdict         policy's verdict, and a turn-back trigger per condition
  narrate         the model's summary, and the classifier on it
  release         code's checks, policy's release, the briefing packaged

Three ends besides the briefing: a refusal (no briefing), the emergency
briefing, and the briefing policy could not assess. Policy failing at any
stage ends the run in the last of these (ADR 0026). A model failing does
not: what policy is told shows it, and policy decides.

What a model step spends is added to the run's tokens, which admission is
told at the plan and envelope stages (ADR 0034).
"""

import asyncio
import datetime
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from langgraph.graph import END
from langgraph.runtime import Runtime
from langgraph.types import Command, Send, interrupt

from agents.envelope import Envelope, EnvelopeError, Margins, build
from agents.graph import briefing as package
from agents.graph import checks, facts, nearest, phrases, ways
from agents.graph import plan as plans
from agents.graph.services import Services
from agents.graph.state import State
from agents.models.answer import Answer, ModelFailure
from agents.models.prompt import prompt_for
from agents.models.roles import classify_material, confidences, intake_material, narrate_material
from agents.policy.client import Decision, PolicyFailure, Unavailable
from agents.sources.answer import Answer as SourceAnswer
from agents.sources.answer import not_reached
from agents.sources.clock import stamp
from agents.sources.facilities import Listed, not_listed
from agents.sources.question import Window

# The labels each decision point acts on (policy/bundle/gonogo/labels). The
# classifier is asked about these on the request, and on the summary.
ADMISSION_LABELS = ("emergency-in-progress", "out-of-scope", "abusive", "instruction-override")
RELEASE_LABELS = ("claims-safety", "unmarked-background")

# vocabulary.domains, in order: the specialists, and the order of findings.
DOMAINS = (
    "advisories",
    "weather",
    "hazards",
    "access-and-traffic",
    "health",
    "security",
    "seasonal-and-historical",
)

type Update = dict[str, Any]
type Stage = Callable[[Any, Services], Awaitable[Command[str] | Update]]


def stage(work: Stage) -> Callable[[Any, Runtime[Services]], Awaitable[Command[str] | Update]]:
    """A stage as LangGraph runs it: given the run's services, and ending
    the run as not assessed if policy fails (ADR 0026)."""

    async def run(state: Any, runtime: Runtime[Services]) -> Command[str] | Update:
        try:
            return await work(state, runtime.context)
        except PolicyFailure as failure:
            return Command(goto="not_assessed", update={"ended": {"kind": "not-assessed", "why": str(failure)}})

    run.__name__ = work.__name__
    return run


# The request


async def admit_request(state: State, services: Services) -> Command[str]:
    """Phrases matched by code, the classifier's labels, and admission. A
    matched phrase needs no model: the classifier is not asked."""
    update: Update = {"started": _now(services), "decisions": [], "models": [], "tokens": 0}
    matched = phrases.matched(state["request"])
    labels: dict[str, float] = {}
    if not matched:
        labels = await _classify(state["request"], ADMISSION_LABELS, services, update)
    signals = {"phrase_matched": matched, "labels": labels, "suggested": []}
    update["signals"] = signals
    return await _admit_request(state, signals, services, update, then="intake")


async def intake(state: State, services: Services) -> Command[str]:
    """The model turns the request into a draft plan. A model that fails
    leaves the draft empty: the user gives the whole plan instead. A label it
    suggests makes the classifier look, and admission is asked again."""
    update: Update = {"decisions": [], "models": [], "tokens": 0}
    answer = await _ask("intake", None, intake_material(state["request"]), services, update)
    update["draft"] = plans.draft(answer.output if answer else None)
    suggested = [label["label"] for label in answer.output["suggested_labels"]] if answer else []
    if not suggested:
        return Command(goto="complete_plan", update=update)
    signals: dict[str, Any] = dict(state["signals"])
    looked = await _classify(state["request"], suggested, services, update)
    signals["labels"] = {**signals["labels"], **looked}
    signals["suggested"] = [{"role": "intake", "label": label} for label in suggested]
    update["signals"] = signals
    return await _admit_request(state, signals, services, update, then="complete_plan")


async def complete_plan(state: State, services: Services) -> Command[str]:
    """Ask the user for the plan, and check what comes back. A plan that is
    not whole is asked for again, with what is wrong."""
    answer = interrupt(plans.question(state.get("draft", {}), state.get("problem")))
    plan, problem = plans.confirm(answer, services.documents)
    if plan is None:
        given = answer.get("plan") if isinstance(answer, dict) and isinstance(answer.get("plan"), dict) else None
        return Command(goto="complete_plan", update={"problem": problem, "draft": given or state.get("draft", {})})
    return Command(goto="admit_plan", update={"plan": plan, "problem": ""})


async def admit_plan(state: State, services: Services) -> Command[str]:
    """Admission at the plan: the profile's margins, limits and emergency
    plan, and the run's tokens so far."""
    plan = state["plan"]
    update: Update = {"decisions": []}
    question = {
        "now": _now(services),
        "stage": "plan",
        "counts": {"run": {"tokens": state["tokens"]}},
        "plan": {
            "profile": plan["profile"],
            "ingress": {"mode": plan["ingress"]["mode"]},
            "egress": {"mode": plan["egress"]["mode"]},
        },
    }
    result = await _decide("admission", question, services, update)
    if result["outcome"] != "admit":
        return _not_admitted(result, update)
    update["admitted"] = result
    return Command(goto="envelope", update=update)


async def envelope(state: State, services: Services) -> Command[str]:
    """The second way out from the router (ADR 0052), the envelope from the
    plan, both ways out and the margins, and admission at its size. A plan the
    envelope cannot be built from goes back to the user."""
    routed = await ways.find(state["plan"], state["admitted"]["emergency_plan"]["egress"], services.router)
    try:
        built = _envelope({**state, "routed": routed})
    except EnvelopeError as error:
        return Command(goto="complete_plan", update={"problem": str(error), "draft": state["plan"]})
    update: Update = {"decisions": [], "routed": routed}
    question = {
        "now": _now(services),
        "stage": "envelope",
        "counts": {"run": {"tokens": state["tokens"]}},
        "plan": {"profile": state["plan"]["profile"]},
        "envelope": built.size(),
    }
    result = await _decide("admission", question, services, update)
    if result["outcome"] != "admit":
        return _not_admitted(result, update)
    update["place"] = {"country": facts.country(services.outlines, state["plan"])}
    return Command(goto="source_plan", update=update)


# The sources


async def source_plan(state: State, services: Services) -> Command[str]:
    """Policy lists the sources. Each is asked by the specialist of the
    first domain it is listed under, so none is asked twice. The facility
    sources are asked beside them (ADR 0050). The deadline counts from here
    (ADR 0018)."""
    built = _envelope(state)
    update: Update = {"decisions": []}
    question = {
        "now": _now(services),
        "profile": state["plan"]["profile"],
        "envelope": {"window": {"start": stamp(built.start)}},
    }
    result = await _decide("sources.plan", question, services, update)
    if not result["ok"]:
        raise Unavailable("the source plan gave no list of sources")
    seconds = state["admitted"]["limits"]["run"]["deadline_seconds"]
    deadline = stamp(services.clock() + datetime.timedelta(seconds=seconds))
    update["asked"] = result
    update["deadline"] = deadline
    by_domain: dict[str, list[str]] = {}
    placed: set[str] = set()
    for line in result["ask"]:
        if line["source"] not in placed:
            placed.add(line["source"])
            by_domain.setdefault(line["domain"], []).append(line["source"])
    task = {
        "plan": state["plan"],
        "admitted": state["admitted"],
        "routed": state.get("routed", {}),
        "country": state.get("place", {}).get("country"),
        "deadline": deadline,
        "baselines": result["baselines"],
    }
    sends = [
        Send("specialist", {"domain": domain, "sources": by_domain[domain], **task})
        for domain in DOMAINS
        if domain in by_domain
    ]
    sends.append(Send("specialist", {"lists": True, **task}))
    return Command(goto=sends, update=update)


async def specialist(task: Mapping[str, Any], services: Services) -> Update:
    """One domain's sources, asked at once, each through its adapter
    (ADR 0022). A source that has not answered by the deadline is not
    reached; one that fails does not stop the others. A source of the past is
    counted by policy's numbers (ADR 0051). One specialist asks the facility
    sources, in the same way."""
    if task.get("lists"):
        return await _facilities(task, services)
    built = _envelope(task)
    area = built.geojson()
    window = Window(start=built.start, end=built.end)
    sources = [services.registry[identifier] for identifier in task["sources"]]
    covering = {source.id: facts.covered(source, task["country"], built, services.outlines) for source in sources}
    asking = {
        source.id: asyncio.ensure_future(
            services.asker.ask(source, area, window)
            if source.history is None
            else services.asker.past(source, area, window, task["baselines"])
        )
        for source in sources
        if covering[source.id]
    }
    left = (_time(task["deadline"]) - services.clock()).total_seconds()
    if asking:
        await asyncio.wait(asking.values(), timeout=max(left, 0))
    reports = []
    for source in sources:
        answer: SourceAnswer | None = None
        if source.id in asking:
            answer = _answered(source.id, asking[source.id])
        reports.append(facts.report(answer, source, covering[source.id], built))
    return {"reports": reports}


async def _facilities(task: Mapping[str, Any], services: Services) -> Update:
    """The facility sources that cover the plan, asked at once for the
    places near the destination (ADR 0050). Policy says how near, by kind:
    admission returned the profile's table."""
    plan, table = task["plan"], task["admitted"]["emergency_plan"]["facilities"]
    built = _envelope(task)
    sources = nearest.sources(services.registry, task["country"], built, services.outlines)
    try:
        areas = nearest.areas(plan, table)
    except ValueError as error:
        # An area that cannot be asked about, such as one across the 180th
        # meridian (question.py). No list was asked, and each says why.
        return {"listed": [nearest.report(not_listed(one.id, str(error)), one, plan, table) for one in sources]}
    asking = {source.id: asyncio.ensure_future(services.asker.places(source, areas)) for source in sources}
    left = (_time(task["deadline"]) - services.clock()).total_seconds()
    if asking:
        await asyncio.wait(asking.values(), timeout=max(left, 0))
    return {"listed": [nearest.report(_listed(one.id, asking[one.id]), one, plan, table) for one in sources]}


async def sufficiency(state: State, services: Services) -> Command[str]:
    built = _envelope(state)
    update: Update = {"decisions": []}
    question = {
        "now": _now(services),
        "profile": state["plan"]["profile"],
        "envelope": {"window": {"start": stamp(built.start)}},
        "sources": [facts.policy_facts(report) for report in _asked_reports(state)],
    }
    update["sufficiency"] = await _decide("sources.sufficiency", question, services, update)
    return Command(goto="emergency", update=update)


# The judgement


async def emergency(state: State, services: Services) -> Command[str]:
    """The emergency plan's facts, as code knows them, with a way round each
    closure on a way out (ADR 0053), and policy's check of them (ADR 0031)."""
    built = _envelope(state)
    reports = _asked_reports(state)
    found = facts.findings(reports, DOMAINS)
    window = {"start": stamp(built.start), "end": stamp(built.end)}
    gap = state["admitted"]["emergency_plan"]["check_in_max_gap_hours"]
    table = state["admitted"]["emergency_plan"]["egress"]
    rounds = await ways.go_round(state["plan"], state.get("routed", {}), table, found, built, services.router)
    known: dict[str, Any] = {
        "ways_out": facts.ways_out(found, reports, services.registry, built, rounds),
        "rounds": rounds,
        "check_ins": facts.check_ins(window["start"], window["end"], gap),
        "facilities": nearest.facilities(state.get("listed", [])),
    }
    update: Update = {"decisions": [], "emergency_facts": known}
    question = {
        "now": _now(services),
        "profile": state["plan"]["profile"],
        "place": _place(state),
        "envelope": {"window": window},
        "routes": {"egress": known["ways_out"]},
        "facilities": nearest.for_policy(known["facilities"]),
        "communications": {"gaps_reported": False},
        "check_ins": known["check_ins"],
    }
    update["emergency"] = await _decide("emergency", question, services, update)
    return Command(goto="verdict", update=update)


async def verdict(state: State, services: Services) -> Command[str]:
    """Policy's verdict, and one turn-back trigger for each condition, with
    the way out to take (ADR 0031)."""
    built = _envelope(state)
    reports = _asked_reports(state)
    known = state["emergency_facts"]
    update: Update = {"decisions": []}
    question = {
        "now": _now(services),
        "profile": state["plan"]["profile"],
        "place": _place(state),
        "envelope": {"window": {"start": stamp(built.start), "end": stamp(built.end)}},
        "sources": [facts.policy_facts(report) for report in reports],
        "routes": {"egress": known["ways_out"]},
        "facilities": nearest.for_policy(known["facilities"]),
        "communications": {"gaps_reported": False},
        "check_ins": known["check_ins"],
        "findings": [facts.for_verdict(found) for found in facts.findings(reports, DOMAINS)],
    }
    result = await _decide("verdict", question, services, update)
    update["verdict"] = result
    placed = {found["id"]: found for found in facts.findings(reports, DOMAINS)}
    update["triggers"] = [
        {"finding": c["finding"], "route": facts.leave_by(placed[c["finding"]], known["ways_out"], built)}
        for c in result["conditions"]
    ]
    return Command(goto="narrate", update=update)


# The words


async def narrate(state: State, services: Services) -> Command[str]:
    """The model's summary of the verdict, and the classifier's labels on
    it. A model that fails leaves no summary, and release is told so."""
    update: Update = {"decisions": [], "models": [], "tokens": 0}
    reports = _asked_reports(state)
    found = facts.findings(reports, DOMAINS)
    statuses = _statuses(state)
    material = narrate_material(
        {"class": state["verdict"]["class"], "conditions": [c["finding"] for c in state["verdict"]["conditions"]]},
        [_for_narrate(one, services) for one in found],
        [
            {"id": report["id"], "name": services.registry[report["id"]].name, "status": statuses.get(report["id"])}
            for report in reports
        ],
    )
    answer = await _ask("narrate", state["plan"]["profile"], material, services, update)
    summary: dict[str, Any] = {"answer": None, "labels": {}, "suggested": []}
    if answer is not None:
        suggested = [label["label"] for label in answer.output["suggested_labels"]]
        text = " ".join(sentence["text"] for sentence in answer.output["sentences"])
        asked = list(dict.fromkeys([*RELEASE_LABELS, *suggested]))
        summary = {
            "answer": dict(answer.output),
            "labels": await _classify(text, asked, services, update),
            "suggested": [{"role": "narrate", "label": label} for label in suggested],
        }
    update["summary"] = summary
    return Command(goto="release", update=update)


async def release(state: State, services: Services) -> Command[str]:
    """Code's checks, then policy's release: show the briefing with its
    summary, write the summary once more, show it without, or withhold it
    (ADR 0028)."""
    update: Update = {"decisions": []}
    hosts = checks.registered_hosts(services.registry)
    whole = _assessed(state, services, summary=True, notices=[])
    found_ids = [one["id"] for one in whole["findings"]]
    answer = state["summary"]["answer"]
    question = {
        "counts": {"regenerations": state.get("regenerations", 0)},
        "checks": {
            "briefing": checks.briefing_checks(whole, state["verdict"], hosts),
            "summary": checks.summary_checks(answer, state["verdict"], found_ids, hosts),
        },
        "signals": {"labels": state["summary"]["labels"], "suggested": state["summary"]["suggested"]},
    }
    result = await _decide("release", question, services, update)
    update["release"] = result
    match result["outcome"]:
        case "regenerate":
            update["regenerations"] = state.get("regenerations", 0) + 1
            return Command(goto="narrate", update=update)
        case "withhold":
            update["ended"] = {"kind": "withheld", "rules": result["rules"]}
            return Command(goto=END, update=update)
        case outcome:
            shown = _assessed(
                {**state, "decisions": [*state["decisions"], *update["decisions"]]},
                services,
                summary=outcome == "release",
                notices=result["notices"],
            )
            update["briefing"] = package.check(shown, services)
            update["ended"] = {"kind": "assessed"}
            return Command(goto=END, update=update)


# The other ends


async def emergency_briefing(state: State, services: Services) -> Update:
    """The briefing of the emergency path: no verdict and no summary. The
    fixed emergency text is the web app's, and is shown first (ADR 0031)."""
    document = {
        "schema": "briefing.v1",
        "outcome": {"kind": "emergency", "reason": state["ended"]["reason"]},
        "generated": _now(services),
        "provenance": package.provenance(state, services),
        "findings": [],
        "sources": package.ledger(services, [], [source.id for source in services.registry.link_only()], [], None),
    }
    return {"briefing": package.check(document, services)}


async def not_assessed(state: State, services: Services) -> Update:
    """The briefing policy could not assess: do-not-proceed, with the
    reason, and whatever the run had gathered (ADR 0026)."""
    reports = _asked_reports(state)
    asked = state.get("asked", {})
    document: dict[str, Any] = {
        "schema": "briefing.v1",
        "outcome": {"kind": "not-assessed", "reason": "policy-unavailable"},
        "generated": _now(services),
        "provenance": package.provenance(state, services),
        "verdict": {"class": "do-not-proceed", "reason": "policy-unavailable"},
        "findings": facts.findings(reports, DOMAINS),
        "sources": package.ledger(
            services, [line["source"] for line in asked.get("ask", [])], asked.get("link_only", []), reports, None
        ),
    }
    if "plan" in state:
        document["plan"] = state["plan"]
    return {"briefing": package.check(document, services)}


# Helpers


async def _admit_request(
    state: State, signals: Mapping[str, Any], services: Services, update: Update, then: str
) -> Command[str]:
    question = {
        "now": _now(services),
        "stage": "request",
        "request": {"bytes": len(state["request"].encode("utf-8")), "audio_seconds": 0},
        "counts": state["counts"],
        "signals": signals,
    }
    result = await _decide("admission", question, services, update)
    if result["outcome"] == "admit":
        return Command(goto=then, update=update)
    return _not_admitted(result, update)


def _not_admitted(result: Mapping[str, Any], update: Update) -> Command[str]:
    """Admission said no, or took the emergency path."""
    if result["outcome"] == "emergency":
        update["ended"] = {"kind": "emergency", "reason": result["reason"], "guidance": result.get("guidance", {})}
        return Command(goto="emergency_briefing", update=update)
    update["ended"] = {"kind": "refused", "refusals": result["refusals"], "guidance": result.get("guidance", {})}
    return Command(goto=END, update=update)


async def _decide(point: str, question: Mapping[str, Any], services: Services, update: Update) -> dict[str, Any]:
    decision: Decision = await services.policy.decide(point, question)
    update.setdefault("decisions", []).append({"point": decision.point, "id": decision.id})
    return dict(decision.result)


async def _ask(role: str, profile: str | None, content: str, services: Services, update: Update) -> Answer | None:
    """One model step, with its prompt from policy. None when it fails."""
    system, decision = await prompt_for(services.policy, role, profile)
    update.setdefault("decisions", []).append({"point": decision.point, "id": decision.id})
    try:
        answer = await services.model.answer(role, system, content)
    except ModelFailure as failure:
        update["tokens"] = update.get("tokens", 0) + failure.tokens
        return None
    update["tokens"] = update.get("tokens", 0) + answer.tokens
    update.setdefault("models", []).append({"role": role, "id": answer.model})
    return answer


async def _classify(text: str, labels: Sequence[str], services: Services, update: Update) -> dict[str, float]:
    """The classifier's confidences. None at all when it fails: policy then
    does not admit, or does not show the summary."""
    answer = await _ask("classify", None, classify_material(text, labels), services, update)
    if answer is None:
        return {}
    try:
        return confidences(answer.output, labels)
    except ModelFailure:
        return {}


def _envelope(held: Mapping[str, Any]) -> Envelope:
    """The envelope of the state, or of a specialist's task, which holds the
    same three parts of it."""
    second = held.get("routed", {}).get("second", {}).get("route")
    return build(held["plan"], Margins.from_policy(held["admitted"]["margins"]), second)


def _asked_reports(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The reports, one per source, in the order of the ids."""
    by_id = {report["id"]: report for report in state.get("reports", [])}
    return [by_id[identifier] for identifier in sorted(by_id)]


def _statuses(state: Mapping[str, Any]) -> dict[str, str]:
    return {line["id"]: line["status"] for line in state.get("sufficiency", {}).get("sources", [])}


def _place(state: Mapping[str, Any]) -> dict[str, str]:
    country = state.get("place", {}).get("country")
    return {"country": country} if country else {}


def _answered(identifier: str, task: "asyncio.Future[SourceAnswer]") -> SourceAnswer:
    if not task.done():
        task.cancel()
        return not_reached(identifier, "no answer before the run's deadline")
    error = task.exception()
    if error is not None:
        return not_reached(identifier, f"the adapter failed: {type(error).__name__}")
    return task.result()


def _listed(identifier: str, task: "asyncio.Future[Listed]") -> Listed:
    if not task.done():
        task.cancel()
        return not_listed(identifier, "no answer before the run's deadline")
    error = task.exception()
    if error is not None:
        return not_listed(identifier, f"reading the list failed: {type(error).__name__}")
    return task.result()


def _for_narrate(found: Mapping[str, Any], services: Services) -> dict[str, Any]:
    """What narrate is told of a finding: what it says, where it stands,
    and the source by name."""
    keys = ("id", "kind", "domain", "severity", "urgency", "certainty", "response", "headline", "relation", "meets")
    told = {key: found[key] for key in keys}
    told.update({key: found[key] for key in ("effective", "expires", "link") if key in found})
    told["source"] = services.registry[found["source"]["id"]].name
    return told


def _assessed(state: Mapping[str, Any], services: Services, *, summary: bool, notices: Sequence[Any]) -> dict[str, Any]:
    """The assessed briefing. With summary, the model's sentences joined;
    without, the notice release returned says so."""
    built = _envelope(state)
    reports = _asked_reports(state)
    asked = state["asked"]
    result = state["verdict"]
    verdict = {key: result[key] for key in ("class", "sentence", "rules", "blockers", "shortfalls", "conditions")}
    document: dict[str, Any] = {
        "schema": "briefing.v1",
        "outcome": {"kind": "assessed"},
        "generated": _now(services),
        "valid_until": result["valid_until"],
        "provenance": package.provenance(state, services),
        "verdict": verdict,
        "notices": [*result.get("notices", []), *notices],
        "findings": facts.findings(reports, DOMAINS),
        "sources": package.ledger(
            services,
            [line["source"] for line in asked["ask"]],
            asked["link_only"],
            reports,
            _statuses(state),
        ),
        "plan": state["plan"],
        "envelope": built.document(),
        "routes": package.routes(
            state["plan"],
            state["admitted"]["margins"],
            state["emergency_facts"]["ways_out"],
            state.get("routed", {}),
            state["emergency_facts"].get("rounds", {}),
        ),
        "emergency_plan": package.emergency_plan(
            state["emergency"],
            state["triggers"],
            state["emergency_facts"]["check_ins"],
            state["emergency_facts"]["facilities"],
            nearest.lists(state.get("listed", []), services.registry),
        ),
    }
    answer = state["summary"]["answer"]
    if summary and answer is not None:
        document["summary"] = {"text": " ".join(sentence["text"] for sentence in answer["sentences"])}
    return document


def _now(services: Services) -> str:
    return stamp(services.clock())


def _time(text: str) -> datetime.datetime:
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC)
