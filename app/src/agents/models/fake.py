"""fake.py: a Model that answers from recorded role outputs (ADR 0040).

Every test that needs a model step uses it. No test calls a model: a model
does not give the same answer twice, and a test must.

Each role has a queue of recorded outputs, answered in order. A recorded
output is checked against the role's schema as a real answer is, so a
recording that drifts from the schema fails as a malformed answer would. A
failure can be recorded too, such as a refusal, and is raised in its turn.

The tokens an answer spent are counted from its length, so a run's count is
the same every time it is replayed.
"""

import copy
import json
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from agents.models.answer import Answer, ModelFailure
from agents.models.roles import Shapes

# The name the fake gives as the model that answered.
FAKE_MODEL = "fake-model"


@dataclass(frozen=True, slots=True)
class Call:
    """One question the fake was asked."""

    role: str
    system: str
    content: str


class FakeModel:
    """Answers each role from its recordings, in order."""

    def __init__(self, shapes: Shapes, recordings: Mapping[str, Sequence[Mapping[str, Any] | ModelFailure]]) -> None:
        self._shapes = shapes
        self._queues = {role: deque(items) for role, items in recordings.items()}
        self.calls: list[Call] = []

    @property
    def left(self) -> dict[str, int]:
        """How many recordings each role has not yet answered with."""
        return {role: len(queue) for role, queue in self._queues.items()}

    async def answer(self, role: str, system: str, content: str) -> Answer:
        self.calls.append(Call(role=role, system=system, content=content))
        queue = self._queues.get(role)
        if not queue:
            raise LookupError(f"no recorded answer is left for {role}")
        recorded = queue.popleft()
        if isinstance(recorded, ModelFailure):
            raise recorded
        output = copy.deepcopy(dict(recorded))
        spent = (len(system) + len(content) + len(json.dumps(output, sort_keys=True))) // 4
        try:
            self._shapes.check(role, output)
        except ModelFailure as error:
            error.tokens = spent
            raise
        return Answer(role=role, model=FAKE_MODEL, output=output, tokens=spent)
