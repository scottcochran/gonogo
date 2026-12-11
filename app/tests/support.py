"""support.py: what several test files share, and no test of its own.

FakeTime    a clock a test sets, and a sleep that moves it. Nothing waits.
run         run one coroutine to its end.
transport   a transport that answers every request with one function.
access      a way of asking, for tests that need no registry.
Checker     checks a document against one of the app's schemas.
"""

import asyncio
import datetime
import json
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

import httpx
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from agents.sources.registry import Access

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


def access(*hosts: str, key: str | None = None) -> Access:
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
