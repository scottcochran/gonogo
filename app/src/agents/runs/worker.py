"""worker.py: takes run requests and runs the graph (ADR 0009).

A request starts a run or resumes one stopped at an interrupt. The worker
runs the graph until it stops, and publishes the run's events as it goes:
started, one for each stage that finishes, then interrupted, completed or
failed.

A request may be delivered twice: Kafka delivers at least once. A request
to start a thread that already has a checkpoint is a second copy, and is
dropped, so a run never starts over. On one machine the queue is in memory
and delivers once, but the rule is the same.

A fault in the app ends the run as failed. Its error goes to this process's
log, with the thread and the stage, never the state: the state holds the
user's plan (ADR 0039).
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from langgraph.types import Command

from agents.graph.build import Graph
from agents.graph.services import Services
from agents.graph.state import start
from agents.runs.access import Counts
from agents.runs.events import COMPLETED, FAILED, INTERRUPTED, STARTED, STEP, Events, step

log = logging.getLogger(__name__)

BEGIN, RESUME = "begin", "resume"


@dataclass(frozen=True, slots=True)
class Request:
    """A run request: begin a thread with the user's request and the counts,
    or resume one with the user's answer."""

    kind: str
    thread: str
    request: str = ""
    counts: Mapping[str, Any] | None = None
    answer: Any = None


type Publish = Callable[[Mapping[str, Any]], Awaitable[object]]


class Worker:
    def __init__(self, app: Graph, services: Services, events: Events, publish: Publish, counts: Counts) -> None:
        self._app = app
        self._services = services
        self._events = events
        self._publish = publish
        self._counts = counts

    async def serve(self, queue: "asyncio.Queue[Request]") -> None:
        """Take requests from the queue, one at a time, for ever."""
        while True:
            request = await queue.get()
            try:
                await self.run(request)
            finally:
                queue.task_done()

    async def run(self, request: Request) -> None:
        """Run one request until the graph stops."""
        config: Any = {"configurable": {"thread_id": request.thread}}
        if request.kind == BEGIN:
            if (await self._app.aget_state(config)).values:
                log.warning("dropped a second request to begin %s", request.thread)
                return
            given: Any = start(request.thread, request.request, dict(request.counts or {}))
        else:
            given = Command(resume=request.answer)
        began = last = time.monotonic()
        spent = 0
        await self._send(STARTED, request.thread, {"resumed": request.kind == RESUME})
        try:
            async for chunk in self._app.astream(given, config, context=self._services, stream_mode="updates"):
                for node, update in chunk.items():
                    if node == "__interrupt__":
                        continue
                    now = time.monotonic()
                    tokens, roles = _spent(update)
                    spent += tokens
                    data = {"step": step(node), "duration_ms": _ms(now - last), "tokens": tokens, "roles": roles}
                    await self._send(STEP, request.thread, data)
                    last = now
        except Exception:
            snapshot = await self._app.aget_state(config)
            where = step(snapshot.next[0]) if snapshot.next else "admit-request"
            log.exception("run %s failed at %s", request.thread, where)
            await self._send(FAILED, request.thread, _totals(where, began, spent))
            self._counts.spent(spent)
            self._counts.ended(request.thread)
            return
        snapshot = await self._app.aget_state(config)
        asking = [task.name for task in snapshot.tasks if task.interrupts]
        if asking:
            await self._send(INTERRUPTED, request.thread, _totals(step(asking[0]), began, spent))
            self._counts.spent(spent)
            return
        await self._send(COMPLETED, request.thread, self._completed(snapshot.values, began, spent))
        self._counts.spent(spent)
        self._counts.ended(request.thread)

    def _completed(self, state: Mapping[str, Any], began: float, spent: int) -> dict[str, Any]:
        """How the run ended, as an event may say it (ADR 0039)."""
        briefing = state.get("briefing", {})
        data: dict[str, Any] = {
            "ending": state["ended"]["kind"],
            "policy": self._services.about.digest,
            "sources": sorted({line["source"] for line in state.get("asked", {}).get("ask", [])}),
            "duration_ms": _ms(time.monotonic() - began),
            "tokens": spent,
        }
        if "verdict" in briefing:
            data["verdict"] = briefing["verdict"]["class"]
        if "plan" in state:
            data["profile"] = state["plan"]["profile"]
        return data

    async def _send(self, kind: str, thread: str, data: Mapping[str, Any]) -> None:
        await self._publish(self._events.make(kind, thread, data))


def _spent(update: Any) -> tuple[int, list[str]]:
    """The tokens a stage spent and the roles it asked, from its update."""
    if not isinstance(update, Mapping):
        return 0, []
    roles = sorted({model["role"] for model in update.get("models", [])})
    return int(update.get("tokens", 0)), roles


def _totals(where: str, began: float, spent: int) -> dict[str, Any]:
    return {"step": where, "duration_ms": _ms(time.monotonic() - began), "tokens": spent}


def _ms(seconds: float) -> int:
    return max(0, round(seconds * 1000))
