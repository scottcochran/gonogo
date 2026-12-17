"""manners.py: the numbers that make the app a good client (ADR 0022).

The ADR says what a good client does: it stays below a source's stated
limit, stops calling a source that keeps failing, gives each source a time
budget, bounds its retries and limits the size of a response. It does not
give the numbers. They are here, in one place, so that a reader finds them
and a test can hand in others.

FIRST VALUES. None has met a deployed app. They decide how the app asks, and
never what an answer means.

They are in code for now, and that is not where they should stay. The app is
meant to hold no thresholds of its own (ADR 0026), and these are thresholds.
They could move to the policy bundle as data, read from OPA like every other
table: then a change to one is reviewed as policy, shows in the policy
digest, and needs no new image. The other place is the chart's values
(ADR 0013). Which one is an open decision in PLAN.md, and a new ADR when it
is made. Until then nothing but this module and the tests names a number.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Manners:
    # One request may take this long before it counts as a failure.
    timeout_seconds: float = 10.0
    # A request that fails is sent again this many times, and no more.
    retries: int = 2
    # The wait before the first retry. Each later wait is this much longer.
    retry_wait_seconds: float = 1.0
    # A redirect is followed this many times, and only to a listed host.
    redirects: int = 3
    # A response larger than this is cut off, and is not an answer.
    max_bytes: int = 8 * 1024 * 1024
    # Everything one answer needs from one source must fit in this.
    budget_seconds: float = 30.0
    # An answer in pages is read for this many pages of one address. One that
    # has more is not read to its end, and so is not an answer.
    max_pages: int = 20
    # A source asked at points is asked at this many, and no more (ADR 0047).
    # Each is two requests. They start a gap apart, below, and overlap, so the
    # last of sixteen starts with time left in the budget to be answered.
    max_points: int = 8
    # The share of a stated limit the app allows itself: "set below".
    share: float = 0.5
    # The gap between requests to a source whose owner states no limit.
    unstated_gap_seconds: float = 1.0
    # After this many failures in a row a source is not called for a while.
    failures_to_open: int = 3
    # How long that while is.
    open_seconds: float = 300.0
