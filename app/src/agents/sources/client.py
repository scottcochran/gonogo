"""client.py: the one place a request to a source is sent (ADR 0022).

Every adapter asks through this client, so the rules of a good client are
kept once:

  - Nothing is sent without a contact. Each request names the project and an
    address a source's owner can write to. The address is read from the
    environment, as SOURCES_CONTACT, and is never in the repository.
  - A request goes only to a host the entry lists, over https. A redirect to
    a listed host is followed, a few times. A redirect to any other host is
    not, and the source is not reached.
  - A request has a time limit. One that fails for want of an answer, or is
    answered "try later" or with a server's error, is sent again a bounded
    number of times.
  - A response has a size limit. One cut off there is not an answer.

The client says whether an answer arrived. It does not read it: whether the
body is what the entry says, and what it reports, is the adapter's to say.
"Reached" needs both (ADR 0022, reached.py).

A source that needs a key is not asked yet. How a key is sent differs by
source, and arrives with the first source that has one.

The client does not wait for a rate limit or count failures. The fetcher
does, around it (fetch.py).
"""

import asyncio
import datetime
import os
from collections.abc import Mapping
from dataclasses import dataclass
from types import TracebackType
from typing import Self

import httpx

from agents.sources.clock import Clock, Sleep, utc_now
from agents.sources.manners import Manners
from agents.sources.reached import NotReached
from agents.sources.registry import Access

CONTACT = "SOURCES_CONTACT"

_REDIRECT = frozenset({301, 302, 303, 307, 308})
_TRY_AGAIN = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True, slots=True)
class Response:
    """A whole answer, as it arrived: the body byte for byte, what the source
    said it was, and when this cloud retrieved it."""

    body: bytes
    content_type: str
    fetched: datetime.datetime


class Client:
    """Sends requests to sources. Use it as `async with Client(...) as client`.

    `transport` is for tests: they answer from a recording, never the network.
    """

    def __init__(
        self,
        contact: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        manners: Manners | None = None,
        clock: Clock = utc_now,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        if not contact.strip() or any(not character.isprintable() for character in contact):
            raise ValueError(f"nothing is sent to a source without a contact address: set {CONTACT}")
        self._manners = manners or Manners()
        self._clock = clock
        self._sleep = sleep
        self._http = httpx.AsyncClient(
            transport=transport,
            follow_redirects=False,
            timeout=httpx.Timeout(self._manners.timeout_seconds),
            headers={"User-Agent": f"gonogo ({contact.strip()})"},
        )

    @classmethod
    def from_environment(cls, environment: Mapping[str, str] | None = None) -> Self:
        """A client whose contact is read from SOURCES_CONTACT."""
        values = os.environ if environment is None else environment
        return cls(values.get(CONTACT, ""))

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        await self._http.aclose()

    async def get(self, access: Access, address: str, parameters: Mapping[str, str]) -> Response:
        """Ask one address of a source. Raises NotReached, with the reason,
        unless a whole answer arrives with status 200."""
        if access.key is not None:
            raise NotReached(f"waiting for a key: {access.key}")
        url = httpx.URL(address, params=dict(parameters))
        for _ in range(self._manners.redirects + 1):
            if url.scheme != "https":
                raise NotReached(f"{url.scheme} is not https")
            if url.host not in access.hosts:
                raise NotReached(f"{url.host} is not a host the entry lists")
            status, headers, body = await self._send(url)
            if status in _REDIRECT:
                location = headers.get("location")
                if not location:
                    raise NotReached(f"{url.host} redirected to nowhere")
                url = url.join(location)
                continue
            if status != 200:
                raise NotReached(f"{url.host} answered {status}")
            return Response(body=body, content_type=headers.get("content-type", ""), fetched=self._clock())
        raise NotReached(f"more than {self._manners.redirects} redirects")

    async def _send(self, url: httpx.URL) -> tuple[int, httpx.Headers, bytes]:
        """One request, sent again while it fails and tries are left."""
        tries = self._manners.retries + 1
        for attempt in range(1, tries + 1):
            try:
                status, headers, body = await self._once(url)
            except httpx.TransportError as error:
                if attempt == tries:
                    raise NotReached(f"{url.host} did not answer: {type(error).__name__}") from error
            else:
                if status not in _TRY_AGAIN or attempt == tries:
                    return status, headers, body
            await self._sleep(self._manners.retry_wait_seconds * attempt)
        raise AssertionError("the loop returns or raises on its last try")

    async def _once(self, url: httpx.URL) -> tuple[int, httpx.Headers, bytes]:
        async with self._http.stream("GET", url) as response:
            chunks: list[bytes] = []
            size = 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > self._manners.max_bytes:
                    raise NotReached(f"{url.host} sent more than {self._manners.max_bytes} bytes")
                chunks.append(chunk)
            return response.status_code, response.headers, b"".join(chunks)
