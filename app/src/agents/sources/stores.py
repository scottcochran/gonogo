"""stores.py: where raw responses and cached results are kept (ADR 0022).

Two stores, each a small contract with one implementation that lives in
memory.

  Evidence   Raw responses are kept as evidence. Each is stored under
             <source id>/<SHA-256 of the body>, with an extension for its
             type, and each finding points to it (ADR 0019). The same body
             is stored once. A dispute about a mapping is settled against
             what the source sent.

  Cache      Results are cached for each cloud. The key is the source's id
             and the request in a canonical form. What is kept is the
             response, with the time it was first retrieved: a cached result
             keeps that time, so its age is always its true age.

The stores a deployed app uses arrive with the things they are kept in: the
evidence bucket of each cloud with the storage of phase 10, the cache table
with Postgres in phase 5 (ADR 0010). They will meet these contracts, and the
code that asks sources will not change.

The cache key leaves out nothing of the request and nothing else: the same
question asked twice is one key, and no two questions share one. A request
carries no key and no header that differs between runs, so none is in it.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from agents.sources.client import Response


@dataclass(frozen=True, slots=True)
class Evidence:
    """Where one raw response is kept, and its hash."""

    sha256: str
    location: str


class EvidenceStore(Protocol):
    async def put(self, source: str, body: bytes, extension: str) -> Evidence:
        """Keep a raw response, and say where it is."""
        ...


class Cache(Protocol):
    async def get(self, key: str) -> Response | None: ...

    async def put(self, key: str, response: Response) -> None: ...

    async def drop(self, key: str) -> None: ...


def cache_key(source: str, address: str, parameters: Mapping[str, str]) -> str:
    """The source's id and the request, in one canonical form."""
    return json.dumps([source, address, sorted(parameters.items())], separators=(",", ":"), ensure_ascii=True)


class MemoryEvidence:
    """Evidence kept in memory, for tests and for a workstation.

    `base` is the store it stands in for, such as s3://gonogo-evidence-aws,
    so the locations it gives have the shape a finding requires.
    """

    def __init__(self, base: str) -> None:
        self._base = base.rstrip("/")
        self.kept: dict[str, bytes] = {}

    async def put(self, source: str, body: bytes, extension: str) -> Evidence:
        digest = hashlib.sha256(body).hexdigest()
        location = f"{self._base}/{source}/{digest}.{extension}"
        self.kept[location] = body
        return Evidence(sha256=digest, location=location)


class MemoryCache:
    """A cache kept in memory, for tests and for a workstation."""

    def __init__(self) -> None:
        self._kept: dict[str, Response] = {}

    async def get(self, key: str) -> Response | None:
        return self._kept.get(key)

    async def put(self, key: str, response: Response) -> None:
        self._kept[key] = response

    async def drop(self, key: str) -> None:
        self._kept.pop(key, None)
