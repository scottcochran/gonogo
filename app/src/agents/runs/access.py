"""access.py: who may read a run, and the counts admission is given (ADR 0034).

There are no accounts. A run belongs to whoever holds its token: random,
returned once when the run is made, and kept here only as its hash. A wrong
token and a run that does not exist get the same answer, so a token cannot
be used to learn which runs exist.

Admission keeps no state. The api counts, and hands the counts in with the
request: briefings per session and per network address in the last hour and
day, runs in progress per session, download packs per session in the last
day, and the cloud's tokens today. A network
address is kept only as a keyed hash, with a key made when the process
starts, and only for a day (ADR 0039). It never leaves this module.

In the clouds the counts are rows in Postgres. On one machine they are here,
in memory, and start again at zero with the process.
"""

import datetime
import hashlib
import hmac
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

HOUR = datetime.timedelta(hours=1)
DAY = datetime.timedelta(days=1)


def _hash(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


class Tokens:
    """Each run's token, held as its hash."""

    def __init__(self) -> None:
        self._hashes: dict[str, bytes] = {}

    def issue(self, thread: str) -> str:
        """A new token for a run. Returned once, and never kept."""
        token = secrets.token_urlsafe(32)
        self._hashes[thread] = _hash(token)
        return token

    def holds(self, thread: str, token: str | None) -> bool:
        """Whether this token is the run's."""
        held = self._hashes.get(thread)
        return held is not None and token is not None and hmac.compare_digest(held, _hash(token))

    def forget(self, thread: str) -> None:
        self._hashes.pop(thread, None)


@dataclass
class _Session:
    briefings: list[datetime.datetime] = field(default_factory=list)
    running: set[str] = field(default_factory=set)
    exports: list[datetime.datetime] = field(default_factory=list)


class Counts:
    """What admission is told about a session, an address and the cloud."""

    def __init__(self, clock: Callable[[], datetime.datetime]) -> None:
        self._clock = clock
        self._key = secrets.token_bytes(32)
        self._sessions: dict[str, _Session] = {}
        self._addresses: dict[bytes, list[datetime.datetime]] = {}
        self._tokens: dict[datetime.date, int] = {}
        self.stopped = False

    def now(self, session: str, address: str) -> dict[str, Any]:
        """The counts for a request from this session and address, before it
        is counted."""
        now = self._clock()
        self._prune(now)
        held = self._sessions.get(session, _Session())
        seen = self._addresses.get(self._address(address), [])
        return {
            "session": {
                "briefings_hour": _within(held.briefings, now, HOUR),
                "briefings_day": _within(held.briefings, now, DAY),
                "runs_in_progress": len(held.running),
            },
            "address": {"briefings_hour": _within(seen, now, HOUR), "briefings_day": _within(seen, now, DAY)},
            "cloud": {
                "tokens_today": self._tokens.get(now.date(), 0),
                "stopped": self.stopped,
                "speech_stopped": False,
            },
        }

    def started(self, session: str, address: str, thread: str) -> None:
        """Count a run the api has accepted. Admission may still refuse it;
        a refused request counts all the same, or refusal would cost nothing
        to probe."""
        now = self._clock()
        held = self._sessions.setdefault(session, _Session())
        held.briefings.append(now)
        held.running.add(thread)
        self._addresses.setdefault(self._address(address), []).append(now)

    def exports(self, session: str) -> dict[str, Any]:
        """The counts for a download pack this session asks for, before it is
        counted (ADR 0037)."""
        now = self._clock()
        self._prune(now)
        return {"session": {"exports_day": _within(self._sessions.get(session, _Session()).exports, now, DAY)}}

    def exported(self, session: str) -> datetime.datetime:
        """Count a pack when it is asked for, so two asked for at once are two.
        Returns the time it is counted under."""
        now = self._clock()
        self._sessions.setdefault(session, _Session()).exports.append(now)
        return now

    def not_exported(self, session: str, at: datetime.datetime) -> None:
        """Take a pack back out of the count: policy did not admit it. A
        refusal here costs nothing, and one that counted would move the time
        to try again further away at each try."""
        held = self._sessions.get(session)
        if held is not None and at in held.exports:
            held.exports.remove(at)

    def spent(self, tokens: int) -> None:
        """Add a run's tokens to the cloud's total for today."""
        today = self._clock().date()
        self._tokens[today] = self._tokens.get(today, 0) + tokens

    def ended(self, thread: str) -> None:
        """A run is no longer in progress."""
        for held in self._sessions.values():
            held.running.discard(thread)

    def _address(self, address: str) -> bytes:
        return hmac.new(self._key, address.encode("utf-8"), hashlib.sha256).digest()

    def _prune(self, now: datetime.datetime) -> None:
        """Forget what is more than a day old."""
        for held in self._sessions.values():
            held.briefings[:] = [at for at in held.briefings if now - at < DAY]
            held.exports[:] = [at for at in held.exports if now - at < DAY]
        for key in list(self._addresses):
            self._addresses[key] = [at for at in self._addresses[key] if now - at < DAY]
            if not self._addresses[key]:
                del self._addresses[key]
        for day in [day for day in self._tokens if day != now.date()]:
            del self._tokens[day]


def _within(times: list[datetime.datetime], now: datetime.datetime, span: datetime.timedelta) -> int:
    return sum(1 for at in times if now - at < span)
