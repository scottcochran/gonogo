"""answer.py: what a model step gives back, and the ways it fails (ADR 0018).

A model step gives one answer in its role's shape, or it fails. There is no
second reading of an answer that is short of the shape, and no repair:
a refusal, an answer cut short and an answer that does not match the role's
schema are each a failure of the step (ADR 0028). The graph decides what a
failed step means for the run.

The tokens a step spent are counted from the usage the model reports, on a
failure as well as on an answer: admission limits the tokens of a run, and a
refused request is not free (ADR 0034).

A failure's message names the role and what went wrong, never the text: the
text holds the user's request, which never goes into a log (ADR 0039).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol


class ModelFailure(Exception):  # noqa: N818 - named as ADR 0028 names the outcome
    """The step has no answer. `tokens` is what it spent all the same."""

    def __init__(self, role: str, message: str, tokens: int = 0) -> None:
        super().__init__(f"{role}: {message}")
        self.role = role
        self.tokens = tokens


class Refused(ModelFailure):
    """The model declined, and so did any model it fell back to."""


class CutShort(ModelFailure):
    """The answer stopped before it was whole: it reached max_tokens or the
    context window."""


class Malformed(ModelFailure):
    """The answer is not in the role's shape, or says something the shape
    cannot rule out and code can, such as a label that was not asked about."""


class Unreached(ModelFailure):
    """The model was not reached, or its platform answered with an error,
    after the SDK's own retries."""


@dataclass(frozen=True, slots=True)
class Answer:
    """One role's answer: the model that gave it, the output in the role's
    shape, and the tokens it spent.

    `model` is the model that served the answer. With a refusal fallback it
    is not the one asked for, and the briefing's provenance names this one.
    """

    role: str
    model: str
    output: Mapping[str, Any]
    tokens: int


class Model(Protocol):
    """What every model step is asked through: Claude, or the fake in tests."""

    async def answer(self, role: str, system: str, content: str) -> Answer:
        """Ask one role. `system` is the role's prompt from policy and
        `content` the material for the step, marked as data. Raises a
        ModelFailure when there is no answer."""
        ...
