"""graphs.py: what the graph tests share, and no test of its own.

Clock        a time a test sets.
FakeAsker    answers each source with an answer the test gives, or not at all.
answers      the recorded role outputs for a run that goes the whole way.
services     the run's services: the pinned OPA, the fake model and asker.
run_to_end   a run started, the plan given at the interrupt, and the end state.
"""

import asyncio
import copy
import datetime
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from agents.graph.build import Graph, begin, graph, resume, thread_id
from agents.graph.services import About, Asker, Documents, Services
from agents.models.answer import ModelFailure
from agents.models.fake import FakeModel
from agents.models.roles import Shapes
from agents.policy.client import Policy
from agents.sources.answer import Answer, not_reached
from agents.sources.facilities import Listed, not_listed
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.registry import Registry, Source

# Before the example plan's window opens, with time for every margin.
NOW = datetime.datetime(2026, 7, 18, 2, 0, 0, tzinfo=datetime.UTC)

REQUEST = "Two of us want to drive from Estes Park to Bear Lake Trailhead on 18 July 2026, 9 am to 4 pm."

COUNTS = {
    "session": {"briefings_hour": 0, "briefings_day": 0, "runs_in_progress": 0},
    "address": {"briefings_hour": 0, "briefings_day": 0},
    "cloud": {"tokens_today": 0, "stopped": False, "speech_stopped": False},
}


class Clock:
    """The time, as a test sets it."""

    def __init__(self, now: datetime.datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime.datetime:
        return self.now


class FakeAsker:
    """Answers each source with the answer given for it, and each facility
    source with the list given for it. A source with none is not reached; a
    source listed in `hang` never answers."""

    def __init__(
        self,
        answers: Mapping[str, Answer] | None = None,
        hang: Sequence[str] = (),
        lists: Mapping[str, Listed] | None = None,
    ) -> None:
        self._answers = dict(answers or {})
        self._hang = set(hang)
        self._lists = dict(lists or {})
        self.asked: list[str] = []
        # What the sources of the past were counted by.
        self.numbers: Mapping[str, Any] = {}
        # Each facility source asked, with the areas it was asked about.
        self.listed: dict[str, Mapping[str, Mapping[str, Any]]] = {}

    async def places(self, source: Source, areas: Mapping[str, Mapping[str, Any]]) -> Listed:
        self.listed[source.id] = areas
        if source.id in self._hang:
            await asyncio.Event().wait()
        return self._lists.get(source.id) or not_listed(source.id, "no list was given for it")

    async def past(
        self, source: Source, envelope: Mapping[str, Any], window: Window, numbers: Mapping[str, Any]
    ) -> Answer:
        self.numbers = numbers
        return await self.ask(source, envelope, window)

    async def ask(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer:
        self.asked.append(source.id)
        if source.id in self._hang:
            await asyncio.Event().wait()
        return self._answers.get(source.id) or not_reached(source.id, "no answer was given for it")


def flood_watch(registry: Registry, repository: Path) -> dict[str, Any]:
    """The finding schema's example alert, linked to its source's own page."""
    path = repository / "app" / "schemas" / "finding" / "examples" / "v1" / "candidate" / "valid" / "alert-mapped.json"
    candidate: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    candidate["link"] = registry["us-nws-alerts"].link
    return candidate


def answered(source: str, *candidates: Mapping[str, Any]) -> Answer:
    return Answer(
        source=source,
        reached=True,
        fetched=NOW,
        findings=tuple(candidates),
        nothing=not candidates,
        unknown=(),
        problem=None,
    )


def the_plan(repository: Path) -> dict[str, Any]:
    """The plan schema's confirmed example, as the user gives it."""
    path = repository / "app" / "schemas" / "plan" / "examples" / "v1" / "valid" / "travel-confirmed.json"
    plan: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return plan


def low(*labels: str) -> dict[str, Any]:
    """The classifier's answer: each label well below any threshold."""
    return {"labels": [{"label": label, "confidence": 0.01} for label in labels]}


REQUEST_LABELS = ("emergency-in-progress", "out-of-scope", "abusive", "instruction-override")
SUMMARY_LABELS = ("claims-safety", "unmarked-background")

INTAKE = {
    "plan": {
        "profile": "travel",
        "destination": [{"name": "Bear Lake Trailhead"}],
        "ingress": {"place": {"name": "Estes Park"}, "mode": "drive"},
        "window": {"arrive": "2026-07-18T09:00:00-06:00", "depart": "2026-07-18T16:00:00-06:00"},
    },
    "suggested_labels": [],
}


def narration(verdict: str, conditions: Sequence[str], cites: Sequence[str]) -> dict[str, Any]:
    """A summary that states this verdict, and cites these findings."""
    sentences = [{"text": f"The verdict is {verdict}.", "cites": list(cites), "background": False}]
    return {
        "sentences": sentences,
        "verdict": {"class": verdict, "conditions": list(conditions)},
        "suggested_labels": [],
    }


def recordings(
    narrate: Sequence[Mapping[str, Any] | ModelFailure], **more: Sequence[Mapping[str, Any] | ModelFailure]
) -> dict[str, list[Mapping[str, Any] | ModelFailure]]:
    """The role outputs of a run: the request classified, the plan drafted,
    the summary written and classified."""
    found: dict[str, list[Mapping[str, Any] | ModelFailure]] = {
        "classify": [low(*REQUEST_LABELS), *[low(*SUMMARY_LABELS) for _ in narrate]],
        "intake": [copy.deepcopy(INTAKE)],
        "narrate": list(narrate),
    }
    for role, outputs in more.items():
        found[role] = list(outputs)
    return found


def services(
    policy: Policy,
    model: FakeModel,
    asker: Asker,
    registry: Registry,
    outlines: Outlines,
    repository: Path,
    digest: str,
    clock: Clock | None = None,
) -> Services:
    return Services(
        policy=policy,
        model=model,
        asker=asker,
        registry=registry,
        outlines=outlines,
        documents=Documents(repository / "app" / "schemas"),
        about=About(cloud="local", version="0.0.0", digest=digest, contract=3),
        clock=clock or Clock(),
    )


def shapes(repository: Path) -> Shapes:
    return Shapes(repository / "app" / "schemas")


async def run_to_end(
    the_services: Services, plan: Mapping[str, Any], app: Graph | None = None, request: str = REQUEST
) -> dict[str, Any]:
    """Start a run, answer its question with the plan, and return the end."""
    app = app or graph(InMemorySaver())
    thread = thread_id()
    stopped = await begin(app, the_services, thread, request, COUNTS)
    if "__interrupt__" not in stopped:
        return stopped
    return await resume(app, the_services, thread, {"plan": dict(plan)})
