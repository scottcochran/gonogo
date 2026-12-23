"""client.py: the one place the app asks policy for a decision (ADR 0026).

The app asks for `data.gonogo.<package>.decision` and gets one whole
document back. It never asks for single rules and combines them. Around
each question:

  - The question is checked against the point's input schema before it is
    sent, and the answer against its output schema when it arrives. Both
    schemas are closed, so a field lost or misspelt on either side is found
    here, not read as an absence (docs/policy.md).
  - Every answer carries the id OPA gave the decision. A briefing names its
    decisions by those ids (ADR 0020). OPA gives one only when its decision
    log is on, and an answer without one is not an answer.
  - Policy fails closed. OPA not reached, slow past a short limit, an answer
    with no result, or one the schema refuses: each is a failure, and there
    is no second try. The run then ends with the one verdict code sets by
    itself, `do-not-proceed` with the reason `policy-unavailable`. There is
    no fallback to a cached decision or to a model.
  - At start, the app checks that OPA serves the policy it was given: the
    digest it was told to expect, and the contract version it was built for.
    A pod that fails this does not become ready (ADR 0027). It reads the
    retention period the same way, as a value and not a decision (ADR 0046).

A failure's message names the point and the place in the schema, never a
value: a question holds the plan, which never goes into a log (ADR 0039).
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any, Self

import httpx
from jsonschema import Draft202012Validator

# The version of the decision schemas this app is written for. It must equal
# data.gonogo.contract.version in the bundle (policy/bundle/gonogo/contract).
CONTRACT = 7

# How long one decision may take. OPA answers from memory, on the same
# machine, in well under a millisecond, so a slow answer means something is
# wrong with it. First value, held in code, as the source client's are.
TIME_LIMIT_SECONDS = 2.0

# The seven decision points, by the name the vocabulary gives them
# (vocabulary.decision_points), and the path of each under data.gonogo and
# under policy/schemas/decisions.
POINTS: Mapping[str, str] = {
    "admission": "admission",
    "prompt": "prompt",
    "sources.plan": "sources/plan",
    "sources.sufficiency": "sources/sufficiency",
    "emergency": "emergency",
    "verdict": "verdict",
    "release": "release",
}


class PolicyFailure(Exception):  # noqa: N818 - named as ADR 0026 names the outcome
    """No decision was had. The run fails closed (ADR 0026)."""


class Unavailable(PolicyFailure):
    """OPA was not reached, was too slow, or did not give an answer that is
    one."""


class BadQuestion(PolicyFailure):
    """The question does not match the point's input schema. It is not sent."""


class NotReady(Exception):  # noqa: N818 - the state of a pod, as ADR 0027 names it
    """OPA serves a policy other than the one this app was given, or one
    with another contract. Nothing may be asked of it."""


@dataclass(frozen=True, slots=True)
class Decision:
    """One answer: the point asked, the id OPA gave it, and the document."""

    point: str
    id: str
    result: Mapping[str, Any]


class Policy:
    """Asks OPA for decisions. Use it as `async with Policy(...) as policy`.

    `address` is OPA's, such as http://127.0.0.1:8181. `schemas` is the
    directory of the decision schemas, policy/schemas/decisions. A test may
    hand in a transport in place of the network.
    """

    def __init__(
        self,
        address: str,
        schemas: Path,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        time_limit: float = TIME_LIMIT_SECONDS,
    ) -> None:
        self._address = address.rstrip("/")
        self._inputs = {point: _validator(schemas / path / "input.json") for point, path in POINTS.items()}
        self._outputs = {point: _validator(schemas / path / "output.json") for point, path in POINTS.items()}
        self._http = httpx.AsyncClient(transport=transport, timeout=time_limit, follow_redirects=False)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        await self._http.aclose()

    async def decide(self, point: str, question: Mapping[str, Any]) -> Decision:
        """Ask one decision point. Raises a PolicyFailure if there is no
        decision to be had."""
        if point not in POINTS:
            raise BadQuestion(f"{point!r} is not a decision point")
        faults = _faults(self._inputs[point], question)
        if faults:
            raise BadQuestion(f"the question to {point} does not match its schema: {faults}")
        identifier, result = await self._ask(f"{POINTS[point]}/decision", question, point)
        if not isinstance(result, dict):
            raise Unavailable(f"{point} answered with something that is not a document")
        faults = _faults(self._outputs[point], result)
        if faults:
            raise Unavailable(f"{point} answered outside its schema: {faults}")
        return Decision(point=point, id=identifier, result=result)

    async def check(self, digest: str) -> None:
        """Check that OPA serves the policy with this digest, at the contract
        version this app is written for. Raises NotReady if not."""
        try:
            _, served = await self._ask("build/digest", {}, "the digest")
            _, contract = await self._ask("contract/version", {}, "the contract version")
        except Unavailable as error:
            raise NotReady(str(error)) from error
        if served != digest:
            raise NotReady(f"OPA serves the policy {served!r}, not {digest!r}")
        if contract != CONTRACT:
            raise NotReady(f"OPA serves contract version {contract!r}; this app is written for {CONTRACT}")

    async def retention(self) -> int:
        """The days a run is kept after it started (ADR 0046). Raises
        Unavailable if policy holds no such whole number."""
        _, days = await self._ask("limits/retention/days", {}, "the retention period")
        if not isinstance(days, int) or isinstance(days, bool) or days < 1:
            raise Unavailable("the retention period is not a whole number of days")
        return days

    async def _ask(self, path: str, question: Mapping[str, Any], what: str) -> tuple[str, Any]:
        """POST one question and return the decision id and the result."""
        try:
            response = await self._http.post(f"{self._address}/v1/data/gonogo/{path}", json={"input": question})
        except httpx.TimeoutException as error:
            raise Unavailable(f"OPA did not answer about {what} in time") from error
        except httpx.HTTPError as error:
            raise Unavailable(f"OPA was not reached about {what}: {type(error).__name__}") from error
        if response.status_code != 200:
            raise Unavailable(f"OPA answered {response.status_code} about {what}")
        try:
            body = response.json()
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise Unavailable(f"OPA's answer about {what} is not JSON") from error
        if not isinstance(body, dict) or "result" not in body:
            raise Unavailable(f"OPA has no result for {what}")
        identifier = body.get("decision_id")
        if not isinstance(identifier, str) or not identifier:
            raise Unavailable(f"OPA gave no decision id for {what}: its decision log is off")
        return identifier, body["result"]


def _validator(path: Path) -> Draft202012Validator:
    """A checker for one decision schema. The schemas refer to nothing
    outside themselves."""
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _faults(validator: Draft202012Validator, document: Any) -> str:
    """Where a document departs from its schema, by place and rule only: the
    values may hold the plan."""
    found = sorted(f"{error.json_path} ({error.validator})" for error in validator.iter_errors(document))
    return "; ".join(found)
