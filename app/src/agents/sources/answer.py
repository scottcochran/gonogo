"""answer.py: what an adapter returns for one source (ADR 0022).

Every result carries the facts that policy turns into a status (ADR 0029):
whether the source was reached, when the result was retrieved, and whether
it reported findings or positively reported none. Policy names the status;
the adapter only reports.

Three things an answer keeps apart, because policy treats each differently:

  reached, with findings      the source said something
  reached, with nothing       the source said there is nothing. Only a
                              response that says so counts
  not reached                 the source said nothing at all. This is never
                              read as "nothing found"

The findings are not yet placed: each is a candidate (the finding schema),
with everything except where it stands against the plan. Whether the source
covers the envelope is not here either. Both are worked out from the
envelope, by code that is the same for every source (ADR 0017, 0021).

`unknown` lists each level the entry's tables could not give. Such a level
is Unknown in its finding, and here it is counted (ADR 0022).

`left_out` holds the records the entry says can tell nothing about a risk,
such as a river gauge with no flood stage (ADR 0048). They are no findings.
Each is kept here as its area and its times, so that the ones in the
envelope can be counted and shown. An answer that holds only such records does not say
that there is nothing.

`rejected` holds why each finding a model read from a source's words was
turned away (ADR 0023). They are counted for the source, and hold no text.
"""

import datetime
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Answer:
    source: str
    reached: bool
    # When this cloud retrieved the answer. A cached answer keeps its first time.
    fetched: datetime.datetime | None
    findings: tuple[Mapping[str, Any], ...]
    # True only when the response itself says there is nothing.
    nothing: bool
    unknown: tuple[str, ...]
    # Why the source was not reached, for the log and the briefing's ledger.
    problem: str | None
    # How many records were about somewhere else. Only a source that is not
    # asked about an area, and so answers with everything, has any.
    set_aside: int = 0
    # The area and the times of each record that is not a finding (ADR 0048).
    left_out: tuple[Mapping[str, Any], ...] = ()
    # Why each finding read from its words was rejected (extraction.py).
    rejected: tuple[str, ...] = ()


def not_reached(source: str, problem: str) -> Answer:
    return Answer(source=source, reached=False, fetched=None, findings=(), nothing=False, unknown=(), problem=problem)
