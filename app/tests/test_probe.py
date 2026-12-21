"""test_probe.py: the table that says which sources answer (ADR 0022).

The probe itself asks the live sources and is run by hand. Here a transport
stands in for them.
"""

import datetime
from pathlib import Path

import httpx
import pytest
import yaml

from agents.envelope import build
from agents.probe import (
    BLOCKED,
    MARGINS,
    NO_ACCESS,
    NO_KEY,
    NOT_REACHED,
    PLACES,
    REACHED,
    Line,
    failed,
    line,
    plan_at,
    probe,
    table,
    where,
)
from agents.sources.answer import Answer, not_reached
from agents.sources.facilities import Listed, not_listed
from agents.sources.outlines import Outlines
from agents.sources.recorder import NotingClient
from agents.sources.registry import Registry
from support import run

NOW = datetime.datetime(2026, 12, 21, 12, 0, 0, tzinfo=datetime.UTC)


def asked(registry: Registry, outlines: Outlines, repository: Path, transport: httpx.MockTransport) -> list[Line]:
    numbers = yaml.safe_load((repository / "policy/bundle/gonogo/baselines/data.yaml").read_text(encoding="utf-8"))

    async def work() -> list[Line]:
        async with NotingClient("a-test@gonogo.invalid", transport=transport) as client:
            lines, zones = await probe(registry, outlines, numbers, client, NOW)
        assert zones == 0
        return lines

    return run(work())


def test_every_source_with_access_covers_a_place(registry: Registry, outlines: Outlines) -> None:
    envelopes = {place: build(plan_at(place, NOW), MARGINS) for place in PLACES}
    for source in registry.asked():
        assert where(source, envelopes, outlines) is not None, source.id


def test_each_source_has_one_row_and_a_refusal_is_blocked(
    registry: Registry, outlines: Outlines, repository: Path
) -> None:
    lines = asked(registry, outlines, repository, httpx.MockTransport(lambda _: httpx.Response(403)))
    assert [one.source for one in lines] == [source.id for source in registry.asked()]
    states = {one.source: one.state for one in lines}
    assert {name for name, state in states.items() if state == NO_ACCESS} == {
        source.id for source in registry.without_access()
    }
    keyed = {source.id for source in registry.asked() if source.access and source.access.key}
    assert {name for name, state in states.items() if state == NO_KEY} == keyed
    rest = set(states) - keyed - {source.id for source in registry.without_access()}
    assert {states[name] for name in rest} == {BLOCKED}


@pytest.mark.parametrize(
    ("answer", "row"),
    [
        (not_reached("s", "Blocked: a.example answered 403"), Line("s", BLOCKED, "a.example answered 403")),
        (not_listed("s", "Blocked: a.example answered 451"), Line("s", BLOCKED, "a.example answered 451")),
        (not_reached("s", "NotReached: waiting for a key: A_KEY"), Line("s", NO_KEY, "A_KEY")),
        (not_reached("s", "NotReached: a.example answered 500"), Line("s", NOT_REACHED, "a.example answered 500")),
        (not_reached("s", "NotUnderstood: no list"), Line("s", NOT_REACHED, "no list")),
        (Listed("s", True, NOW, ({}, {}), None), Line("s", REACHED, "2 places")),
        (Answer("s", True, NOW, (), True, (), None), Line("s", REACHED, "nothing to report")),
        (Answer("s", True, NOW, ({},), False, (), None), Line("s", REACHED, "1 finding")),
        (
            Answer("s", True, NOW, (), False, (), None, left_out=({}, {})),
            Line("s", REACHED, "0 findings, 2 records left out"),
        ),
    ],
)
def test_an_answer_is_a_row(answer: Answer | Listed, row: Line) -> None:
    assert line(answer.source, answer) == row


def test_the_table_counts_each_state_and_fails_for_a_source_that_did_not_answer() -> None:
    good = [Line("a", REACHED, "nothing to report"), Line("b", NO_KEY, "B_KEY"), Line("c", NO_ACCESS, "none")]
    assert not failed(good)
    assert failed([*good, Line("d", BLOCKED, "answered 403")])
    assert failed([*good, Line("d", NOT_REACHED, "no answer")])
    told = table(good, 2, 7)
    assert "| `b` | waiting for a key | B_KEY |" in told
    assert "3 sources: 1 reached, 0 blocked, 1 waiting for a key, 0 not reached, 1 no access." in told
    assert "Another 7 are link-only" in told
    assert "fetched: 2." in told
