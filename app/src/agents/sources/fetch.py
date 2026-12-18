"""fetch.py: fetch one response for a source, as a good client (ADR 0022).

An adapter knows a protocol: which requests an answer needs, and how to read
them. It should not also know how to be polite. Every request an adapter
makes goes through the fetcher, which does, in this order:

  1. Looks in the cache. A result no older than the entry's maximum age is
     used, and the source is not called.
  2. Asks the breaker. A source that has failed repeatedly is not called for
     a period.
  3. Waits for the limiter, then asks through the client, all inside the
     source's time budget.
  4. Keeps the body as evidence, and says where.
  5. Hands the response to the adapter's reader, and returns what it reads.
  6. Keeps the response in the cache, with the time it was retrieved.

The reader is part of the fetch because "reached" means the answer arrived
and was understood (reached.py). A body the adapter cannot read is a failure
of the source like any other: the breaker counts it, and the response is not
kept in the cache, so the next run asks again. A response is cached only
once it has been read.

When the source cannot be reached and an older result is in the cache, that
result is read instead, with its true age. Policy marks it stale: it can
still support a negative verdict, and never a positive one (ADR 0029). How
long past its maximum age a result is kept is an open question of the ADR;
here it is kept until it is replaced.

Fetch on demand: nothing here runs on a schedule. A source is called when a
run needs it.

One fetcher serves a process. It holds one limiter and one breaker for each
source.
"""

import asyncio
import datetime
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from agents.sources.client import Client, Response
from agents.sources.clock import Clock, Sleep, utc_now
from agents.sources.limiter import Breaker, Limiter, gap_seconds
from agents.sources.manners import Manners
from agents.sources.reached import NotReached
from agents.sources.registry import Source
from agents.sources.stores import Cache, Evidence, EvidenceStore, cache_key


@dataclass(frozen=True, slots=True)
class Fetched:
    """One response, and where its body is kept as evidence."""

    response: Response
    evidence: Evidence


class Fetcher:
    def __init__(
        self,
        client: Client,
        cache: Cache,
        evidence: EvidenceStore,
        *,
        manners: Manners | None = None,
        clock: Clock = utc_now,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._client = client
        self._cache = cache
        self._evidence = evidence
        self._manners = manners or Manners()
        self._clock = clock
        self._sleep = sleep
        self._limiters: dict[str, Limiter] = {}
        self._breakers: dict[str, Breaker] = {}

    @property
    def manners(self) -> Manners:
        """The numbers this fetcher keeps to, for an adapter that asks more
        than once for one answer."""
        return self._manners

    @property
    def clock(self) -> Clock:
        return self._clock

    def _breaker(self, source: Source) -> Breaker:
        return self._breakers.setdefault(source.id, Breaker(self._manners, self._clock))

    def _limiter(self, source: Source) -> Limiter:
        if source.id not in self._limiters:
            gap = gap_seconds(source.limits, self._manners)
            self._limiters[source.id] = Limiter(gap, self._clock, self._sleep)
        return self._limiters[source.id]

    async def fetch[T](
        self,
        source: Source,
        address: str,
        parameters: Mapping[str, str],
        extension: str,
        read: Callable[[Fetched], T],
    ) -> T:
        """Fetch one response for a source and return what `read` makes of it.

        `read` raises NotReached, or one of its kinds, if it cannot read the
        response. Raises NotReached if no response can be had, from the
        source or from the cache, or if the one that was had cannot be read.
        """
        key = cache_key(source.id, address, parameters)
        cached = await self._cache.get(key)
        fresh = datetime.timedelta(hours=source.max_age_hours)
        asked = False
        if cached is not None and self._clock() - cached.fetched <= fresh:
            response = cached
        else:
            try:
                response = await self._ask(source, address, parameters)
                asked = True
            except NotReached:
                if cached is None:
                    raise
                response = cached
        evidence = await self._evidence.put(source.id, response.body, extension)
        try:
            result = read(Fetched(response=response, evidence=evidence))
        except NotReached:
            await self._cache.drop(key)
            self._breaker(source).failed()
            raise
        if asked:
            self._breaker(source).succeeded()
            await self._cache.put(key, response)
        return result

    async def _ask(self, source: Source, address: str, parameters: Mapping[str, str]) -> Response:
        if source.access is None:
            raise NotReached("the entry does not say how the source is asked")
        # Before the breaker: a key that is not here is not the source failing.
        self._client.key_for(source.access)
        breaker = self._breaker(source)
        if breaker.open():
            raise NotReached("not called: it has failed repeatedly")
        try:
            async with asyncio.timeout(self._manners.budget_seconds):
                await self._limiter(source).wait()
                return await self._client.get(source.access, address, parameters)
        except TimeoutError as error:
            breaker.failed()
            raise NotReached(f"no answer within {self._manners.budget_seconds:g} seconds") from error
        except NotReached:
            breaker.failed()
            raise
