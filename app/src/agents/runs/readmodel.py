"""readmodel.py: the events of every run, as the api reads them (ADR 0009).

In the clouds the read model is a Postgres table, filled from the run-events
topic of all three clouds and keyed by event id, so that an event delivered
twice is stored once (ADR 0008). On one machine it is this: the same rule,
in memory, gone with the process.

The read model also knows what the api has asked for and the worker has not
yet started: a run created or resumed is `queued` until its first event
arrives. So a client that asks for the events of a run it has just resumed
waits for the new ones, and is not handed the old interrupt as the end.
"""

import asyncio
from collections.abc import AsyncIterator, Mapping
from typing import Any

from agents.runs.events import COMPLETED, FAILED, INTERRUPTED

# What a run is doing, from its last event.
QUEUED, RUNNING, WAITING, ENDED = "queued", "running", "waiting", "ended"


class ReadModel:
    def __init__(self) -> None:
        self._seen: set[str] = set()
        self._events: dict[str, list[dict[str, Any]]] = {}
        self._queued: set[str] = set()
        self._changed = asyncio.Condition()

    async def add(self, event: Mapping[str, Any]) -> bool:
        """Store an event. False when it was stored before."""
        async with self._changed:
            if event["id"] in self._seen:
                return False
            self._seen.add(event["id"])
            self._events.setdefault(event["subject"], []).append(dict(event))
            self._queued.discard(event["subject"])
            self._changed.notify_all()
            return True

    async def queue(self, thread: str) -> None:
        """Note that the api has asked the worker to run this thread."""
        async with self._changed:
            self._queued.add(thread)
            self._changed.notify_all()

    def known(self, thread: str) -> bool:
        return thread in self._events or thread in self._queued

    def events(self, thread: str) -> list[dict[str, Any]]:
        return list(self._events.get(thread, []))

    def state(self, thread: str) -> str:
        """queued, running, waiting or ended."""
        if thread in self._queued:
            return QUEUED
        held = self._events.get(thread)
        if not held:
            return QUEUED
        last = held[-1]["type"]
        if last == INTERRUPTED:
            return WAITING
        if last in (COMPLETED, FAILED):
            return ENDED
        return RUNNING

    def forget(self, thread: str) -> None:
        """Drop a run's events, when its token holder deletes it (ADR 0039).
        Their ids are kept, so a late copy is not stored again."""
        self._events.pop(thread, None)
        self._queued.discard(thread)

    async def follow(self, thread: str, after: str | None = None) -> AsyncIterator[dict[str, Any]]:
        """A run's events after the one with this id, as they arrive, until
        the run waits or ends."""
        index = 0
        if after is not None:
            ids = [event["id"] for event in self._events.get(thread, [])]
            index = ids.index(after) + 1 if after in ids else 0
        while True:
            async with self._changed:
                while index >= len(self._events.get(thread, [])) and self._moving(thread):
                    await self._changed.wait()
                fresh = self._events.get(thread, [])[index:]
                index += len(fresh)
                stopped = not self._moving(thread)
            for event in fresh:
                yield event
            if stopped:
                return

    def _moving(self, thread: str) -> bool:
        """Whether more events of this run are to come without being asked."""
        return self.known(thread) and self.state(thread) in (QUEUED, RUNNING)
