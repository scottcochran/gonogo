"""retention.py: runs are deleted when they are older than the retention
period (ADR 0039, 0046).

A run's age is the age of its id: the cloud, then a UUID version 7, whose
first 48 bits are the time it was made in milliseconds (RFC 9562). The
period is policy data, read from OPA at start. A sweep lists the runs the
checkpointer holds and deletes each one that is too old, as a deletion by
the holder of its token does: its checkpoints, its events, its download pack,
its token and its counts. It runs at start and then every hour.

In the clouds a job in each cluster does the same over Postgres and the
download bucket; on one machine this is it, so that what the web app says
about how long a briefing is kept is true here as well.

A sweep names no run in what it writes: a count is enough (ADR 0039).
"""

import asyncio
import datetime
import sys
import uuid
from collections.abc import Callable

from agents.runs.api import Runs

EVERY_SECONDS = 3600


def made(thread: str) -> datetime.datetime | None:
    """When a run was made, from its id, or None for an id that is not a
    cloud and a UUID version 7."""
    _, _, rest = thread.partition("-")
    try:
        value = uuid.UUID(rest)
    except ValueError:
        return None
    if value.version != 7:
        return None
    milliseconds = value.int >> 80
    return datetime.datetime.fromtimestamp(milliseconds / 1000, tz=datetime.UTC)


async def threads(runs: Runs) -> set[str]:
    """Every run the checkpointer holds, or that has a download pack."""
    found = runs.packs.threads()
    checkpointer = runs.app.checkpointer
    if checkpointer is None or isinstance(checkpointer, bool):
        return found
    async for saved in checkpointer.alist(None):
        thread = saved.config.get("configurable", {}).get("thread_id")
        if isinstance(thread, str):
            found.add(thread)
    return found


async def sweep(runs: Runs, days: int, now: datetime.datetime) -> int:
    """Delete every run made more than `days` before `now`. Returns how many.
    A run whose id gives no time is left alone: it was not made here."""
    oldest = now - datetime.timedelta(days=days)
    deleted = 0
    for thread in sorted(await threads(runs)):
        when = made(thread)
        if when is not None and when < oldest:
            await runs.delete(thread)
            deleted += 1
    return deleted


async def keep_sweeping(
    runs: Runs,
    days: int,
    clock: Callable[[], datetime.datetime],
    every: float = EVERY_SECONDS,
) -> None:
    """Sweep now, then every `every` seconds, until cancelled. A sweep that
    fails says so and the next one tries again."""
    while True:
        try:
            deleted = await sweep(runs, days, clock())
            if deleted:
                sys.stderr.write(f"retention: deleted {deleted} run(s) older than {days} days\n")
        # A failed sweep must not stop the next.
        except Exception as error:
            sys.stderr.write(f"retention: the sweep failed: {type(error).__name__}\n")
        await asyncio.sleep(every)
