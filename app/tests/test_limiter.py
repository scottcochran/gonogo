"""test_limiter.py: requests are spaced below the stated limit, and a source
that keeps failing is left alone for a while (ADR 0022)."""

import pytest

from agents.sources.limiter import Breaker, Limiter, gap_seconds
from agents.sources.manners import Manners
from agents.sources.registry import Limits, Rate
from support import FakeTime, run


def stated(requests: int, seconds: int) -> Limits:
    return Limits(rate=Rate(requests=requests, seconds=seconds, page="https://alerts.example/limits"))


@pytest.mark.parametrize(
    ("limits", "gap"),
    [
        pytest.param(stated(200, 300), 3.0, id="200 in 5 minutes, halved, is one every 3 seconds"),
        pytest.param(stated(10, 1), 0.2, id="10 a second, halved, is 5 a second"),
        pytest.param(stated(1000, 3600), 7.2, id="1,000 an hour, halved"),
        pytest.param(Limits(rate=None), 1.0, id="no stated limit is not no limit"),
        pytest.param(None, 1.0, id="no limits at all"),
    ],
)
def test_the_gap_is_set_below_the_stated_limit(limits: Limits | None, gap: float) -> None:
    assert gap_seconds(limits, Manners()) == pytest.approx(gap)


def test_a_smaller_share_is_a_longer_gap() -> None:
    assert gap_seconds(stated(200, 300), Manners(share=0.25)) == pytest.approx(6.0)


def test_requests_are_spaced_by_the_gap() -> None:
    time = FakeTime()
    limiter = Limiter(3.0, time.clock, time.sleep)

    async def three() -> None:
        for _ in range(3):
            await limiter.wait()

    run(three())
    assert time.slept == [3.0, 3.0]


def test_a_request_after_the_gap_has_passed_does_not_wait() -> None:
    time = FakeTime()
    limiter = Limiter(3.0, time.clock, time.sleep)
    run(limiter.wait())
    time.pass_(seconds=3)
    run(limiter.wait())
    time.pass_(seconds=1)
    run(limiter.wait())
    assert time.slept == [2.0]


def test_the_breaker_opens_after_failures_in_a_row() -> None:
    time = FakeTime()
    breaker = Breaker(Manners(failures_to_open=3, open_seconds=300), time.clock)
    breaker.failed()
    breaker.failed()
    assert not breaker.open()
    breaker.failed()
    assert breaker.open()


def test_the_breaker_closes_when_its_period_ends() -> None:
    time = FakeTime()
    breaker = Breaker(Manners(failures_to_open=1, open_seconds=300), time.clock)
    breaker.failed()
    time.pass_(seconds=299)
    assert breaker.open()
    time.pass_(seconds=1)
    assert not breaker.open()


def test_one_success_starts_the_count_again() -> None:
    time = FakeTime()
    breaker = Breaker(Manners(failures_to_open=3, open_seconds=300), time.clock)
    breaker.failed()
    breaker.failed()
    breaker.succeeded()
    breaker.failed()
    breaker.failed()
    assert not breaker.open()


def test_a_failure_after_the_period_opens_it_again_at_once() -> None:
    """The count is not forgotten when the period ends: one more failure is
    enough. Only a success clears it."""
    time = FakeTime()
    breaker = Breaker(Manners(failures_to_open=2, open_seconds=300), time.clock)
    breaker.failed()
    breaker.failed()
    time.pass_(seconds=300)
    assert not breaker.open()
    breaker.failed()
    assert breaker.open()
