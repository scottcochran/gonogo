"""exporter.py: builds the download packs the api queued (ADR 0037).

For each request, admission is asked at its export stage with the session's
count of packs (ADR 0034). It refuses, or says how much map the pack may
hold. Then the pack is built from the stored briefing. Nothing is assessed
again and no model or source is asked.

A pack is built in a thread, one at a time, because drawing a PDF keeps a
processor busy for about a second and the api must go on answering.

Policy fails closed: with no decision there is no pack (ADR 0026). A pack
refused, or never decided on, is taken back out of the session's count. One
that failed while it was built stays in it, so a pack that cannot be built
is not asked for without end.

In the clouds this is the worker role's second consumer, in the group
<cloud>.agents.export.
"""

import asyncio
import datetime
import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from agents.graph.build import Graph
from agents.graph.services import Services
from agents.pack.build import Limits, Pack, build
from agents.policy.client import PolicyFailure
from agents.runs.access import Counts
from agents.runs.packs import ExportRequest, Packs
from agents.runs.retention import made
from agents.sources.clock import stamp

log = logging.getLogger(__name__)


class Exporter:
    def __init__(
        self, app: Graph, services: Services, packs: Packs, counts: Counts, days: int, basemap: Path | None = None
    ) -> None:
        self._app = app
        self._services = services
        self._packs = packs
        self._counts = counts
        self._days = days
        self._basemap = basemap

    async def serve(self) -> None:
        """Take requests from the queue, one at a time, for ever."""
        while True:
            request = await self._packs.queue.get()
            try:
                await self.run(request)
            # One pack that cannot be built must not stop the next.
            except Exception:
                log.exception("the pack of run %s failed", request.thread)
                self._packs.failed(request.thread)
            finally:
                self._packs.queue.task_done()

    async def run(self, request: ExportRequest) -> None:
        """Ask admission, and build and store one pack."""
        question = {"now": stamp(self._services.clock()), "stage": "export", "counts": dict(request.counts)}
        try:
            decision = (await self._services.policy.decide("admission", question)).result
        except PolicyFailure as error:
            log.warning("no decision on the pack of run %s: %s", request.thread, error)
            self._counts.not_exported(request.session, request.counted)
            self._packs.failed(request.thread)
            return
        if decision["outcome"] != "admit":
            self._counts.not_exported(request.session, request.counted)
            self._packs.refused(request.thread, list(decision["refusals"]), decision.get("guidance", {}))
            return
        snapshot = await self._app.aget_state({"configurable": {"thread_id": request.thread}})
        # The run may have been deleted while its pack waited.
        if "briefing" not in snapshot.values or not self._packs.wanted(request.thread):
            self._packs.failed(request.thread)
            return
        limits = Limits(max_zoom=decision["export"]["max_zoom"], max_tiles=decision["export"]["max_tiles"])
        pack = await asyncio.to_thread(self._build, request.thread, snapshot.values, limits)
        await self._packs.keep(request.thread, pack)

    def _build(self, thread: str, values: Mapping[str, Any], limits: Limits) -> Pack:
        now = self._services.clock()
        guidance = values.get("ended", {}).get("guidance") or {}
        return build(
            values["briefing"],
            self._services.registry,
            limits,
            now,
            (made(thread) or now) + datetime.timedelta(days=self._days),
            self._basemap,
            guidance.get("numbers"),
        )
