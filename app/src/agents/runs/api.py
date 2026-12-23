"""api.py: the HTTP interface to runs (ADR 0009, 0034).

  POST   /runs                  start a run; returns its id and its token, once
  GET    /runs/{id}             what the run is doing, from its events
  GET    /runs/{id}/events      its events as they arrive (server-sent events)
  GET    /threads/{id}          what it is asking, or the briefing it made
  POST   /threads/{id}/resume   answer what it asked
  POST   /runs/{id}/way         a way between places, from the router, while the
                                run waits for its plan
  POST   /runs/{id}/places      places by name, from the gazetteer, while the
                                run waits for its plan
  POST   /runs/{id}/pack        ask for the briefing's download pack
  GET    /runs/{id}/pack        whether the pack is ready, and its size
  GET    /runs/{id}/pack.zip    the pack
  DELETE /runs/{id}             forget the run, its events, checkpoints and pack
  GET    /tiles/basemap.pmtiles the map's basemap, in byte ranges, when one is set
  GET    /                      the web app, when web/dist is built (web.py)

Every run route but the first needs the run's token, as `Authorization: Bearer
<token>`. A wrong token and a run that does not exist get the same 404.

The api does not run the graph. It puts a request on the queue for the
worker and returns at once (ADR 0009): a run takes longer than a request
should. A client follows its events, and reads the thread when the run waits
or ends.

A pack is built by a worker too (exporter.py). The api counts it, queues it
and says at once that it is being made; the client asks again until it is
ready, refused or failed (ADR 0037).

A way is asked of the router at once and not queued: it takes milliseconds.
It is offered to the user, and becomes part of a plan only when they confirm
one (ADR 0024). With no router the user draws the way by hand. A place is
looked up by name in the same way, and the user picks one (ADR 0054).

The events say what happened, and never what was asked or where (ADR 0039).
What was asked, the plan and the briefing are read from the thread, here in
the home cloud, with the token.

FastAPI's own telemetry is turned off. Spans and logs come with the
observability of phase 6, and carry ids and counts only (ADR 0014, 0039).
"""

import asyncio
import re
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from agents.graph.build import Graph, thread_id
from agents.names.gazetteer import Gazetteer
from agents.routes.client import NoRoute, Router, RouterFailure
from agents.runs.access import Counts, Tokens
from agents.runs.packs import BUILDING, READY, ExportRequest, Packs
from agents.runs.readmodel import ENDED, QUEUED, RUNNING, WAITING, ReadModel
from agents.runs.web import serve_web
from agents.runs.worker import BEGIN, RESUME
from agents.runs.worker import Request as RunRequest

# A session token is the web app's own random string, kept on the device. It
# names no person and is used only to count (ADR 0034).
SESSION = r"^[A-Za-z0-9_-]{16,128}$"
BEARER = re.compile(r"^Bearer ([A-Za-z0-9_-]{16,128})$")
NOT_FOUND = "no such run"


type Longitude = Annotated[float, Field(ge=-180, le=180)]
type Latitude = Annotated[float, Field(ge=-90, le=90)]


class NewRun(BaseModel):
    request: str = Field(min_length=1)
    session: str = Field(pattern=SESSION)


class Answer(BaseModel):
    answer: dict[str, Any]


class NewWay(BaseModel):
    # Twenty is the router's own limit for a way by car.
    places: list[tuple[Longitude, Latitude]] = Field(min_length=2, max_length=20)
    mode: Literal["drive", "cycle", "walk"]


class NewName(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class NewPack(BaseModel):
    session: str = Field(pattern=SESSION)


class Runs:
    """What the api works with."""

    def __init__(
        self,
        app: Graph,
        queue: "asyncio.Queue[RunRequest]",
        read_model: ReadModel,
        tokens: Tokens,
        counts: Counts,
        cloud: str,
        packs: Packs,
        router: Router | None = None,
        names: Gazetteer | None = None,
    ) -> None:
        self.app = app
        self.queue = queue
        self.read_model = read_model
        self.tokens = tokens
        self.counts = counts
        self.cloud = cloud
        self.packs = packs
        self.router = router
        self.names = names

    async def create(self, request: str, session: str, address: str) -> tuple[str, str]:
        """Queue a new run. Returns its thread id and its token."""
        thread = thread_id(self.cloud)
        counts = self.counts.now(session, address)
        self.counts.started(session, address, thread)
        token = self.tokens.issue(thread)
        await self.read_model.queue(thread)
        await self.queue.put(RunRequest(kind=BEGIN, thread=thread, request=request, counts=counts))
        return thread, token

    async def resume(self, thread: str, answer: dict[str, Any]) -> None:
        await self.read_model.queue(thread)
        await self.queue.put(RunRequest(kind=RESUME, thread=thread, answer=answer))

    async def thread(self, thread: str) -> dict[str, Any]:
        """What the run asks or made, from its checkpoints."""
        state = self.read_model.state(thread)
        found: dict[str, Any] = {"run": thread, "state": state}
        if state in (QUEUED, RUNNING):
            return found
        snapshot = await self.app.aget_state({"configurable": {"thread_id": thread}})
        if state == WAITING:
            found["asking"] = [pending.value for task in snapshot.tasks for pending in task.interrupts]
            if self.router is not None:
                found["router"] = {"covers": self.router.covers, "data_date": self.router.data_date.isoformat()}
            if self.names is not None:
                found["names"] = {"covers": self.names.covers, "sources": self.names.sources}
            return found
        values = snapshot.values
        ended = values.get("ended", {"kind": "failed"})
        found["ended"] = {key: value for key, value in ended.items() if key != "why"}
        if "briefing" in values:
            found["briefing"] = values["briefing"]
        return found

    async def way(self, places: list[tuple[float, float]], mode: str) -> dict[str, Any]:
        """A way through the places, or why there is none. Raises
        RouterFailure when that is not known."""
        if self.router is None:
            raise RouterFailure("there is no router")
        try:
            route = await self.router.route(places, mode)
        except NoRoute as none:
            return {"found": False, "why": str(none)}
        return {
            "found": True,
            "route": route.joined(places),
            "distance_m": route.distance_m,
            "duration_minutes": route.duration_minutes,
            "gaps_m": list(route.gaps_m),
        }

    def export(self, thread: str, session: str) -> dict[str, Any]:
        """Queue the run's pack, unless there is one or one is being made."""
        if self.packs.status(thread)["state"] not in (BUILDING, READY):
            counts = self.counts.exports(session)
            counted = self.counts.exported(session)
            self.packs.ask(ExportRequest(thread=thread, session=session, counted=counted, counts=counts))
        return self.packs.status(thread)

    async def delete(self, thread: str) -> None:
        """Forget the run (ADR 0039): its checkpoints, its events, its
        download pack, its token."""
        checkpointer = self.app.checkpointer
        if checkpointer is not None and not isinstance(checkpointer, bool):
            await checkpointer.adelete_thread(thread)
        self.packs.forget(thread)
        self.read_model.forget(thread)
        self.tokens.forget(thread)
        self.counts.ended(thread)


def create(runs: Runs, web: Path | None = None, basemap: Path | None = None) -> FastAPI:
    """The api, over these runs; the web app built in web/ when one is
    given (ADR 0032); and the basemap file when one is given (ADR 0036)."""
    api = FastAPI(
        title="gonogo",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False},
    )

    def held(run: str, authorization: Annotated[str | None, Header()] = None) -> str:
        """The run, if this request holds its token."""
        found = BEARER.match(authorization or "")
        if not runs.read_model.known(run) or not runs.tokens.holds(run, found.group(1) if found else None):
            raise HTTPException(status_code=404, detail=NOT_FOUND)
        return run

    Held = Annotated[str, Depends(held)]  # noqa: N806 - a type, named as one

    @api.post("/runs", status_code=202)
    async def start_run(body: NewRun, request: Request) -> dict[str, str]:
        address = request.client.host if request.client else "unknown"
        thread, token = await runs.create(body.request, body.session, address)
        return {"run": thread, "token": token}

    @api.get("/runs/{run}")
    async def read_run(run: Held) -> dict[str, Any]:
        events = runs.read_model.events(run)
        found: dict[str, Any] = {"run": run, "state": runs.read_model.state(run), "events": len(events)}
        if events and events[-1]["type"] == "agent.run.completed.v1":
            found["ending"] = events[-1]["data"]["ending"]
            if "verdict" in events[-1]["data"]:
                found["verdict"] = events[-1]["data"]["verdict"]
        return found

    @api.get("/runs/{run}/events", response_class=EventSourceResponse)
    async def follow_run(
        run: Held, last_event_id: Annotated[str | None, Header()] = None
    ) -> AsyncIterator[ServerSentEvent]:
        async for event in runs.read_model.follow(run, after=last_event_id):
            yield ServerSentEvent(data=event, id=event["id"], event=event["type"])

    @api.get("/threads/{run}")
    async def read_thread(run: Held) -> dict[str, Any]:
        return await runs.thread(run)

    @api.post("/threads/{run}/resume", status_code=202)
    async def resume_thread(run: Held, body: Answer) -> dict[str, str]:
        if runs.read_model.state(run) != WAITING:
            raise HTTPException(status_code=409, detail="the run is not waiting for an answer")
        await runs.resume(run, body.answer)
        return {"run": run}

    @api.post("/runs/{run}/way")
    async def find_way(run: Held, body: NewWay) -> dict[str, Any]:
        if runs.read_model.state(run) != WAITING:
            raise HTTPException(status_code=409, detail="the run is not waiting for a plan")
        try:
            return await runs.way(body.places, body.mode)
        except RouterFailure as failure:
            # The failure names no place (client.py).
            raise HTTPException(status_code=503, detail=str(failure)) from failure

    @api.post("/runs/{run}/places")
    async def find_places(run: Held, body: NewName) -> dict[str, Any]:
        if runs.read_model.state(run) != WAITING:
            raise HTTPException(status_code=409, detail="the run is not waiting for a plan")
        if runs.names is None:
            raise HTTPException(status_code=503, detail="there is no list of place names")
        found, total = runs.names.find(body.name)
        return {"places": [each.as_json() for each in found], "total": total}

    @api.post("/runs/{run}/pack", status_code=202)
    async def ask_for_pack(run: Held, body: NewPack) -> dict[str, Any]:
        if "briefing" not in await runs.thread(run):
            raise HTTPException(status_code=409, detail="the run has no briefing to pack")
        return runs.export(run, body.session)

    @api.get("/runs/{run}/pack")
    async def read_pack(run: Held) -> dict[str, Any]:
        return runs.packs.status(run)

    @api.get("/runs/{run}/pack.zip")
    async def download_pack(run: Held) -> FileResponse:
        path = runs.packs.file(run)
        if path is None:
            raise HTTPException(status_code=404, detail="the pack is not ready")
        # The pack holds the plan: no cache on the way may keep it.
        name = runs.packs.status(run)["name"]
        return FileResponse(path, media_type="application/zip", filename=name, headers={"Cache-Control": "no-store"})

    @api.delete("/runs/{run}", status_code=204)
    async def delete_run(run: Held) -> Response:
        if runs.read_model.state(run) not in (WAITING, ENDED):
            raise HTTPException(status_code=409, detail="the run is still going")
        await runs.delete(run)
        return Response(status_code=204)

    @api.get("/tiles/basemap.pmtiles")
    async def read_basemap() -> FileResponse:
        # The stand-in for the tile bucket on one machine (ADR 0036, 0044). The
        # map reads the file a range at a time; Starlette answers a Range
        # header with the bytes asked for.
        if basemap is None or not basemap.is_file():
            raise HTTPException(status_code=404, detail="no basemap is set: see scripts/get-basemap.sh")
        return FileResponse(basemap, media_type="application/vnd.pmtiles")

    if web is not None and not serve_web(api, web):
        sys.stderr.write(f"{web / 'dist'} is not built: run `npm run build` in web/ to serve the app\n")
    return api
