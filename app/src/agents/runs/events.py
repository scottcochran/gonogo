"""events.py: a run's events, as CloudEvents (ADR 0008, 0009, 0039).

Every event is checked against the schema of its type before it is
published. An event that does not match is a fault in the app, and is
raised, never sent.

An event says that a run started, that a stage finished, that the run
stopped to ask, and how it ended: the stage, the time, the tokens, the
verdict class, the profile, the policy digest and the ids of the sources
asked. Nothing a user wrote, and nothing that says where they will be. The
schemas leave no room for it: every string in them is a fixed name or a
pattern, and scripts/check.sh holds them to that.
"""

import datetime
from collections.abc import Callable, Mapping
from typing import Any

from agents.graph.build import uuid7
from agents.graph.services import Documents
from agents.sources.clock import stamp

# Each event type, and the schema it must match.
STARTED = "agent.run.started.v1"
STEP = "agent.step.completed.v1"
INTERRUPTED = "agent.run.interrupted.v1"
COMPLETED = "agent.run.completed.v1"
FAILED = "agent.run.failed.v1"
SCHEMAS = {
    STARTED: "urn:gonogo:schema:run-started:v1",
    STEP: "urn:gonogo:schema:step-completed:v1",
    INTERRUPTED: "urn:gonogo:schema:run-interrupted:v1",
    COMPLETED: "urn:gonogo:schema:run-completed:v1",
    FAILED: "urn:gonogo:schema:run-failed:v1",
}
# The events after which a run does nothing until it is asked again.
PAUSING = frozenset({INTERRUPTED, COMPLETED, FAILED})


class Unsendable(Exception):  # noqa: N818 - says what the event is
    """An event does not match its schema: a fault in the app."""


def step(node: str) -> str:
    """A graph node's name as an event names the stage: admit_request is
    admit-request."""
    return node.replace("_", "-")


class Events:
    """Makes the events of one role in one cloud."""

    def __init__(self, documents: Documents, cloud: str, role: str, clock: Callable[[], datetime.datetime]) -> None:
        self._documents = documents
        self._source = f"gonogo/{cloud}/{role}"
        self._clock = clock

    def make(self, kind: str, thread: str, data: Mapping[str, Any]) -> dict[str, Any]:
        """An event of this type about this thread, checked."""
        event = {
            "specversion": "1.0",
            "id": uuid7(),
            "source": self._source,
            "type": kind,
            "time": stamp(self._clock()),
            "subject": thread,
            "datacontenttype": "application/json",
            "data": dict(data),
        }
        faults = self._documents.faults(SCHEMAS[kind], event)
        if faults:
            raise Unsendable(f"{kind} does not match its schema: {'; '.join(faults)}")
        return event
