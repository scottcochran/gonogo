"""test_runs.py: the api and the worker in one process (ADR 0009, 0034, 0039).

Each test drives the api over HTTP, in this process, with the worker running
beside it as the server runs it. Policy is the pinned OPA; the model is the
fake; the sources are the fake asker. A run goes from its request to its
interrupt, is answered, and goes on to its briefing, and every event on the
way is checked against its schema and for anything a user wrote.
"""

import asyncio
import datetime
import io
import json
import zipfile
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Mapping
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
from agents.names.build import OUTDOORS, TOWN, Place, write
from agents.names.gazetteer import Gazetteer
from agents.policy.client import Policy, Unavailable
from agents.routes.client import Router
from agents.runs.access import Counts, Tokens
from agents.runs.api import Runs, create
from agents.runs.events import COMPLETED, FAILED, INTERRUPTED, STARTED, STEP, Events, Unsendable
from agents.runs.exporter import Exporter
from agents.runs.packs import Packs
from agents.runs.readmodel import ReadModel
from agents.runs.retention import made, sweep
from agents.runs.serve import ROOT, checkpoints, downloads, roads
from agents.runs.serve import names as place_names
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

    def __init__(self, built: Services, documents: Documents, downloads: Path) -> None:
        self.graph = graph(InMemorySaver())
        self.queue: asyncio.Queue[Request] = asyncio.Queue()
        self.read_model = ReadModel()
        self.counts = Counts(Clock())
        self.events = Events(documents, "local", "worker", Clock())
        self.worker = Worker(self.graph, built, self.events, self.read_model.add, self.counts)
        self.packs = Packs(downloads)
        self.exporter = Exporter(self.graph, built, self.packs, self.counts, 7)
        self.runs = Runs(self.graph, self.queue, self.read_model, Tokens(), self.counts, "local", self.packs)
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

    async def brief(self, plan: Mapping[str, Any]) -> tuple[str, dict[str, str]]:
        """A run taken to its briefing."""
        thread, held = await self.start()
        await self.follow(thread, held)
        await self.http.post(f"/threads/{thread}/resume", headers=held, json={"answer": {"plan": plan}})
        await self.follow(thread, held)
        return thread, held

    async def pack(self, thread: str, held: Mapping[str, str], session: str = SESSION) -> dict[str, Any]:
        """Ask for the run's pack, and wait until it is made or is not."""
        asked = await self.http.post(f"/runs/{thread}/pack", headers=held, json={"session": session})
        assert asked.status_code == 202, asked.text
        await self.packs.queue.join()
        found: dict[str, Any] = (await self.http.get(f"/runs/{thread}/pack", headers=held)).json()
        return found


type Work[T] = Callable[[App], Awaitable[T]]


class Setting:
    def __init__(
        self,
        opa: RunningOPA,
        schemas: Path,
        registry: Registry,
        outlines: Outlines,
        repository: Path,
        downloads: Path,
    ) -> None:
        self.opa, self.schemas, self.registry, self.outlines, self.repository = (
            opa,
            schemas,
            registry,
            outlines,
            repository,
        )
        self.documents = Documents(repository / "app" / "schemas")
        self.downloads = downloads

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
        app = App(built, self.documents, self.downloads)
        working = asyncio.create_task(app.worker.serve(app.queue))
        exporting = asyncio.create_task(app.exporter.serve())
        try:
            yield app
        finally:
            working.cancel()
            exporting.cancel()
            await app.http.aclose()


@pytest.fixture
def setting(
    opa: RunningOPA,
    decision_schemas: Path,
    registry: Registry,
    outlines: Outlines,
    repository: Path,
    tmp_path: Path,
) -> Setting:
    return Setting(opa, decision_schemas, registry, outlines, repository, tmp_path / "downloads")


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


# A way between places


LUTSEN, GRAND_MARAIS = [-90.675, 47.647], [-90.334, 47.75]
ALONG_THE_SHORE = {"places": [LUTSEN, GRAND_MARAIS], "mode": "drive"}


def the_router(status: int = 200, answer: Any = None) -> Router:
    """A router that gives the recorded way, or the answer given."""
    if answer is None:
        kept = Path(__file__).parent / "routes" / "drive.json"
        answer = json.loads(kept.read_text(encoding="utf-8"))["answer"]
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json=answer))
    return Router("http://router.test", datetime.date(2026, 12, 20), covers="Minnesota", transport=transport)


def test_a_way_is_offered_while_the_run_waits_for_its_plan(setting: Setting) -> None:
    async def work(app: App) -> tuple[dict[str, Any], dict[str, Any]]:
        app.runs.router = the_router()
        thread, held = await app.start()
        await app.follow(thread, held)
        asked = (await app.http.get(f"/threads/{thread}", headers=held)).json()
        return asked, (await app.http.post(f"/runs/{thread}/way", headers=held, json=ALONG_THE_SHORE)).json()

    asked, way = setting.run(work)
    assert asked["router"] == {"covers": "Minnesota", "data_date": "2026-12-20"}
    assert (way["found"], way["distance_m"], way["duration_minutes"]) == (True, 28_726, 21)
    assert len(way["gaps_m"]) == 2
    line = way["route"]["coordinates"]
    assert (way["route"]["type"], line[0], line[-1]) == ("LineString", LUTSEN, GRAND_MARAIS)


def test_no_way_says_why_and_no_answer_is_not_no_way(setting: Setting) -> None:
    async def work(app: App) -> list[httpx.Response]:
        thread, held = await app.start()
        await app.follow(thread, held)
        found = []
        for router in (the_router(400, {"error_code": 171}), the_router(500, {}), None):
            app.runs.router = router
            found.append(await app.http.post(f"/runs/{thread}/way", headers=held, json=ALONG_THE_SHORE))
        assert "router" not in (await app.http.get(f"/threads/{thread}", headers=held)).json()
        return found

    none, failed, absent = setting.run(work)
    assert none.json() == {"found": False, "why": "no road the router knows is near one of the places"}
    assert [each.status_code for each in (none, failed, absent)] == [200, 503, 503]


def test_a_way_needs_the_run_s_token_a_waiting_run_and_whole_places(setting: Setting) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> list[int]:
        app.runs.router = the_router()
        thread, held = await app.start()
        await app.follow(thread, held)
        codes = [(await app.http.post(f"/runs/{thread}/way", json=ALONG_THE_SHORE)).status_code]
        for wrong in (
            {"places": [LUTSEN], "mode": "drive"},
            {"places": [LUTSEN] * 21, "mode": "drive"},
            {"places": [LUTSEN, [47.75, -190]], "mode": "drive"},
            {"places": [LUTSEN, GRAND_MARAIS], "mode": "fly"},
        ):
            codes.append((await app.http.post(f"/runs/{thread}/way", headers=held, json=wrong)).status_code)
        await app.http.post(f"/threads/{thread}/resume", headers=held, json={"answer": {"plan": plan}})
        await app.follow(thread, held)
        codes.append((await app.http.post(f"/runs/{thread}/way", headers=held, json=ALONG_THE_SHORE)).status_code)
        return codes

    assert setting.run(work) == [404, 422, 422, 422, 422, 409]


def test_roads_are_optional_and_never_kept_in_the_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert roads({}) is None
    assert "drawn by hand" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="outside the repository"):
        roads({"GONOGO_ROUTES": str(ROOT / "routes")})
    with pytest.raises(SystemExit, match=r"build-routes\.sh"):
        roads({"GONOGO_ROUTES": str(tmp_path)})


# A place by its name


@pytest.fixture
def gazetteer(tmp_path: Path) -> Iterator[Gazetteer]:
    place = Place("Lutsen", (), "town or settlement", TOWN, "Cook County, Minnesota", "MN", (-90.675, 47.647), 190)
    lake = Place("Lutsen Lake", (), "lake", OUTDOORS, "Cook County, Minnesota", "MN", (-90.7, 47.7))
    source = {"name": "GeoNames (CC BY 4.0)", "data_date": "2026-12-21"}
    write([place, lake], {"covers": "Minnesota", "sources": [source]}, tmp_path / "names.sqlite")
    with Gazetteer(tmp_path / "names.sqlite") as names:
        yield names


def test_a_place_is_looked_up_while_the_run_waits_for_its_plan(
    setting: Setting, gazetteer: Gazetteer, capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> tuple[dict[str, Any], dict[str, Any], list[int]]:
        thread, held = await app.start()
        await app.follow(thread, held)
        path = f"/runs/{thread}/places"
        codes = [(await app.http.post(path, headers=held, json={"name": "Lutsen"})).status_code]
        assert "names" not in (await app.http.get(f"/threads/{thread}", headers=held)).json()
        app.runs.names = gazetteer
        asked = (await app.http.get(f"/threads/{thread}", headers=held)).json()
        found = (await app.http.post(path, headers=held, json={"name": "Lutsen"})).json()
        codes.append((await app.http.post(path, json={"name": "Lutsen"})).status_code)
        codes += [
            (await app.http.post(path, headers=held, json=wrong)).status_code
            for wrong in ({}, {"name": ""}, {"name": "x" * 201})
        ]
        await app.http.post(f"/threads/{thread}/resume", headers=held, json={"answer": {"plan": plan}})
        await app.follow(thread, held)
        codes.append((await app.http.post(path, headers=held, json={"name": "Lutsen"})).status_code)
        return asked, found, codes

    asked, found, codes = setting.run(work)
    assert asked["names"]["covers"] == "Minnesota"
    assert asked["names"]["sources"][0]["name"] == "GeoNames (CC BY 4.0)"
    town = {
        "name": "Lutsen",
        "kind": "town or settlement",
        "area": "Cook County, Minnesota",
        "at": [-90.675, 47.647],
    }
    assert found["total"] == 2
    assert found["places"][0] == town
    assert found["places"][1]["near"]["name"] == "Lutsen"
    assert codes == [503, 404, 422, 422, 422, 409]
    said = capfd.readouterr()
    assert "Lutsen" not in said.out + said.err + caplog.text, "a name looked up is never logged"


def test_names_are_optional_and_never_kept_in_the_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert place_names({}) is None
    assert "marked by hand" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="outside the repository"):
        place_names({"GONOGO_NAMES": str(ROOT / "names.sqlite")})
    with pytest.raises(SystemExit, match=r"build-names\.sh"):
        place_names({"GONOGO_NAMES": str(tmp_path / "names.sqlite")})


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


# The download pack


def test_a_pack_is_asked_for_made_and_downloaded(setting: Setting) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> tuple[dict[str, Any], dict[str, Any], httpx.Response, int]:
        thread, held = await app.brief(plan)
        before = (await app.http.get(f"/runs/{thread}/pack", headers=held)).json()
        early = await app.http.get(f"/runs/{thread}/pack.zip", headers=held)
        ready = await app.pack(thread, held)
        return before, ready, await app.http.get(f"/runs/{thread}/pack.zip", headers=held), early.status_code

    before, ready, file, early = setting.run(work)
    assert before["state"] == "none" and early == 404
    assert ready["state"] == "ready" and ready["map"] is False
    # The size is known before the download starts.
    assert ready["bytes"] == len(file.content)
    assert file.headers["content-type"] == "application/zip"
    assert file.headers["cache-control"] == "no-store"
    assert ready["name"] in file.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(file.content)) as archive:
        assert any(name.endswith("/briefing.pdf") for name in archive.namelist())


def test_a_pack_needs_the_run_s_token_and_a_briefing(setting: Setting) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> list[int]:
        thread, held = await app.start()
        await app.follow(thread, held)
        body = {"session": SESSION}
        waiting = await app.http.post(f"/runs/{thread}/pack", headers=held, json=body)
        await app.http.post(f"/threads/{thread}/resume", headers=held, json={"answer": {"plan": plan}})
        await app.follow(thread, held)
        await app.pack(thread, held)
        wrong = {"Authorization": "Bearer " + "A" * 43}
        return [
            waiting.status_code,
            (await app.http.post(f"/runs/{thread}/pack", headers=wrong, json=body)).status_code,
            (await app.http.get(f"/runs/{thread}/pack", headers=wrong)).status_code,
            (await app.http.get(f"/runs/{thread}/pack.zip", headers=wrong)).status_code,
            (await app.http.post(f"/runs/{thread}/pack", headers=held, json={"session": "short"})).status_code,
        ]

    assert setting.run(work) == [409, 404, 404, 404, 422]


def test_a_pack_asked_for_again_is_the_same_one(setting: Setting) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> tuple[list[str], int, dict[str, Any], dict[str, Any], Mapping[str, Any]]:
        thread, held = await app.brief(plan)
        twice = await asyncio.gather(
            *(app.http.post(f"/runs/{thread}/pack", headers=held, json={"session": SESSION}) for _ in range(2))
        )
        queued = app.packs.queue.qsize()
        first = await app.pack(thread, held)
        return (
            [each.json()["state"] for each in twice],
            queued,
            first,
            await app.pack(thread, held),
            app.counts.exports(SESSION),
        )

    states, queued, first, again, counts = setting.run(work)
    assert states == ["building", "building"] and queued <= 1
    assert first["state"] == "ready" and first == again
    assert counts == {"session": {"exports_day": 1}}


def test_past_the_day_s_limit_a_pack_is_refused_with_its_reason(setting: Setting) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> tuple[dict[str, Any], dict[str, Any], Mapping[str, Any], list[Path]]:
        thread, held = await app.brief(plan)
        for _ in range(4):
            app.counts.exported(SESSION)
        refused = await app.pack(thread, held)
        counts = app.counts.exports(SESSION)
        kept = list(setting.downloads.iterdir())
        # Another device's session has its own count.
        return refused, await app.pack(thread, held, "another-session-of-the-app"), counts, kept

    refused, other, counts, kept = setting.run(work)
    assert refused["state"] == "refused"
    (reason,) = refused["refusals"]
    assert reason["rule"] == "admission.refuse.session-exports-day"
    assert reason["text"] and reason["retry_at"]
    assert refused["guidance"]["numbers"]
    # A refusal is not a pack, so trying again does not move the limit.
    assert counts == {"session": {"exports_day": 4}}
    assert kept == []
    assert other["state"] == "ready"


def test_with_no_policy_there_is_no_pack(setting: Setting, monkeypatch: pytest.MonkeyPatch) -> None:
    plan = the_plan(setting.repository)

    async def silent(*_: object) -> None:
        raise Unavailable("OPA was not reached about admission")

    async def work(app: App) -> tuple[dict[str, Any], Mapping[str, Any]]:
        thread, held = await app.brief(plan)
        monkeypatch.setattr(Policy, "decide", silent)
        return await app.pack(thread, held), app.counts.exports(SESSION)

    found, counts = setting.run(work)
    assert found["state"] == "failed"
    assert counts == {"session": {"exports_day": 0}}


def test_a_pack_that_cannot_be_built_fails_and_the_next_is_made(
    setting: Setting, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = the_plan(setting.repository)

    def broken(*_: object) -> None:
        raise RuntimeError("no pango")

    async def work(app: App) -> tuple[str, str]:
        thread, held = await app.brief(plan)
        with monkeypatch.context() as patched:
            patched.setattr("agents.runs.exporter.build", broken)
            first = await app.pack(thread, held)
        return first["state"], (await app.pack(thread, held))["state"]

    assert setting.run(work) == ("failed", "ready")


def test_a_pack_goes_with_its_run(setting: Setting) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> tuple[list[int], list[Path]]:
        thread, held = await app.brief(plan)
        await app.pack(thread, held)
        modes = [setting.downloads.stat().st_mode & 0o777, next(setting.downloads.iterdir()).stat().st_mode & 0o777]
        await app.http.delete(f"/runs/{thread}", headers=held)
        return modes, list(setting.downloads.iterdir())

    modes, after = setting.run(work)
    # Only its owner may read a pack: it holds the plan.
    assert modes == [0o700, 0o600]
    assert after == []


def test_a_pack_whose_run_was_deleted_meanwhile_is_not_kept(setting: Setting) -> None:
    plan = the_plan(setting.repository)

    async def work(app: App) -> tuple[int, list[Path]]:
        thread, held = await app.brief(plan)
        await app.http.post(f"/runs/{thread}/pack", headers=held, json={"session": SESSION})
        deleted = await app.http.delete(f"/runs/{thread}", headers=held)
        await app.packs.queue.join()
        return deleted.status_code, list(setting.downloads.iterdir())

    assert setting.run(work) == (204, [])


def test_a_pack_an_earlier_process_left_is_swept(setting: Setting) -> None:
    """Its run is not in memory or in the checkpoints. Its name dates it."""

    async def work(app: App) -> tuple[int, bool, int, bool]:
        thread = thread_id("local")
        left = setting.downloads / f"{thread}.zip"
        left.write_bytes(b"a plan")
        started = made(thread)
        assert started is not None
        early = await sweep(app.runs, 7, started + datetime.timedelta(days=6))
        kept = left.exists()
        late = await sweep(app.runs, 7, started + datetime.timedelta(days=8))
        return early, kept, late, left.exists()

    assert setting.run(work) == (0, True, 1, False)


def test_a_half_written_pack_is_cleared_at_start(tmp_path: Path) -> None:
    (tmp_path / "local-x.part").write_bytes(b"half")
    Packs(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_downloads_are_never_kept_in_the_repository(tmp_path: Path) -> None:
    for inside in (ROOT, ROOT / "app" / "downloads"):
        with pytest.raises(ValueError, match="inside the repository"):
            downloads({"GONOGO_DOWNLOADS": str(inside)})
    assert downloads({"GONOGO_DOWNLOADS": str(tmp_path)}) == tmp_path.resolve()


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
