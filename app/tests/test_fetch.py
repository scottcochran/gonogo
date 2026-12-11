"""test_fetch.py: one response for a source, fetched as a good client
(ADR 0022): cached, spaced, bounded, kept as evidence, and counted as a
success only once it has been read.

The source is the committed entry for the USGS earthquakes: results count for
one hour, and its owner states no limit. Each test answers from a function.
"""

import asyncio
import dataclasses
import datetime
import hashlib
from collections.abc import Awaitable, Callable, Coroutine

import httpx
import pytest

from agents.sources.client import Client
from agents.sources.fetch import Fetched, Fetcher
from agents.sources.manners import Manners
from agents.sources.reached import NotReached, NotUnderstood
from agents.sources.registry import Registry, Source
from agents.sources.stores import MemoryCache, MemoryEvidence
from support import START, FakeTime, run

ADDRESS = "https://earthquake.usgs.gov/fdsnws/event/1/query"


@pytest.fixture
def source(registry: Registry) -> Source:
    source = registry["us-usgs-earthquakes"]
    assert source.max_age_hours == 1
    return source


class Server:
    """A source that answers with its body while it is up, and keeps count."""

    def __init__(self, body: bytes = b"one") -> None:
        self.body = body
        self.up = True
        self.asked = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked += 1
        if not self.up:
            return httpx.Response(404)
        return httpx.Response(200, content=self.body, headers={"content-type": "application/json"})


def body_and_time(fetched: Fetched) -> tuple[bytes, datetime.datetime]:
    return fetched.response.body, fetched.response.fetched


def unreadable(fetched: Fetched) -> bytes:
    raise NotUnderstood("the body is not what the entry says")


def play(
    work: Callable[[Fetcher, MemoryEvidence], Awaitable[None]],
    server: Callable[[httpx.Request], httpx.Response]
    | Callable[[httpx.Request], Coroutine[None, None, httpx.Response]],
    time: FakeTime,
    manners: Manners | None = None,
) -> None:
    """Run one test's steps against one fetcher, in one event loop."""

    async def whole() -> None:
        transport = httpx.MockTransport(server)
        async with Client(
            "ops@gonogo.example", transport=transport, manners=manners, clock=time.clock, sleep=time.sleep
        ) as client:
            evidence = MemoryEvidence("s3://gonogo-evidence-test")
            fetcher = Fetcher(client, MemoryCache(), evidence, manners=manners, clock=time.clock, sleep=time.sleep)
            await work(fetcher, evidence)

    run(whole())


# The cache.


def test_a_fresh_result_is_not_asked_for_again_and_keeps_its_first_time(source: Source) -> None:
    server, time = Server(), FakeTime()

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        first = await fetcher.fetch(source, ADDRESS, {"a": "1"}, "json", body_and_time)
        time.pass_(minutes=60)
        again = await fetcher.fetch(source, ADDRESS, {"a": "1"}, "json", body_and_time)
        assert first == again == (b"one", START)

    play(work, server, time)
    assert server.asked == 1


def test_a_result_past_its_maximum_age_is_asked_for_again(source: Source) -> None:
    server, time = Server(), FakeTime()

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        await fetcher.fetch(source, ADDRESS, {"a": "1"}, "json", body_and_time)
        time.pass_(minutes=60, seconds=1)
        server.body = b"two"
        again = await fetcher.fetch(source, ADDRESS, {"a": "1"}, "json", body_and_time)
        assert again == (b"two", START + datetime.timedelta(minutes=60, seconds=1))

    play(work, server, time)
    assert server.asked == 2


def test_another_question_is_another_result(source: Source) -> None:
    server, time = Server(), FakeTime()

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        await fetcher.fetch(source, ADDRESS, {"a": "1"}, "json", body_and_time)
        await fetcher.fetch(source, ADDRESS, {"a": "2"}, "json", body_and_time)

    play(work, server, time)
    assert server.asked == 2


def test_when_the_source_is_down_an_older_result_is_returned_with_its_true_age(source: Source) -> None:
    """Policy marks it stale (ADR 0029). It is never given a new time."""
    server, time = Server(), FakeTime()

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        await fetcher.fetch(source, ADDRESS, {"a": "1"}, "json", body_and_time)
        time.pass_(hours=5)
        server.up = False
        stale = await fetcher.fetch(source, ADDRESS, {"a": "1"}, "json", body_and_time)
        assert stale == (b"one", START)

    play(work, server, time)
    assert server.asked == 2


def test_when_the_source_is_down_and_nothing_is_kept_it_is_not_reached(source: Source) -> None:
    server, time = Server(), FakeTime()
    server.up = False

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        with pytest.raises(NotReached, match=r"earthquake\.usgs\.gov answered 404"):
            await fetcher.fetch(source, ADDRESS, {"a": "1"}, "json", body_and_time)

    play(work, server, time)


# Evidence.


def test_the_body_is_kept_as_evidence_and_the_reader_is_told_where(source: Source) -> None:
    server, time = Server(b'{"features": []}'), FakeTime()
    digest = hashlib.sha256(server.body).hexdigest()
    location = f"s3://gonogo-evidence-test/us-usgs-earthquakes/{digest}.json"

    async def work(fetcher: Fetcher, evidence: MemoryEvidence) -> None:
        seen = await fetcher.fetch(source, ADDRESS, {}, "json", lambda fetched: fetched.evidence)
        assert (seen.sha256, seen.location) == (digest, location)
        assert evidence.kept == {location: server.body}

    play(work, server, time)


# Reading is part of reaching.


def test_a_response_that_cannot_be_read_is_not_kept(source: Source) -> None:
    """The next run asks again. A cached copy would be misread for an hour."""
    server, time = Server(), FakeTime()

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        with pytest.raises(NotUnderstood):
            await fetcher.fetch(source, ADDRESS, {}, "json", unreadable)
        assert await fetcher.fetch(source, ADDRESS, {}, "json", body_and_time) == (b"one", time.now)

    play(work, server, time)
    assert server.asked == 2


def test_a_kept_result_that_can_no_longer_be_read_is_dropped(source: Source) -> None:
    server, time = Server(), FakeTime()

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        await fetcher.fetch(source, ADDRESS, {}, "json", body_and_time)
        with pytest.raises(NotUnderstood):
            await fetcher.fetch(source, ADDRESS, {}, "json", unreadable)
        await fetcher.fetch(source, ADDRESS, {}, "json", body_and_time)

    play(work, server, time)
    assert server.asked == 2


# The breaker.


def test_a_source_that_keeps_failing_is_not_called_for_a_while(source: Source) -> None:
    server, time = Server(), FakeTime()
    server.up = False

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        for _try in range(3):
            with pytest.raises(NotReached, match="answered 404"):
                await fetcher.fetch(source, ADDRESS, {}, "json", body_and_time)
        assert server.asked == 3
        with pytest.raises(NotReached, match="not called: it has failed repeatedly"):
            await fetcher.fetch(source, ADDRESS, {}, "json", body_and_time)
        assert server.asked == 3

        time.pass_(seconds=300)
        server.up = True
        assert (await fetcher.fetch(source, ADDRESS, {}, "json", body_and_time))[0] == b"one"
        assert server.asked == 4

    play(work, server, time)


def test_answers_that_cannot_be_read_count_as_failures(source: Source) -> None:
    """The client saw three good responses. The source still did not answer."""
    server, time = Server(), FakeTime()

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        for _try in range(3):
            with pytest.raises(NotUnderstood):
                await fetcher.fetch(source, ADDRESS, {}, "json", unreadable)
        with pytest.raises(NotReached, match="not called: it has failed repeatedly"):
            await fetcher.fetch(source, ADDRESS, {}, "json", body_and_time)

    play(work, server, time)
    assert server.asked == 3


def test_one_source_failing_does_not_stop_another(source: Source, registry: Registry) -> None:
    other = dataclasses.replace(registry["us-usgs-earthquake-history"])
    time = FakeTime()
    asked: list[str] = []

    def server(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["who"])
        return httpx.Response(404 if request.url.params["who"] == "down" else 200, content=b"one")

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        for _try in range(4):
            with pytest.raises(NotReached):
                await fetcher.fetch(source, ADDRESS, {"who": "down"}, "json", body_and_time)
        assert (await fetcher.fetch(other, ADDRESS, {"who": "up"}, "json", body_and_time))[0] == b"one"

    play(work, server, time)
    assert asked == ["down", "down", "down", "up"]


# The limiter and the budget.


def test_requests_to_one_source_are_spaced(source: Source) -> None:
    """Its owner states no limit, so the gap is the one for such a source."""
    server, time = Server(), FakeTime()

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        for number in range(3):
            await fetcher.fetch(source, ADDRESS, {"n": str(number)}, "json", body_and_time)

    play(work, server, time)
    assert time.slept == [1.0, 1.0]


def test_a_source_that_takes_longer_than_its_budget_is_not_reached(source: Source) -> None:
    time = FakeTime()

    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, content=b"too late")

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        with pytest.raises(NotReached, match=r"no answer within 0\.05 seconds"):
            await fetcher.fetch(source, ADDRESS, {}, "json", body_and_time)

    play(work, slow, time, Manners(budget_seconds=0.05))


def test_a_source_whose_entry_does_not_say_how_it_is_asked_is_not_reached(source: Source) -> None:
    server, time = Server(), FakeTime()
    nowhere = dataclasses.replace(source, access=None)

    async def work(fetcher: Fetcher, _: MemoryEvidence) -> None:
        with pytest.raises(NotReached, match="does not say how the source is asked"):
            await fetcher.fetch(nowhere, ADDRESS, {}, "json", body_and_time)

    play(work, server, time)
    assert server.asked == 0
