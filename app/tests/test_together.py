"""test_together.py: the requests of one answer run at the same time, and
the answer is whole or it is nothing to go on (ADR 0022)."""

import asyncio

import pytest

from agents.sources.adapters.common import together
from agents.sources.reached import NotReached
from support import run


async def after(turns: int, value: str) -> str:
    for _ in range(turns):
        await asyncio.sleep(0)
    return value


def test_what_each_gave_is_returned_in_the_order_asked() -> None:
    assert run(together([after(5, "first"), after(0, "second")], 5)) == ["first", "second"]


def test_the_first_that_fails_stops_the_rest_and_is_raised_as_itself() -> None:
    stopped = []

    async def fails() -> str:
        raise NotReached("the service said no")

    async def waits() -> str:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            stopped.append("the other")
            raise
        return "never"

    with pytest.raises(NotReached, match="the service said no"):
        run(together([waits(), fails()], 5))
    assert stopped == ["the other"]


def test_running_out_of_time_is_not_reached() -> None:
    async def waits() -> str:
        await asyncio.Event().wait()
        return "never"

    with pytest.raises(NotReached, match="not whole in the time"):
        run(together([after(0, "quick"), waits()], 0.01))
