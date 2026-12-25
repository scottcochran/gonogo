"""test_scenarios.py: the scenario suite, whole runs over recorded responses
with the clock fixed (ADR 0040).

A scenario is a file in tests/scenarios/: a plan, the responses each source
gives, the clock, and the briefing fields the run must give. Every source is
asked through its real adapter; only the network is replaced. Policy is the
pinned OPA. The model is the fake, answering from role outputs the scenario
states or the suite's defaults.

The verdict, its rules, the findings and the source ledger must match
exactly. A change that moves one changes the scenario in the same commit,
with the reason (ADR 0040).

How a response is matched. A scenario names its responses: recordings,
fixtures written by hand, or responses written for the suite. Each answers
the requests to its address that name the same parameters, whatever they hold: the plan of a
scenario is not the plan a recording was made for, and a source asked by a
box would otherwise never match. Where a scenario holds more than one
response at one address, the parameters in which they differ tell them
apart, as the pages of a feature service are. A request no response answers
is a source that cannot be reached. The adapter tests check each request's
parameters exactly.

A scenario may hold keys, by the names the sources' entries give. Each holds
the same made-up value, and a parameter that carries it is not matched: a
response is written without the key.
"""

import asyncio
import contextlib
import datetime
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.graph.services import RECORDINGS_ONLY, Adapters, fetcher
from agents.models.fake import FakeModel
from agents.policy.client import Decision, Policy
from agents.policy.local import LocalOPA
from agents.sources.client import Client
from agents.sources.outlines import Outlines
from agents.sources.recorder import Recording, load
from agents.sources.registry import Registry
from graphs import INTAKE, REQUEST, REQUEST_LABELS, SUMMARY_LABELS, Clock, low, narration, run_to_end, services, shapes
from routers import the_router
from support import RunningOPA, run

TESTS = Path(__file__).parent
SCENARIOS = TESTS / "scenarios"
# Where a scenario's responses are kept, by the first part of their name.
KEPT = {"recordings": TESTS / "recordings", "fixtures": TESTS / "fixtures", "responses": SCENARIOS / "responses"}


def _named() -> list[str]:
    return sorted(path.stem for path in SCENARIOS.glob("*.json"))


# ---- Responses -------------------------------------------------------------------


def responses(names: Sequence[str]) -> tuple[Recording, ...]:
    """The responses a scenario names, as kept/<source>/<name>."""
    found = []
    for name in names:
        kept, source, case = name.split("/")
        found.append(load(KEPT[kept], source, case))
    return tuple(found)


async def no_wait(seconds: float) -> None:
    """The scenario's clock stands still, so a wait for it to move would never
    end: each request to one host would wait longer than the last."""
    await asyncio.sleep(0)


# The value of every key a scenario holds. No source is asked with it.
HELD = "a-key-held-by-the-scenario"


def by_address(given: Sequence[Recording]) -> httpx.MockTransport:
    """A transport that answers each request from the response at its address.
    Responses that share an address are told apart by the parameters in which
    they differ. A request none answers is a connection that failed."""
    at: dict[str, list[Recording]] = {}
    for recording in given:
        at.setdefault(recording.address, []).append(recording)

    def telling(group: Sequence[Recording]) -> set[str]:
        keys = {key for recording in group for key in recording.parameters}
        return {key for key in keys if len({recording.parameters.get(key) for recording in group}) > 1}

    def answer(request: httpx.Request) -> httpx.Response:
        group = at.get(str(request.url.copy_with(query=None)), [])
        keys = telling(group)
        asked = {name: value for name, value in request.url.params.multi_items() if value != HELD}
        named = [one for one in group if set(one.parameters) == set(asked)]
        matched = [one for one in named if all(one.parameters.get(key) == asked.get(key) for key in keys)]
        if len(matched) != 1:
            raise httpx.ConnectError("no response of the scenario answers this request", request=request)
        recording = matched[0]
        return httpx.Response(
            recording.status, content=recording.body, headers={"content-type": recording.content_type}
        )

    return httpx.MockTransport(answer)


class Switched(httpx.AsyncBaseTransport):
    """A transport whose responses a scenario changes between its runs."""

    def __init__(self) -> None:
        self.now: httpx.MockTransport = by_address(())

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return await self.now.handle_async_request(request)


# ---- Policy that stops -----------------------------------------------------------


class Stopping(Policy):
    """Policy whose OPA process is stopped just before one decision point is
    asked, as a sidecar that dies part way through a run (ADR 0040)."""

    def __init__(self, server: LocalOPA, before: str, schemas: Path) -> None:
        super().__init__(server.address, schemas)
        self._server = server
        self._before = before

    async def decide(self, point: str, question: Mapping[str, Any]) -> Decision:
        if point == self._before:
            self._server.stop()
        return await super().decide(point, question)


# ---- A scenario ------------------------------------------------------------------


@dataclass
class Scenario:
    name: str
    about: str
    now: datetime.datetime
    plan: dict[str, Any]
    responses: list[str]
    expect: dict[str, Any]
    request: str = REQUEST
    earlier: dict[str, Any] | None = None
    policy_stops_before: str | None = None
    # The names of the keys the run holds, as the sources' entries give them.
    keys: list[str] = field(default_factory=list)
    model: dict[str, list[Any]] = field(default_factory=dict)
    # A conversation with the router (tests/routes). Without one the run has
    # no router, and no second way out.
    router: str | None = None

    @classmethod
    def read(cls, name: str) -> "Scenario":
        written = json.loads((SCENARIOS / f"{name}.json").read_text(encoding="utf-8"))
        plan = json.loads((SCENARIOS / "plans" / f"{written.pop('plan')}.json").read_text(encoding="utf-8"))
        now = datetime.datetime.strptime(written.pop("now"), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC)
        return cls(name=name, now=now, plan=plan, **written)

    def recordings(self, repository: Path) -> dict[str, list[Any]]:
        """The role outputs: the scenario's own, or a narration that states
        the expected verdict and cites every expected finding."""
        verdict = self.expect.get("verdict", {})
        conditions = sorted({one["finding"] for one in verdict.get("conditions", [])})
        said = narration(verdict.get("class", "insufficient-information"), conditions, sorted(self.expect["findings"]))
        if not self.expect["findings"]:
            # With nothing to cite, a sentence is background, or release
            # finds it uncited (ADR 0028).
            said["sentences"][0]["background"] = True
        found: dict[str, list[Any]] = {
            "classify": [low(*REQUEST_LABELS), low(*SUMMARY_LABELS)],
            "intake": [INTAKE],
            "narrate": [said],
        }
        found.update(self.model)
        return found

    def earlier_recordings(self) -> dict[str, list[Any]]:
        """The role outputs of the run before, which only fills the cache:
        enough for it to end however release decides."""
        said = narration("insufficient-information", [], [])
        said["sentences"][0]["background"] = True
        return {
            "classify": [low(*REQUEST_LABELS), low(*SUMMARY_LABELS), low(*SUMMARY_LABELS)],
            "intake": [INTAKE],
            "narrate": [said, said],
        }


def gave(end: Mapping[str, Any]) -> dict[str, Any]:
    """The fields of a run's end that a scenario states."""
    briefing = end.get("briefing")
    if briefing is None:
        return {"ended": end["ended"]}
    verdict = briefing.get("verdict")
    shown: dict[str, Any] = {
        "outcome": briefing["outcome"],
        "findings": {one["id"]: _placed(one) for one in briefing["findings"]},
        "sources": {line["id"]: line.get("status") for line in briefing["sources"]},
    }
    if verdict is not None:
        shown["verdict"] = {key: value for key, value in verdict.items() if key not in ("sentence", "valid_until")}
    plan = briefing.get("emergency_plan")
    if plan is not None:
        # As policy was told. The briefing says only whether one is lost: a way
        # no source spoke for is neither lost nor open (ADR 0031).
        ways = {one["role"]: "lost" if one["lost"] else "open" for one in end["emergency_facts"]["ways_out"]}
        if ways:
            shown["ways_out"] = ways
        shown["help"] = {
            "lists": {line["id"]: "answered" if line["reached"] else "unreachable" for line in plan["lists"]},
            "nearest": [f"{one['kind']}: {one['name']}, {one['distance_m']} m" for one in plan["facilities"]],
        }
    if "summary" not in briefing and briefing["outcome"]["kind"] == "assessed":
        shown["summary"] = "withheld"
    return shown


def _placed(finding: Mapping[str, Any]) -> str:
    return str(finding.get("placement", finding.get("relation", "")))


@dataclass
class Setting:
    opa: RunningOPA
    schemas: Path
    start_opa: Callable[[Path], LocalOPA]
    registry: Registry
    outlines: Outlines
    repository: Path
    tmp: Path

    def run(self, scenario: Scenario) -> dict[str, Any]:
        clock = Clock(scenario.now)
        transport = Switched()
        server = None
        if scenario.policy_stops_before:
            server = self.start_opa(self.tmp / "decisions.log")
            policy: Policy = Stopping(server, scenario.policy_stops_before, self.schemas)
        else:
            policy = Policy(self.opa.address, self.schemas)

        async def go() -> dict[str, Any]:
            async with (
                Client(
                    RECORDINGS_ONLY, keys=dict.fromkeys(scenario.keys, HELD), transport=transport, clock=clock
                ) as client,
                policy,
                contextlib.AsyncExitStack() as stack,
            ):
                asker = Adapters(fetcher(client, clock, no_wait), self.outlines)
                model = FakeModel(shapes(self.repository), scenario.recordings(self.repository))
                built = services(
                    policy, model, asker, self.registry, self.outlines, self.repository, self.opa.digest, clock
                )
                if scenario.router is not None:
                    built.router = await stack.enter_async_context(the_router(scenario.router))
                if scenario.earlier is not None:
                    clock.now = scenario.now - datetime.timedelta(hours=scenario.earlier["hours_before"])
                    transport.now = by_address(responses(scenario.earlier["responses"]))
                    first = FakeModel(shapes(self.repository), scenario.earlier_recordings())
                    await run_to_end(
                        services(
                            policy, first, asker, self.registry, self.outlines, self.repository, self.opa.digest, clock
                        ),
                        scenario.plan,
                        request=scenario.request,
                    )
                    clock.now = scenario.now
                transport.now = by_address(responses(scenario.responses))
                return await run_to_end(built, scenario.plan, request=scenario.request)

        try:
            return run(go())
        finally:
            if server is not None:
                server.stop()


@pytest.fixture(scope="module")
def setting(
    opa: RunningOPA,
    decision_schemas: Path,
    start_opa: Callable[[Path], LocalOPA],
    registry: Registry,
    outlines: Outlines,
    repository: Path,
    tmp_path_factory: pytest.TempPathFactory,
) -> Setting:
    return Setting(opa, decision_schemas, start_opa, registry, outlines, repository, tmp_path_factory.mktemp("opa"))


@pytest.fixture(scope="module")
def ends(setting: Setting) -> Callable[[str], dict[str, Any]]:
    """Each scenario's end, run once for the module's tests."""
    done: dict[str, dict[str, Any]] = {}

    def end(name: str) -> dict[str, Any]:
        if name not in done:
            done[name] = setting.run(Scenario.read(name))
        return done[name]

    return end


@pytest.mark.parametrize("name", _named())
def test_a_scenario_gives_the_briefing_it_states(ends: Callable[[str], dict[str, Any]], name: str) -> None:
    assert gave(ends(name)) == Scenario.read(name).expect


def test_a_plan_far_ahead_says_first_to_check_again(ends: Callable[[str], dict[str, Any]]) -> None:
    """And one near its date does not (ADR 0055)."""
    far, near = ends("a-clear-positive")["briefing"], ends("a-plan-with-nothing-found")["briefing"]
    assert far["verdict"]["class"] == "proceed"
    assert far["notices"][0]["key"] == "far-ahead"
    assert "within two weeks of leaving" in far["notices"][0]["text"]
    assert far["notices"][1:] == near["notices"]


def test_a_suggestion_the_classifier_rejects_changes_nothing(ends: Callable[[str], dict[str, Any]]) -> None:
    """The briefing is the one with no suggestion, but for its provenance,
    which records the classifier asked once more (ADR 0040)."""
    rejected = ends("a-suggestion-the-classifier-rejects")["briefing"]
    without = ends("a-plan-with-nothing-found")["briefing"]
    assert {key: value for key, value in rejected.items() if key != "provenance"} == {
        key: value for key, value in without.items() if key != "provenance"
    }
    assert len(rejected["provenance"]["decisions"]) > len(without["provenance"]["decisions"])


@pytest.mark.parametrize("verdict", ["do-not-proceed", "insufficient-information", "proceed"])
def test_every_finding_gathered_is_shown_whatever_the_class(
    ends: Callable[[str], dict[str, Any]], verdict: str
) -> None:
    """A briefing carries every finding the run placed in the envelope, under
    each class, and when policy could not be asked (ADR 0040)."""
    named = [name for name in _named() if Scenario.read(name).expect.get("verdict", {}).get("class") == verdict]
    assert named, f"no scenario ends in {verdict}"
    shown = 0
    for name in named:
        end = ends(name)
        gathered = {found["id"] for report in end.get("reports", []) for found in report["findings"]}
        assert {found["id"] for found in end["briefing"]["findings"]} == gathered, name
        shown += len(gathered)
    assert shown, f"no scenario that ends in {verdict} gathers a finding, so this shows nothing"


# Scenarios ADR 0040 names that cannot be built yet, and what each waits for.
WAITING = {
    "sources-that-disagree": "two sources read for the same hazard in the same place",
}


@pytest.mark.parametrize("name", sorted(WAITING))
def test_a_scenario_that_waits_for_sources(name: str) -> None:
    assert name not in _named(), f"{name} exists: take it off the waiting list"
    pytest.skip(f"waits for {WAITING[name]}")
