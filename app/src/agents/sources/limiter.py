"""limiter.py: how often a source is asked, and when to stop asking it.

Two parts of being a good client (ADR 0022), kept for each source in each
process:

  Limiter   One rate limiter per source, set below the source's stated
            limit. It spaces requests evenly: a limit of 200 requests in 300
            seconds, of which the app allows itself half, is one request
            every 3 seconds. A source whose owner states no limit is asked no
            more often than a fixed gap allows. No stated limit does not mean
            no limit.

  Breaker   After repeated failures a source is not called for a period. A
            source that is down is not helped by more requests, and a run
            should not wait on it. One success closes the breaker again.

Each cloud leaves through one address (ADR 0007), and a limit is often
counted for an address. When a cloud runs more than one worker, their
limiters do not know of each other. That is to settle with the worker's
deployment (ADR 0009), and the share below leaves room until then.

Neither reads the clock or sleeps for itself: see clock.py.
"""

import asyncio
import datetime

from agents.sources.clock import Clock, Sleep
from agents.sources.manners import Manners
from agents.sources.registry import Limits


def gap_seconds(limits: Limits | None, manners: Manners) -> float:
    """The least time between two requests to a source."""
    if limits is None or limits.rate is None:
        return manners.unstated_gap_seconds
    stated = limits.rate.seconds / limits.rate.requests
    return stated / manners.share


class Limiter:
    """Spaces the requests to one source."""

    def __init__(self, gap: float, clock: Clock, sleep: Sleep) -> None:
        self._gap = datetime.timedelta(seconds=gap)
        self._clock = clock
        self._sleep = sleep
        self._next: datetime.datetime | None = None
        self._turn = asyncio.Lock()

    async def wait(self) -> None:
        """Return when the next request may be sent."""
        async with self._turn:
            now = self._clock()
            if self._next is not None and now < self._next:
                await self._sleep((self._next - now).total_seconds())
                now = self._next
            self._next = now + self._gap


class Breaker:
    """Counts one source's failures in a row, and opens after too many."""

    def __init__(self, manners: Manners, clock: Clock) -> None:
        self._limit = manners.failures_to_open
        self._period = datetime.timedelta(seconds=manners.open_seconds)
        self._clock = clock
        self._failures = 0
        self._until: datetime.datetime | None = None

    def open(self) -> bool:
        """Whether the source is not to be called now."""
        return self._until is not None and self._clock() < self._until

    def succeeded(self) -> None:
        self._failures = 0
        self._until = None

    def failed(self) -> None:
        self._failures += 1
        if self._failures >= self._limit:
            self._until = self._clock() + self._period
