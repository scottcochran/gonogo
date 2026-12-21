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

A source that needs a key is sent it, in the header or the parameter its
entry names. Without the key the source is not asked, and not reached. The
key is put on a request here, as it is sent, and goes nowhere else:

  - It is in no parameter the caller sees. So it is not in the key of the
    cache, in a recording, or in an answer.
  - It goes only to the host that was asked. A redirect to another listed
    host is followed without it.
  - It is in no message and no log. The HTTP library logs each address it
    asks, and a key sent as a parameter is in the address, so that log is
    turned off below a warning.
  - A response that repeats it is refused. Responses are kept as evidence.

The client does not wait for a rate limit or count failures. The fetcher
does, around it (fetch.py).
"""

import asyncio
import datetime
import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from types import TracebackType
from typing import Self

import httpx

from agents.sources.clock import Clock, Sleep, utc_now
from agents.sources.manners import Manners
from agents.sources.reached import Blocked, NotReached
from agents.sources.registry import Access, KeyName

CONTACT = "SOURCES_CONTACT"

# At INFO the library writes the whole address of every request, and a key sent
# as a parameter is in it.
logging.getLogger("httpx").setLevel(logging.WARNING)

_REDIRECT = frozenset({301, 302, 303, 307, 308})
_TRY_AGAIN = frozenset({429, 500, 502, 503, 504})
_REFUSED = frozenset({401, 403, 451})
_KEY_REFUSED = frozenset({401, 403})


@dataclass(frozen=True, slots=True)
class Response:
    """A whole answer, as it arrived: the body byte for byte, what the source
    said it was, and when this cloud retrieved it."""

    body: bytes
    content_type: str
    fetched: datetime.datetime


class Client:
    """Sends requests to sources. Use it as `async with Client(...) as client`.

    `keys` holds the sources' keys under the names their entries give.
    `transport` is for tests: they answer from a recording, never the network.
    """

    def __init__(
        self,
        contact: str,
        *,
        keys: Mapping[str, str] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        manners: Manners | None = None,
        clock: Clock = utc_now,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        if not contact.strip() or any(not character.isprintable() for character in contact):
            raise ValueError(f"nothing is sent to a source without a contact address: set {CONTACT}")
        self._keys = {} if keys is None else keys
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
        """A client whose contact is read from SOURCES_CONTACT, and the
        sources' keys from the names their entries give."""
        values = os.environ if environment is None else environment
        return cls(values.get(CONTACT, ""), keys=values)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        await self._http.aclose()

    def key_for(self, access: Access) -> str | None:
        """The key a source is sent, or None for one that needs none. Raises
        NotReached for a source whose key is not here."""
        if access.key is None:
            return None
        value = self._keys.get(access.key.name, "").strip()
        if not value:
            raise NotReached(f"waiting for a key: {access.key.name}")
        if not value.isascii() or not value.isprintable() or " " in value:
            raise NotReached(f"{access.key.name} does not hold a key")
        return value

    async def get(self, access: Access, address: str, parameters: Mapping[str, str]) -> Response:
        """Ask one address of a source. Raises NotReached, with the reason,
        unless a whole answer arrives with status 200."""
        key = self.key_for(access)
        url = httpx.URL(address, params=dict(parameters))
        asked = url.host
        for _ in range(self._manners.redirects + 1):
            if url.scheme != "https":
                raise NotReached(f"{url.scheme} is not https")
            if url.host not in access.hosts:
                raise NotReached(f"{url.host} is not a host the entry lists")
            sent, extra = _with_key(url, access.key, key) if url.host == asked else (url, {})
            status, headers, body = await self._send(_plain_commas(sent), extra)
            if status in _REDIRECT:
                location = headers.get("location")
                if not location:
                    raise NotReached(f"{url.host} redirected to nowhere")
                url = url.join(location)
                continue
            if status in _KEY_REFUSED and access.key is not None:
                raise NotReached(f"{url.host} answered {status}: it may not accept {access.key.name}")
            if status in _REFUSED:
                raise Blocked(f"{url.host} answered {status}")
            if status != 200:
                raise NotReached(f"{url.host} answered {status}")
            if key is not None and key.encode() in body:
                raise NotReached(f"{url.host} repeated {access.key.name if access.key else 'a key'} in its answer")
            return Response(body=body, content_type=headers.get("content-type", ""), fetched=self._clock())
        raise NotReached(f"more than {self._manners.redirects} redirects")

    async def _send(self, url: httpx.URL, extra: Mapping[str, str]) -> tuple[int, httpx.Headers, bytes]:
        """One request, sent again while it fails and tries are left."""
        tries = self._manners.retries + 1
        for attempt in range(1, tries + 1):
            try:
                status, headers, body = await self._once(url, extra)
            except httpx.TransportError as error:
                if attempt == tries:
                    raise NotReached(f"{url.host} did not answer: {type(error).__name__}") from error
            else:
                if status not in _TRY_AGAIN or attempt == tries:
                    return status, headers, body
            await self._sleep(self._manners.retry_wait_seconds * attempt)
        raise AssertionError("the loop returns or raises on its last try")

    async def _once(self, url: httpx.URL, extra: Mapping[str, str]) -> tuple[int, httpx.Headers, bytes]:
        async with self._http.stream("GET", url, headers=dict(extra)) as response:
            chunks: list[bytes] = []
            size = 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > self._manners.max_bytes:
                    raise NotReached(f"{url.host} sent more than {self._manners.max_bytes} bytes")
                chunks.append(chunk)
            return response.status_code, response.headers, b"".join(chunks)


def _plain_commas(url: httpx.URL) -> httpx.URL:
    """The address with each comma in its query written as a comma. The
    library writes %2C, which means the same, and not to every source: on
    2026-12-17 the Park Service, asked about two parks with %2C between them,
    answered for the first alone and said nothing of the second."""
    return url.copy_with(query=url.query.replace(b"%2C", b","))


def _with_key(url: httpx.URL, name: KeyName | None, key: str | None) -> tuple[httpx.URL, dict[str, str]]:
    """The address and the headers of a request, with the key where the
    entry says it goes."""
    if name is None or key is None:
        return url, {}
    if name.parameter is not None:
        return url.copy_set_param(name.parameter, key), {}
    if name.header is None:
        raise ValueError(f"{name.name} is sent in a header or a parameter; the registry loader sees to that")
    return url, {name.header: key}
