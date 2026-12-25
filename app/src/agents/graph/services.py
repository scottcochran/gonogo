"""services.py: what the stages are given, and what they never keep in the
state (ADR 0018, 0044, 0045).

The state is JSON, checkpointed after every step. Policy, the model, the
sources and the clock are not: they belong to the process, and a resumed run
is handed this process's. LangGraph passes them to each stage as the run's
context.

Sources are asked through one Asker, the facility sources (ADR 0050) and the
records of the past (ADR 0051) too. In the clouds it asks the sources live.
On one machine it answers from the recordings, unless the switch of ADR 0045
is set:

| SOURCES_LIVE | SOURCES_CONTACT | Sources answer from                        |
| ------------ | --------------- | ------------------------------------------ |
| unset        | any             | The recordings. A request no recording     |
|              |                 | answers is a source not reached            |
| 1            | set             | The sources themselves, through the client |
| 1            | unset           | Refused at start                           |

A source no adapter reads yet is not reached, with that reason. It is
never left out: policy must see that it was wanted and did not answer
(ADR 0044).
"""

import asyncio
import datetime
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry as SchemaRegistry
from referencing import Resource

from agents.models.answer import Model
from agents.policy.client import Policy
from agents.routes.client import Router
from agents.sources import facilities, history
from agents.sources.adapters.choose import adapter_for
from agents.sources.answer import Answer, not_reached
from agents.sources.client import CONTACT, Client
from agents.sources.clock import Sleep, utc_now
from agents.sources.facilities import Listed, not_listed
from agents.sources.fetch import Fetcher
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.recorder import Recording, load_all
from agents.sources.registry import Registry, Source
from agents.sources.stores import MemoryCache, MemoryEvidence

# The contact a client is built with when it answers from recordings only.
# Its transport never reaches the network, so it is sent nowhere.
RECORDINGS_ONLY = "recordings-only@gonogo.invalid"

# Where evidence is said to be kept on one machine. Nothing is written there.
LOCAL_EVIDENCE = "memory://gonogo-evidence-local"

CLOUDS = ("aws", "gcp", "azure", "local")


class Asker(Protocol):
    """Asks one source about the envelope and the window, one source of the
    past for what happened there in other years, counted by policy's numbers,
    or one facility source for the places of each kind in that kind's area."""

    async def ask(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer: ...

    async def past(
        self, source: Source, envelope: Mapping[str, Any], window: Window, numbers: Mapping[str, Any]
    ) -> Answer: ...

    async def places(self, source: Source, areas: Mapping[str, Mapping[str, Any]]) -> Listed: ...


class Adapters:
    """Asks through each source's adapter and one fetcher (ADR 0022)."""

    def __init__(self, fetcher: Fetcher, outlines: Outlines) -> None:
        self._fetcher = fetcher
        self._outlines = outlines

    async def ask(self, source: Source, envelope: Mapping[str, Any], window: Window) -> Answer:
        if source.mapping is None or source.access is None:
            return not_reached(source.id, "no adapter reads this source yet")
        return await adapter_for(source, self._fetcher, self._outlines).ask(source, envelope, window)

    async def past(
        self, source: Source, envelope: Mapping[str, Any], window: Window, numbers: Mapping[str, Any]
    ) -> Answer:
        return await history.ask(self._fetcher, source, envelope, window, numbers, self._outlines)

    async def places(self, source: Source, areas: Mapping[str, Mapping[str, Any]]) -> Listed:
        if source.listing is None or source.access is None:
            return not_listed(source.id, "nothing reads this list yet")
        return await facilities.ask(self._fetcher, source, areas)


@dataclass(frozen=True, slots=True)
class About:
    """What a briefing's provenance says about the run (ADR 0020)."""

    cloud: str
    version: str
    digest: str
    contract: int

    def __post_init__(self) -> None:
        if self.cloud not in CLOUDS:
            raise ValueError(f"{self.cloud!r} is not where a run can be: {', '.join(CLOUDS)}")


class Documents:
    """Checks a document against one of the app's schemas, by reference,
    such as urn:gonogo:schema:plan:v1#/$defs/confirmed."""

    def __init__(self, schemas: Path) -> None:
        resources = []
        for path in sorted(schemas.rglob("*.schema.json")):
            document = json.loads(path.read_text(encoding="utf-8"))
            resources.append((document["$id"], Resource.from_contents(document)))
        self._registry: SchemaRegistry[Any] = SchemaRegistry().with_resources(resources)
        self._validators: dict[str, Draft202012Validator] = {}

    def faults(self, reference: str, document: Any) -> list[str]:
        """Where the document departs from the schema, by place and rule
        only: a document may hold the user's plan."""
        if reference not in self._validators:
            self._validators[reference] = Draft202012Validator(
                {"$ref": reference}, registry=self._registry, format_checker=FormatChecker()
            )
        errors = self._validators[reference].iter_errors(document)
        return sorted(f"{error.json_path} ({error.validator})" for error in errors)


@dataclass(slots=True)
class Services:
    """Everything a stage is handed. One per process."""

    policy: Policy
    model: Model
    asker: Asker
    registry: Registry
    outlines: Outlines
    documents: Documents
    about: About
    clock: Callable[[], datetime.datetime] = utc_now
    # None where no router runs: ways are then drawn by hand (ADR 0024).
    router: Router | None = None


def sources_client(environment: Mapping[str, str], recordings: Path) -> Client:
    """The client the sources are asked through, by the switch of ADR 0045."""
    if environment.get("SOURCES_LIVE") == "1":
        if not environment.get(CONTACT, "").strip():
            raise ValueError(f"SOURCES_LIVE=1 asks the live sources, and needs {CONTACT} to say who asks")
        return Client.from_environment(environment)
    return Client(RECORDINGS_ONLY, transport=from_recordings(load_all(recordings)))


def fetcher(client: Client, clock: Callable[[], datetime.datetime] = utc_now, sleep: Sleep = asyncio.sleep) -> Fetcher:
    """A fetcher with its cache and evidence in memory, as on one machine.
    A test whose clock stands still gives a sleep that does not wait."""
    return Fetcher(client, MemoryCache(), MemoryEvidence(LOCAL_EVIDENCE), clock=clock, sleep=sleep)


def from_recordings(recordings: tuple[Recording, ...]) -> httpx.MockTransport:
    """A transport that answers from recordings. A request none answers is a
    connection that failed: the source is not reached, as a source that does
    not answer is (ADR 0044)."""
    held = {(recording.address, tuple(sorted(recording.parameters.items()))): recording for recording in recordings}

    def answer(request: httpx.Request) -> httpx.Response:
        asked = (str(request.url.copy_with(query=None)), tuple(sorted(request.url.params.multi_items())))
        recording = held.get(asked)
        if recording is None:
            raise httpx.ConnectError("no recording answers this request", request=request)
        return httpx.Response(
            recording.status, content=recording.body, headers={"content-type": recording.content_type}
        )

    return httpx.MockTransport(answer)
