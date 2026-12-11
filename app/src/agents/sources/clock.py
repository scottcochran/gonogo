"""clock.py: the time, and waiting, as things a caller can hand in.

Every module that asks a source needs the current time, and some must wait.
A test cannot wait an hour for a rate limit, and must not depend on the day
it runs. So nothing here reads the clock or sleeps on its own account: each
takes a clock and a sleep, and these are the real ones.

Every time in the app is UTC (app/schemas/README.md). A document writes one
to the second, with Z: one spelling for each instant.
"""

import datetime
from collections.abc import Awaitable, Callable

type Clock = Callable[[], datetime.datetime]
type Sleep = Callable[[float], Awaitable[None]]


def utc_now() -> datetime.datetime:
    """The current time, in UTC."""
    return datetime.datetime.now(datetime.UTC)


def stamp(moment: datetime.datetime) -> str:
    """A time as a document writes it: UTC, to the second, with Z.

    A time with no zone is refused. Guessing its zone would move it by hours.
    """
    if moment.tzinfo is None:
        raise ValueError(f"{moment!r} has no zone")
    return moment.astimezone(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
