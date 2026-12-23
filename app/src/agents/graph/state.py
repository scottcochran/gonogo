"""state.py: what a run carries from stage to stage (ADR 0018).

Everything here is JSON: a checkpoint holds it, and a run resumes from it in
another process (ADR 0010). The envelope is not kept, only the plan and the
margins it is built from: building it again gives the same envelope.

A list several stages add to has a reducer that joins them. The specialists
run in parallel and each adds its sources' reports. The facility sources
are asked beside them.
"""

import operator
from typing import Annotated, Any, NotRequired, TypedDict


class Signals(TypedDict):
    """What code and the classifier found in the request (admission's input)."""

    phrase_matched: bool
    labels: dict[str, float]
    suggested: list[dict[str, str]]


class State(TypedDict):
    # Given at the start.
    thread: str
    request: str
    counts: dict[str, Any]
    # Set as the run goes.
    started: NotRequired[str]
    signals: NotRequired[Signals]
    draft: NotRequired[dict[str, Any]]
    plan: NotRequired[dict[str, Any]]
    problem: NotRequired[str]
    admitted: NotRequired[dict[str, Any]]
    # What the router says of the plan's ways, and the second way out (ways.py).
    routed: NotRequired[dict[str, Any]]
    place: NotRequired[dict[str, Any]]
    deadline: NotRequired[str]
    asked: NotRequired[dict[str, Any]]
    reports: Annotated[list[dict[str, Any]], operator.add]
    # What each facility source listed near the destination (ADR 0050).
    listed: Annotated[list[dict[str, Any]], operator.add]
    sufficiency: NotRequired[dict[str, Any]]
    emergency_facts: NotRequired[dict[str, Any]]
    emergency: NotRequired[dict[str, Any]]
    verdict: NotRequired[dict[str, Any]]
    triggers: NotRequired[list[dict[str, str]]]
    summary: NotRequired[dict[str, Any]]
    regenerations: NotRequired[int]
    release: NotRequired[dict[str, Any]]
    # How the run ended, and what it made.
    ended: NotRequired[dict[str, Any]]
    briefing: NotRequired[dict[str, Any]]
    # Provenance, and what the run spent.
    decisions: Annotated[list[dict[str, str]], operator.add]
    models: Annotated[list[dict[str, str]], operator.add]
    tokens: Annotated[int, operator.add]


def start(thread: str, request: str, counts: dict[str, Any]) -> State:
    """The state a run starts from."""
    return State(
        thread=thread, request=request, counts=counts, reports=[], listed=[], decisions=[], models=[], tokens=0
    )
