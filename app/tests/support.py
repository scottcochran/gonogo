"""support.py: what several test files share, and no test of its own.

FakeTime    a clock a test sets, and a sleep that moves it. Nothing waits.
run         run one coroutine to its end.
transport   a transport that answers every request with one function.
access      a way of asking, for tests that need no registry.
Checker     checks a document against one of the app's schemas.
ask         ask one source through its adapter, with a transport for a source.
box         a rectangle as the polygon an envelope would be.
Built       the built policy bundle and its digest.
RunningOPA  an OPA the tests started: its address, what it serves, its log.

LOCAL_ADDRESSES  the servers the tests started, which they may connect to.
"""

import asyncio
import datetime
import json
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from agents.sources.adapters.choose import adapter_for
from agents.sources.answer import Answer
from agents.sources.client import Client
from agents.sources.fetch import Fetcher
from agents.sources.manners import Manners
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.registry import Access, KeyName, Source
from agents.sources.stores import MemoryCache, MemoryEvidence

# The loopback addresses of the servers the tests started: OPA, and what
# stands in for the router. Only these may be connected to (conftest.py).
LOCAL_ADDRESSES: set[tuple[str, int]] = set()

START = datetime.datetime(2026, 12, 11, 12, 0, 0, tzinfo=datetime.UTC)


class FakeTime:
    """The time, as a test sets it. Sleeping moves it, and is noted."""

    def __init__(self, now: datetime.datetime = START) -> None:
        self.now = now
        self.slept: list[float] = []

    def clock(self) -> datetime.datetime:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += datetime.timedelta(seconds=seconds)

    def pass_(self, **amount: float) -> None:
        self.now += datetime.timedelta(**amount)


def run[T](work: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(work)


def transport(answer: Callable[[httpx.Request], httpx.Response]) -> httpx.MockTransport:
    return httpx.MockTransport(answer)


def box(west: float, south: float, east: float, north: float) -> dict[str, Any]:
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return {"type": "Polygon", "coordinates": [ring]}


# A key for every source that needs one. None is a real key.
KEYS = {"AIRNOW_API_KEY": "not-a-key-air", "NPS_API_KEY": "not-a-key-parks"}

WEEK = Window(
    start=datetime.datetime(2026, 12, 4, tzinfo=datetime.UTC), end=datetime.datetime(2026, 12, 11, tzinfo=datetime.UTC)
)


def ask(
    source: Source,
    answers: httpx.AsyncBaseTransport,
    envelope: dict[str, Any],
    window: Window = WEEK,
    *,
    manners: Manners | None = None,
    time: FakeTime | None = None,
    outlines: Outlines | None = None,
) -> Answer:
    """Ask one source about an envelope, through the adapter its entry
    names, with new stores and a clock that starts at START."""
    time = time or FakeTime()

    async def work() -> Answer:
        async with Client(
            "ops@gonogo.example", keys=KEYS, transport=answers, manners=manners, clock=time.clock, sleep=time.sleep
        ) as client:
            fetcher = Fetcher(
                client,
                MemoryCache(),
                MemoryEvidence("s3://gonogo-evidence-test"),
                manners=manners,
                clock=time.clock,
                sleep=time.sleep,
            )
            return await adapter_for(source, fetcher, outlines).ask(source, envelope, window)

    return run(work())


def access(*hosts: str, key: KeyName | None = None) -> Access:
    """A way of asking a source on these hosts."""
    listed = hosts or ("api.alerts.example",)
    return Access(
        adapter="geojson",
        addresses=(f"https://{listed[0]}/alerts",),
        hosts=tuple(listed),
        area="none",
        key=key,
        query=None,
    )


class Checker:
    """Checks documents against the app's schemas, which refer to each other
    by identifier. Nothing is fetched."""

    def __init__(self, repository: Path) -> None:
        schemas = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((repository / "app" / "schemas").glob("*/*.schema.json"))
        ]
        self._registry: Registry[Any] = Registry().with_resources(
            (schema["$id"], Resource.from_contents(schema)) for schema in schemas
        )

    def problems(self, reference: str, document: Any) -> list[str]:
        """What is wrong with a document, against the schema a reference
        names, such as urn:gonogo:schema:finding:v1#/$defs/candidate."""
        validator = Draft202012Validator({"$ref": reference}, registry=self._registry)
        return [
            f"/{'/'.join(map(str, error.absolute_path))}: {error.message}" for error in validator.iter_errors(document)
        ]


@dataclass(frozen=True, slots=True)
class Built:
    """The built policy bundle and its digest."""

    bundle: Path
    digest: str


@dataclass(frozen=True, slots=True)
class RunningOPA:
    """An OPA the tests started: its address, what it serves, and its log."""

    address: str
    digest: str
    log: Path
