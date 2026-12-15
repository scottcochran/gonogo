"""test_policy.py: the app asks policy, and fails closed (ADR 0026).

Most tests ask the pinned OPA, started on this machine with the built
bundle and policy/system, as a pod's sidecar would be. Every golden case in
policy/testdata is asked again through the client: a question the input
schema accepts must get the decision the case expects, and one it refuses is
not sent. The failures of OPA that cannot be made to happen on demand are
played by a transport.
"""

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from jsonschema import Draft202012Validator

from agents.policy import client
from agents.policy.client import POINTS, BadQuestion, Decision, NotReady, Policy, Unavailable
from agents.policy.local import LocalOPA
from support import Built, RunningOPA, run

CLASSIFY = {"role": "classify"}


def golden_cases(repository: Path) -> Iterator[tuple[str, Path]]:
    """Each golden case, with the decision point it belongs to."""
    root = repository / "policy" / "testdata" / "fixtures"
    for point, path in POINTS.items():
        for case in sorted((root / path).iterdir()):
            if (case / "data.json").is_file():
                yield point, case / "data.json"


def ask(address: str, schemas: Path, point: str, question: Any) -> Decision:
    async def work() -> Decision:
        async with Policy(address, schemas) as policy:
            return await policy.decide(point, question)

    return run(work())


def check(address: str, schemas: Path, digest: str) -> None:
    async def work() -> None:
        async with Policy(address, schemas) as policy:
            await policy.check(digest)

    run(work())


def answered_by(
    handler: Callable[[httpx.Request], httpx.Response], schemas: Path, point: str, question: Any
) -> Decision:
    """Ask through a transport that answers with handler, not OPA."""

    async def work() -> Decision:
        async with Policy("http://127.0.0.1:1", schemas, transport=httpx.MockTransport(handler)) as policy:
            return await policy.decide(point, question)

    return run(work())


def test_the_points_are_the_vocabularys(repository: Path) -> None:
    vocabulary = yaml.safe_load((repository / "policy/bundle/gonogo/vocabulary/data.yaml").read_text(encoding="utf-8"))
    assert list(POINTS) == vocabulary["decision_points"]


def test_the_contract_is_the_bundles(repository: Path) -> None:
    contract = yaml.safe_load((repository / "policy/bundle/gonogo/contract/data.yaml").read_text(encoding="utf-8"))
    assert contract["version"] == client.CONTRACT


def test_every_golden_case_is_answered_through_the_client(
    opa: RunningOPA, decision_schemas: Path, repository: Path
) -> None:
    asked = refused = 0
    for point, path in golden_cases(repository):
        case = json.loads(path.read_text(encoding="utf-8"))
        schema = json.loads((decision_schemas / POINTS[point] / "input.json").read_text(encoding="utf-8"))
        if Draft202012Validator(schema).is_valid(case["input"]):
            decision = ask(opa.address, decision_schemas, point, case["input"])
            assert decision.result == case["decision"], path
            assert decision.point == point
            assert decision.id
            asked += 1
        else:
            with pytest.raises(BadQuestion, match="does not match its schema"):
                ask(opa.address, decision_schemas, point, case["input"])
            refused += 1
    # Every point has cases, and some of each kind were tried.
    assert asked > 50
    assert refused > 5


def test_each_decision_has_its_own_id(opa: RunningOPA, decision_schemas: Path) -> None:
    first = ask(opa.address, decision_schemas, "prompt", CLASSIFY)
    second = ask(opa.address, decision_schemas, "prompt", CLASSIFY)
    assert first.result == second.result
    assert first.id != second.id


def test_the_log_holds_no_input(opa: RunningOPA, decision_schemas: Path) -> None:
    marker = "a-place-no-log-may-hold"
    question = {"now": "2026-07-01T12:00:00Z", "stage": "request", "counts": {}, "request": {"text": marker}}
    with pytest.raises(BadQuestion):
        # Not sent: the schema refuses it, so nothing reaches the log.
        ask(opa.address, decision_schemas, "admission", question | {"unknown": marker})
    decision = ask(opa.address, decision_schemas, "prompt", CLASSIFY)
    entries = [json.loads(line) for line in opa.log.read_text(encoding="utf-8").splitlines() if line.startswith("{")]
    mine = [entry for entry in entries if entry.get("decision_id") == decision.id]
    assert len(mine) == 1
    assert mine[0]["erased"] == ["/input"]
    assert "input" not in mine[0]
    assert mine[0]["bundles"]
    assert marker not in opa.log.read_text(encoding="utf-8")


def test_the_digest_and_contract_are_checked(
    opa: RunningOPA, decision_schemas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    check(opa.address, decision_schemas, opa.digest)
    with pytest.raises(NotReady, match="serves the policy"):
        check(opa.address, decision_schemas, "sha256:" + "0" * 64)
    monkeypatch.setattr(client, "CONTRACT", client.CONTRACT + 1)
    with pytest.raises(NotReady, match="contract version"):
        check(opa.address, decision_schemas, opa.digest)


def test_the_retention_period_is_read_from_policy(opa: RunningOPA, decision_schemas: Path, repository: Path) -> None:
    limits = yaml.safe_load((repository / "policy/bundle/gonogo/limits/data.yaml").read_text(encoding="utf-8"))

    async def work() -> int:
        async with Policy(opa.address, decision_schemas) as policy:
            return await policy.retention()

    assert run(work()) == limits["retention"]["days"]


@pytest.mark.parametrize("answer", [0, -1, 7.5, "7", True, None])
def test_a_retention_period_that_is_not_whole_days_is_refused(decision_schemas: Path, answer: Any) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"result": answer, "decision_id": "d"})

    async def work() -> int:
        async with Policy("http://127.0.0.1:1", decision_schemas, transport=httpx.MockTransport(handler)) as policy:
            return await policy.retention()

    with pytest.raises(Unavailable, match="retention period"):
        run(work())


def test_nothing_can_change_the_policy(opa: RunningOPA) -> None:
    assert httpx.put(f"{opa.address}/v1/policies/x", content=b"package x").status_code == 401
    assert httpx.put(f"{opa.address}/v1/data/gonogo/limits", json={}).status_code == 401
    assert httpx.get(f"{opa.address}/v1/data/gonogo").status_code == 401
    assert httpx.post(f"{opa.address}/v1/data/system/log", json={}).status_code == 401


def test_a_stopped_policy_gives_no_decision(
    start_opa: Callable[[Path], LocalOPA], built_policy: Built, decision_schemas: Path, tmp_path: Path
) -> None:
    server = start_opa(tmp_path / "log")
    try:
        assert ask(server.address, decision_schemas, "prompt", CLASSIFY).result["ok"] is True
    finally:
        server.stop()
    with pytest.raises(Unavailable, match="not reached"):
        ask(server.address, decision_schemas, "prompt", CLASSIFY)
    with pytest.raises(NotReady):
        check(server.address, decision_schemas, built_policy.digest)


def test_an_unknown_point_or_a_bad_question_is_not_sent(decision_schemas: Path) -> None:
    def never(request: httpx.Request) -> httpx.Response:
        raise AssertionError("sent")

    with pytest.raises(BadQuestion, match="not a decision point"):
        answered_by(never, decision_schemas, "sources", CLASSIFY)
    with pytest.raises(BadQuestion, match=r"\$ \(required\)"):
        answered_by(never, decision_schemas, "prompt", {})
    with pytest.raises(BadQuestion, match=r"\$.role \(enum\)"):
        answered_by(never, decision_schemas, "prompt", {"role": "oracle"})


def reply(status: int = 200, body: Any = None, raw: bytes | None = None) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/data/gonogo/prompt/decision"
        assert json.loads(request.content) == {"input": CLASSIFY}
        if raw is not None:
            return httpx.Response(status, content=raw)
        return httpx.Response(status, json=body)

    return handler


GOOD = {"ok": True, "rules": ["prompt.assembled"], "parts": ["system", "roles.classify"], "prompt": "Classify."}


@pytest.mark.parametrize(
    ("handler", "message"),
    [
        (reply(500, {"code": "internal_error"}), "answered 500"),
        (reply(raw=b"<html>"), "not JSON"),
        (reply(body={"decision_id": "d1"}), "no result"),
        (reply(body=["d1"]), "no result"),
        (reply(body={"result": GOOD}), "no decision id"),
        (reply(body={"result": GOOD, "decision_id": ""}), "no decision id"),
        (reply(body={"result": "yes", "decision_id": "d1"}), "not a document"),
        (reply(body={"result": {"ok": True}, "decision_id": "d1"}), "outside its schema"),
    ],
)
def test_an_answer_that_is_not_one_fails_closed(
    handler: Callable[[httpx.Request], httpx.Response], message: str, decision_schemas: Path
) -> None:
    with pytest.raises(Unavailable, match=message):
        answered_by(handler, decision_schemas, "prompt", CLASSIFY)


def test_a_whole_answer_is_a_decision(decision_schemas: Path) -> None:
    decision = answered_by(reply(body={"result": GOOD, "decision_id": "d1"}), decision_schemas, "prompt", CLASSIFY)
    assert decision == Decision(point="prompt", id="d1", result=GOOD)


def test_a_slow_policy_gives_no_decision(decision_schemas: Path) -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(Unavailable, match="in time"):
        answered_by(slow, decision_schemas, "prompt", CLASSIFY)


def test_a_failure_names_no_value(decision_schemas: Path) -> None:
    def never(request: httpx.Request) -> httpx.Response:
        raise AssertionError("sent")

    private = "Lake Vermilion, 3 June"
    with pytest.raises(BadQuestion) as raised:
        answered_by(never, decision_schemas, "prompt", {"role": "classify", "profile": private})
    assert private not in str(raised.value)
