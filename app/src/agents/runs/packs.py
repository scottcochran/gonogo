"""packs.py: the download packs asked for, and where they are kept (ADR 0037).

The api notes each pack it is asked for here and queues it; the exporter
builds it; the api reads its state and serves its file. In the clouds the
queue is the topic local.briefing.export-requests.v1 and the folder is the
home cloud's download bucket. On one machine they are this: a queue in
memory, and a folder outside the repository that only its owner can read,
because a pack holds a user's plan.

There is one pack for one run. A pack goes when its run goes: deleted by the
holder of its token, or swept after the retention period (ADR 0046).

A pack's state says what a client may be told. It names each source whose
results were left out, and never says what the plan was.
"""

import asyncio
import datetime
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agents.pack.build import Pack

# What a pack is doing. A pack refused or failed may be asked for again.
NONE, BUILDING, READY, REFUSED, FAILED = "none", "building", "ready", "refused", "failed"


@dataclass(frozen=True, slots=True)
class ExportRequest:
    """A pack to build: the run, the counts admission is given, and the
    session and time it was counted under, to take it back if refused."""

    thread: str
    session: str
    counted: datetime.datetime
    counts: Mapping[str, Any]


class Packs:
    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self.queue: asyncio.Queue[ExportRequest] = asyncio.Queue()
        self._held: dict[str, dict[str, Any]] = {}
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)
        # A file half written when the process last stopped is of no use.
        for part in folder.glob("*.part"):
            part.unlink()

    def status(self, thread: str) -> dict[str, Any]:
        """What the api says about a run's pack."""
        return {"run": thread, **self._held.get(thread, {"state": NONE})}

    def ask(self, request: ExportRequest) -> None:
        """Queue a pack. Nothing is awaited between reading the state and
        this, so a pack asked for twice at once is queued once."""
        self._held[request.thread] = {"state": BUILDING}
        self.queue.put_nowait(request)

    def refused(self, thread: str, refusals: list[Any], guidance: Mapping[str, Any]) -> None:
        self._end(thread, {"state": REFUSED, "refusals": refusals, "guidance": dict(guidance)})

    def failed(self, thread: str) -> None:
        self._end(thread, {"state": FAILED})

    async def keep(self, thread: str, pack: Pack) -> None:
        """Store a pack that was built, unless its run was deleted while it
        was being made."""
        part = self._folder / f"{thread}.part"
        await asyncio.to_thread(_write, part, pack.data)
        if not self.wanted(thread):
            part.unlink()
            return
        part.replace(self._file(thread))
        self._end(
            thread,
            {
                "state": READY,
                "bytes": len(pack.data),
                "name": f"{pack.name}.zip",
                "map": pack.map is not None,
                "left": [{"name": each.name, "link": each.link} for each in pack.left],
            },
        )

    def wanted(self, thread: str) -> bool:
        """Whether a pack is still waited for."""
        return self._held.get(thread, {}).get("state") == BUILDING

    def file(self, thread: str) -> Path | None:
        """The pack's file, once it is ready."""
        path = self._file(thread)
        return path if self.status(thread)["state"] == READY and path.is_file() else None

    def forget(self, thread: str) -> None:
        """Delete a run's pack, with its run (ADR 0039)."""
        self._held.pop(thread, None)
        self._file(thread).unlink(missing_ok=True)

    def threads(self) -> set[str]:
        """Every run with a file here, those of an earlier process included."""
        return {path.stem for path in self._folder.glob("*.zip")}

    def _end(self, thread: str, state: dict[str, Any]) -> None:
        if self.wanted(thread):
            self._held[thread] = state

    def _file(self, thread: str) -> Path:
        return self._folder / f"{thread}.zip"


def _write(path: Path, data: bytes) -> None:
    path.touch(mode=0o600)
    path.write_bytes(data)
