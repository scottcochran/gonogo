"""test_runs.py: the api and the worker in one process (ADR 0009, 0034, 0039).

Each test drives the api over HTTP, in this process, with the worker running
beside it as the server runs it. Policy is the pinned OPA; the model is the
fake; the sources are the fake asker. A run goes from its request to its
interrupt, is answered, and goes on to its briefing, and every event on the
way is checked against its schema and for anything a user wrote.
"""

import asyncio
import datetime
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from langgraph.checkpoint.memory import InMemorySaver

from agents.graph.build import graph, thread_id
from agents.graph.services import Documents, Services
from agents.models.answer import ModelFailure
from agents.models.fake import FakeModel
from agents.policy.client import Policy
from agents.runs.access import Counts, Tokens
from agents.runs.api import Runs, create
from agents.runs.events import COMPLETED, FAILED, INTERRUPTED, STARTED, STEP, Events, Unsendable
from agents.runs.readmodel import ReadModel
from agents.runs.retention import made, sweep
from agents.runs.serve import ROOT, checkpoints
from agents.runs.worker import BEGIN, Request, Worker
from agents.sources.outlines import Outlines
from agents.sources.registry import Registry
from graphs import (
    NOW,
    REQUEST,
    Clock,
    FakeAsker,
    answered,
    flood_watch,
    narration,
    recordings,
    services,
    shapes,
    the_plan,
)
from support import RunningOPA, run

SESSION = "a-session-of-the-web-app-0001"
SAID = narration("insufficient-information", ["nws-flood-watch"], ["nws-flood-watch"])


class App:
    """The api and the worker, over one graph, as serve.py joins them."""

    def __init__(self, built: Services, documents: Documents) -> None:
        self.graph = graph(InMemorySaver())
        self.queue: asyncio.Queue[Request] = asyncio.Queue()
        self.read_model = ReadModel()
        self.counts = Counts(Clock())
        self.events = Events(documents, "local", "worker", Clock())
        self.worker = Worker(self.graph, built, self.events, self.read_model.add, self.counts)
        self.runs = Runs(self.graph, self.queue, self.read_model, Tokens(), self.counts, "local")
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=create(self.runs)), base_url="http://gonogo")

    async def start(self, request: str = REQUEST) -> tuple[str, dict[str, str]]:
        answer = await self.http.post("/runs", json={"request": request, "session": SESSION})
        assert answer.status_code == 202, answer.text
        made = answer.json()
        return made["run"], {"Authorization": f"Bearer {made['token']}"}

    async def follow(self, thread: str, held: Mapping[str, str], after: str | None = None) -> list[dict[str, Any]]:
        """The events the stream gives until the run waits or ends."""
        headers = dict(held) | ({"Last-Event-ID": after} if after else {})
        answer = await self.http.get(f"/runs/{thread}/events", headers=headers)
        assert answer.status_code == 200, answer.text
        assert answer.headers["content-type"].startswith("text/event-stream")
        return [json.loads(line[len("data: ") :]) for line in answer.text.splitlines() if line.startswith("data: ")]


type Work[T] = Callable[[App], Awaitable[T]]


class Setting:
    def __init__(
        self, opa: RunningOPA, schemas: Path, registry: Registry, outlines: Outlines, repository: Path
    ) -> None:
        self.opa, self.schemas, self.registry, self.outlines, self.repository = (
            opa,
            schemas,
            registry,
            outlines,
            repository,
        )
        self.documents = Documents(repository / "app" / "schemas")

    def run[T](self, work: Work[T], narrate: list[Mapping[str, Any] | ModelFailure] | None = None) -> T:
        model = FakeModel(shapes(self.repository), recordings([SAID] if narrate is None else narrate))
        asker = FakeAsker({"us-nws-alerts": answered("us-nws-alerts", flood_watch(self.registry, self.repository))})

        async def go() -> T:
            async with Policy(self.opa.address, self.schemas) as policy, self._app(policy, model, asker) as app:
                return await work(app)

        return run(go())

    @asynccontextmanager
    async def _app(self, policy: Policy, model: FakeModel, asker: FakeAsker) -> AsyncIterator[App]:
        built = services(policy, model, asker, self.registry, self.outlines, self.repository, self.opa.digest)
        app = App(built, self.documents)
        working = asyncio.create_task(app.worker.serve(app.queue))
        try:
            yield app
        finally:
            working.cancel()
            await app.http.aclose()


@pytest.fixture
def setting(
    opa: RunningOPA, decision_schemas: Path, registry: Registry, outlines: Outlines, repository: Path
) -> Setting:
    return Setting(opa, decision_schemas, registry, outlines, repository)


# A run over HTTP


def test_a_run_goes_from_request_to_briefing_over_http(setting: Setting) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> dict[str, Any]:
        thread, held = await app.start()
        first = await app.follow(thread, held)
        asked = (await app.http.get(f"/threads/{thread}", headers=held)).json()
        answered_ = await app.http.post(f"/threads/{thread}/resume", headers=held, json={"answer": {"plan": plan}})
        second = await app.follow(thread, held, after=first[-1]["id"])
        ended = (await app.http.get(f"/threads/{thread}", headers=held)).json()
        summary = (await app.http.get(f"/runs/{thread}", headers=held)).json()
        return {"first": first, "asked": asked, "answered": answered_.status_code, "second": second, "ended": ended,
                "summary": summary, "thread": thread}  # fmt: skip

    found = setting.run(work)
    first, second = found["first"], found["second"]
    assert [event["type"] for event in first] == [STARTED, STEP, STEP, INTERRUPTED]
    assert [event["data"]["step"] for event in first[1:]] == ["admit-request", "intake", "complete-plan"]
    assert first[0]["data"] == {"resumed": False}
    assert found["asked"]["state"] == "waiting"
    assert found["asked"]["asking"][0]["ask"] == "plan"
    assert found["answered"] == 202
    assert second[0]["type"] == STARTED and second[0]["data"] == {"resumed": True}
    assert second[-1]["type"] == COMPLETED
    assert second[-1]["data"]["ending"] == "assessed"
    assert second[-1]["data"]["verdict"] == "insufficient-information"
    assert second[-1]["data"]["profile"] == "travel"
    assert "us-nws-alerts" in second[-1]["data"]["sources"]
    assert {event["data"]["step"] for event in second if event["type"] == STEP} >= {"verdict", "narrate", "release"}
    assert found["ended"]["state"] == "ended"
    assert found["ended"]["ended"] == {"kind": "assessed"}
    assert found["ended"]["briefing"]["verdict"]["class"] == "insufficient-information"
    assert found["summary"] == {
        "run": found["thread"],
        "state": "ended",
        "events": len(first) + len(second),
        "ending": "assessed",
        "verdict": "insufficient-information",
    }


def test_every_event_matches_its_schema_and_holds_nothing_a_user_wrote(setting: Setting) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> list[dict[str, Any]]:
        thread, held = await app.start()
        await app.follow(thread, held)
        await app.http.post(f"/threads/{thread}/resume", headers=held, json={"answer": {"plan": plan}})
        await app.follow(thread, held)
        return app.read_model.events(thread)

    events = setting.run(work)
    written = json.dumps(events)
    for event in events:
        assert setting.documents.faults(f"urn:gonogo:schema:{_schema(event['type'])}:v1", event) == []
    for words in ("Estes", "Bear Lake", "drive", "Two of us", "-105.", "40.3"):
        assert words not in written, f"{words!r} crossed into an event"
    assert all(event["source"] == "gonogo/local/worker" for event in events)
    assert len({event["id"] for event in events}) == len(events)


def test_a_refused_request_completes_with_no_verdict_and_no_profile(setting: Setting) -> None:
    async def work(app: App) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        thread, held = await app.start("x" * 20000)
        events = await app.follow(thread, held)
        return events, (await app.http.get(f"/threads/{thread}", headers=held)).json()

    events, thread = setting.run(work)
    assert events[-1]["type"] == COMPLETED
    assert events[-1]["data"]["ending"] == "refused"
    assert "verdict" not in events[-1]["data"] and "profile" not in events[-1]["data"]
    assert thread["ended"]["kind"] == "refused"
    assert "briefing" not in thread


def test_a_fault_in_a_stage_fails_the_run_and_names_the_stage(setting: Setting) -> None:
    """The fake model has no summary to give: narrate raises, as a fault in
    the app would. The run fails there, and says only where."""
    plan = the_plan(setting.repository)

    async def work(app: App) -> list[dict[str, Any]]:
        thread, held = await app.start()
        await app.follow(thread, held)
        await app.http.post(f"/threads/{thread}/resume", headers=held, json={"answer": {"plan": plan}})
        return await app.follow(thread, held)

    events = setting.run(work, narrate=[])
    assert events[-1]["type"] == FAILED
    assert events[-1]["data"]["step"] == "narrate"
    assert set(events[-1]["data"]) == {"step", "duration_ms", "tokens"}


# Who may read a run


def test_a_run_is_read_only_with_its_token(setting: Setting) -> None:
    async def work(app: App) -> list[int]:
        thread, held = await app.start()
        await app.follow(thread, held)
        other, _ = await app.start()
        wrong = {"Authorization": "Bearer " + "A" * 43}
        return [
            (await app.http.get(f"/runs/{thread}", headers=held)).status_code,
            (await app.http.get(f"/runs/{thread}")).status_code,
            (await app.http.get(f"/runs/{thread}", headers=wrong)).status_code,
            (await app.http.get(f"/threads/{thread}", headers=wrong)).status_code,
            (await app.http.get(f"/runs/{other}", headers=held)).status_code,
            (await app.http.get(f"/runs/{thread_id()}", headers=held)).status_code,
        ]

    assert setting.run(work) == [200, 404, 404, 404, 404, 404]


def test_only_a_waiting_run_is_answered(setting: Setting) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> list[int]:
        thread, held = await app.start()
        await app.follow(thread, held)
        first = await app.http.post(f"/threads/{thread}/resume", headers=held, json={"answer": {"plan": plan}})
        await app.follow(thread, held)
        again = await app.http.post(f"/threads/{thread}/resume", headers=held, json={"answer": {"plan": plan}})
        return [first.status_code, again.status_code]

    assert setting.run(work) == [202, 409]


def test_a_deleted_run_is_gone_with_its_checkpoints(setting: Setting) -> None:
    async def work(app: App) -> tuple[int, int, Any]:
        thread, held = await app.start()
        await app.follow(thread, held)
        deleted = await app.http.delete(f"/runs/{thread}", headers=held)
        after = await app.http.get(f"/runs/{thread}", headers=held)
        snapshot = await app.graph.aget_state({"configurable": {"thread_id": thread}})
        return deleted.status_code, after.status_code, snapshot.values

    assert setting.run(work) == (204, 404, {})


def test_a_run_is_kept_for_the_period_and_then_swept(setting: Setting) -> None:
    async def work(app: App) -> tuple[int, int, int, Any]:
        thread, held = await app.start()
        await app.follow(thread, held)
        started = made(thread)
        assert started is not None
        early = await sweep(app.runs, 7, started + datetime.timedelta(days=7) - datetime.timedelta(minutes=1))
        kept = (await app.http.get(f"/runs/{thread}", headers=held)).status_code
        late = await sweep(app.runs, 7, started + datetime.timedelta(days=7, minutes=1))
        snapshot = await app.graph.aget_state({"configurable": {"thread_id": thread}})
        return early, kept, late, snapshot.values

    assert setting.run(work) == (0, 200, 1, {})


def test_a_run_s_time_is_read_from_its_id() -> None:
    thread = thread_id("local")
    when = made(thread)
    assert when is not None
    assert abs(when - datetime.datetime.now(datetime.UTC)) < datetime.timedelta(seconds=5)
    assert made("local-0189b9f8-7c6e-7d1e-9b1a-2f3c4d5e6f70") == datetime.datetime(
        2023, 8, 3, 5, 56, 57, 70000, tzinfo=datetime.UTC
    )
    for odd in ["local", "local-not-a-uuid", "local-6ba7b810-9dad-11d1-80b4-00c04fd430c8"]:
        assert made(odd) is None


def test_a_request_needs_a_session_that_names_no_one(setting: Setting) -> None:
    async def work(app: App) -> list[int]:
        return [
            (await app.http.post("/runs", json={"request": REQUEST})).status_code,
            (await app.http.post("/runs", json={"request": REQUEST, "session": "short"})).status_code,
            (await app.http.post("/runs", json={"request": REQUEST, "session": "ann@example.org-0000"})).status_code,
            (await app.http.post("/runs", json={"request": "", "session": SESSION})).status_code,
        ]

    assert setting.run(work) == [422, 422, 422, 422]


def test_the_counts_reach_admission(setting: Setting) -> None:
    """A second run from the same session is counted as one in progress."""

    async def work(app: App) -> Mapping[str, Any]:
        thread, held = await app.start()
        await app.follow(thread, held)
        second, held = await app.start()
        await app.follow(second, held)
        snapshot = await app.graph.aget_state({"configurable": {"thread_id": second}})
        counts: Mapping[str, Any] = snapshot.values["counts"]
        return counts

    counts = setting.run(work)
    assert counts["session"] == {"briefings_hour": 1, "briefings_day": 1, "runs_in_progress": 1}
    assert counts["address"] == {"briefings_hour": 1, "briefings_day": 1}


# The parts


def test_a_token_is_kept_only_as_its_hash() -> None:
    tokens = Tokens()
    token = tokens.issue("local-x")
    assert tokens.holds("local-x", token)
    assert not tokens.holds("local-x", token + "A")
    assert not tokens.holds("local-x", None)
    assert not tokens.holds("local-y", token)
    assert token not in repr(vars(tokens))
    tokens.forget("local-x")
    assert not tokens.holds("local-x", token)


def test_counts_forget_after_a_day_and_keep_no_address() -> None:
    clock = Clock()
    counts = Counts(clock)
    counts.started(SESSION, "203.0.113.7", "local-a")
    counts.spent(1200)
    assert counts.now(SESSION, "203.0.113.7")["address"] == {"briefings_hour": 1, "briefings_day": 1}
    assert counts.now(SESSION, "198.51.100.1")["address"] == {"briefings_hour": 0, "briefings_day": 0}
    assert counts.now("another-session-00000", "203.0.113.7")["session"]["runs_in_progress"] == 0
    assert counts.now(SESSION, "x")["cloud"]["tokens_today"] == 1200
    assert "203.0.113.7" not in repr(vars(counts))
    counts.ended("local-a")
    clock.now = NOW + datetime.timedelta(hours=25)
    assert counts.now(SESSION, "203.0.113.7") == {
        "session": {"briefings_hour": 0, "briefings_day": 0, "runs_in_progress": 0},
        "address": {"briefings_hour": 0, "briefings_day": 0},
        "cloud": {"tokens_today": 0, "stopped": False, "speech_stopped": False},
    }


def test_the_read_model_stores_an_event_once(repository: Path) -> None:
    events = Events(Documents(repository / "app" / "schemas"), "local", "worker", Clock())
    event = events.make(STARTED, thread_id(), {"resumed": False})
    model = ReadModel()

    async def work() -> list[bool]:
        return [await model.add(event), await model.add(dict(event))]

    assert run(work()) == [True, False]
    assert model.events(event["subject"]) == [event]


def test_an_event_that_does_not_match_its_schema_is_never_sent(repository: Path) -> None:
    events = Events(Documents(repository / "app" / "schemas"), "local", "worker", Clock())
    with pytest.raises(Unsendable, match="data"):
        events.make(STARTED, thread_id(), {"resumed": False, "request": REQUEST})
    with pytest.raises(Unsendable, match="step"):
        events.make(STEP, thread_id(), {"step": "think", "duration_ms": 1, "tokens": 0, "roles": []})


def test_a_second_request_to_begin_a_thread_is_dropped(setting: Setting) -> None:
    async def work(app: App) -> int:
        thread, held = await app.start()
        await app.follow(thread, held)
        before = len(app.read_model.events(thread))
        await app.worker.run(Request(kind=BEGIN, thread=thread, request=REQUEST, counts={}))
        return len(app.read_model.events(thread)) - before

    assert setting.run(work) == 0


def test_the_graph_stages_are_the_vocabulary_stages() -> None:
    vocabulary = yaml.safe_load((ROOT / "policy" / "bundle" / "gonogo" / "vocabulary" / "data.yaml").read_text())
    nodes = [name for name in graph(InMemorySaver()).get_graph().nodes if not name.startswith("__")]
    assert sorted(name.replace("_", "-") for name in nodes) == sorted(vocabulary["stages"])


def test_checkpoints_are_never_kept_in_the_repository(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="inside the repository"):
        checkpoints({"GONOGO_CHECKPOINTS": str(ROOT / "app" / "checkpoints.sqlite")})
    assert checkpoints({"GONOGO_CHECKPOINTS": str(tmp_path / "c.sqlite")}) == (tmp_path / "c.sqlite").resolve()


def _schema(kind: str) -> str:
    return {
        STARTED: "run-started",
        STEP: "step-completed",
        INTERRUPTED: "run-interrupted",
        COMPLETED: "run-completed",
        FAILED: "run-failed",
    }[kind]
