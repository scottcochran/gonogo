"""test_travel_advice.py: Canada's travel advice, end to end.

One file holds the advice for every country, keyed by its code. Each country
is placed by the outline kept in sources/shapes, and the countries the
envelope does not touch are set aside. Read here from a recording.
"""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.sources import recorder
from agents.sources.answer import Answer
from agents.sources.mappers import ca_travel_advice
from agents.sources.outlines import Outlines
from agents.sources.reached import NotUnderstood
from agents.sources.registry import Registry, Source
from support import START, ask, box

IBERIA = box(-9.5, 36.5, -6.5, 40)
ATLANTIC = box(-40, 30, -39, 31)


@pytest.fixture
def advice(registry: Registry) -> Source:
    return registry["ca-travel-advice"]


@pytest.fixture(scope="module")
def whole(recordings: Path) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((recordings / "ca-travel-advice" / "every-country.body").read_bytes())
    return body


@pytest.fixture(scope="module")
def answered(registry: Registry, recordings: Path, outlines: Outlines) -> Answer:
    return ask(registry["ca-travel-advice"], recorder.replay(recorder.load_all(recordings)), IBERIA, outlines=outlines)


def test_only_the_countries_the_envelope_touches_are_findings(answered: Answer, whole: dict[str, Any]) -> None:
    assert answered.reached
    assert not answered.nothing
    assert [finding["area"]["name"] for finding in answered.findings] == ["Portugal", "Spain"]
    assert answered.set_aside == len(whole["data"]) - 2 == 228
    assert answered.unknown == ()


def test_one_country_read_whole(answered: Answer, whole: dict[str, Any], outlines: Outlines) -> None:
    portugal = answered.findings[0]
    record = whole["data"]["PT"]
    assert portugal["area"]["geometry"] == outlines.get("PT")
    assert {key: value for key, value in portugal.items() if key not in ("area", "evidence", "id")} == {
        "source": {"id": "ca-travel-advice", "tier": 2},
        "kind": "advisory",
        "domain": "advisories",
        "category": "Safety",
        "severity": {0: "Minor", 1: "Moderate", 2: "Severe", 3: "Extreme"}[record["advisory-state"]],
        "urgency": "Immediate",
        "certainty": "Likely",
        "response": "Monitor",
        "headline": f"Portugal: {record['eng']['advisory-text']}",
        "link": "https://travel.gc.ca/destinations/portugal",
        "issued": portugal["issued"],
        "fetched": "2026-12-11T12:00:00Z",
        "method": "mapped",
    }
    assert record["has-regional-advisory"] == 0, "pick a country with no regional advice for this test"
    assert portugal["issued"].startswith("202")
    assert answered.fetched == START


def test_a_finding_keeps_its_number_in_the_whole_file(answered: Answer, whole: dict[str, Any]) -> None:
    """The number is the record's place in the answer, so it can be found in
    the evidence. Setting others aside does not renumber it."""
    order = list(whole["data"])
    assert [finding["id"] for finding in answered.findings] == [
        f"ca-travel-advice-{order.index(code) + 1}" for code in ("PT", "ES")
    ]


def test_an_envelope_that_touches_no_country_gets_nothing_and_every_record_is_set_aside(
    advice: Source, recordings: Path, outlines: Outlines, whole: dict[str, Any]
) -> None:
    answer = ask(advice, recorder.replay(recorder.load_all(recordings)), ATLANTIC, outlines=outlines)
    assert answer.reached
    assert answer.nothing
    assert answer.findings == ()
    assert answer.set_aside == len(whole["data"])


def test_every_code_in_the_file_has_an_outline(whole: dict[str, Any], outlines: Outlines) -> None:
    """One code with none would leave the source not reached for every plan."""
    assert set(whole["data"]) <= outlines.codes


# The levels, and the flag for a region with advice of its own.


def country(whole: dict[str, Any], code: str = "PT", /, **changed: Any) -> dict[str, Any]:
    return {**copy.deepcopy(whole["data"][code]), **changed}


def answering(*records: dict[str, Any]) -> httpx.MockTransport:
    body = json.dumps({"data": {record["country-iso"]: record for record in records}}).encode()
    return httpx.MockTransport(lambda request: httpx.Response(200, content=body))


@pytest.mark.parametrize(
    ("state", "regional", "severity"),
    [
        (0, 0, "Minor"),
        (0, 1, "Moderate"),
        (1, 0, "Moderate"),
        (1, 1, "Severe"),
        (2, 0, "Severe"),
        (2, 1, "Extreme"),
        (3, 0, "Extreme"),
        (3, 1, "Extreme"),
    ],
)
def test_a_country_with_a_region_of_its_own_advice_is_one_level_higher(
    advice: Source, whole: dict[str, Any], outlines: Outlines, state: int, regional: int, severity: str
) -> None:
    record = country(whole, **{"advisory-state": state, "has-regional-advisory": regional})
    answer = ask(advice, answering(record), IBERIA, outlines=outlines)
    assert [finding["severity"] for finding in answer.findings] == [severity]
    assert answer.unknown == ()


@pytest.mark.parametrize("state", [4, -1, None, "3", 1.5, True])
def test_a_level_canada_does_not_have_is_unknown_and_counted(
    advice: Source, whole: dict[str, Any], outlines: Outlines, state: Any
) -> None:
    answer = ask(advice, answering(country(whole, **{"advisory-state": state})), IBERIA, outlines=outlines)
    assert answer.reached
    assert [finding["severity"] for finding in answer.findings] == ["Unknown"]
    assert len(answer.unknown) == 1
    assert answer.unknown[0].startswith("severity: level=")


def test_a_level_with_no_row_is_counted_even_for_a_country_set_aside(
    advice: Source, whole: dict[str, Any], outlines: Outlines
) -> None:
    """The count is of the whole file. A new level is seen wherever it is."""
    answer = ask(advice, answering(country(whole, "JP", **{"advisory-state": 9})), IBERIA, outlines=outlines)
    assert answer.findings == ()
    assert answer.set_aside == 1
    assert answer.unknown == ("severity: level='9'",)


# What is not an answer.


@pytest.mark.parametrize(
    ("spoil", "problem"),
    [
        pytest.param(
            lambda r: r.update({"country-iso": "ZZ"}), "Unresolved: no outline is kept for ZZ", id="a new code"
        ),
        pytest.param(lambda r: r.pop("country-iso"), "Unresolved: the record names no country", id="no code"),
        pytest.param(lambda r: r["eng"].pop("advisory-text"), "NotUnderstood: a record has no headline", id="no words"),
        pytest.param(
            lambda r: r["eng"].pop("url-slug"), "NotUnderstood: the advice for Spain has no page", id="no page"
        ),
        pytest.param(
            lambda r: r["eng"].update({"url-slug": "../admin"}),
            "NotUnderstood: the advice for Spain has no page",
            id="a path",
        ),
        pytest.param(
            lambda r: r.update(eng=None, **{"country-eng": None}),
            "NotUnderstood: the advice for 'ES' names no",
            id="no name",
        ),
    ],
)
def test_one_bad_country_fails_the_whole_answer_wherever_it_is(
    advice: Source, whole: dict[str, Any], outlines: Outlines, spoil: Callable[[dict[str, Any]], object], problem: str
) -> None:
    """Even a country the envelope does not touch: a record that cannot be
    read cannot be set aside either."""
    bad = country(whole, "ES")
    spoil(bad)
    record = {"data": {"PT": country(whole), "XX": bad}}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=json.dumps(record).encode()))
    answer = ask(advice, transport, box(-9.2, 38.6, -9.0, 38.8), outlines=outlines)
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        ({"metadata": {}}, "NotUnderstood: the body has no list named data"),
        ({"data": "none"}, "NotUnderstood: the body has no list named data"),
        ({"data": {"PT": "Portugal"}}, "NotUnderstood: record 1 is not an object"),
    ],
)
def test_a_file_without_its_countries_is_not_an_answer(
    advice: Source, outlines: Outlines, body: dict[str, Any], problem: str
) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=json.dumps(body).encode()))
    answer = ask(advice, transport, IBERIA, outlines=outlines)
    assert not answer.reached
    assert answer.problem == problem


def test_a_file_with_no_country_at_all_is_the_source_saying_nothing(advice: Source, outlines: Outlines) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=b'{"data": {}}'))
    answer = ask(advice, transport, IBERIA, outlines=outlines)
    assert answer.reached
    assert answer.nothing


# The mapper.


def test_a_country_is_laid_out(whole: dict[str, Any]) -> None:
    record = country(whole, "AF")
    fields, geometry = ca_travel_advice(record, None)
    assert geometry is None
    assert fields == {
        "code": "AF",
        "name": "Afghanistan",
        "level": "3",
        "headline": "Afghanistan: Avoid all travel",
        "link": "https://travel.gc.ca/destinations/afghanistan",
        "published": record["date-published"]["timestamp"] * 1000,
    }


def test_the_mapper_refuses_a_country_it_cannot_name(whole: dict[str, Any]) -> None:
    with pytest.raises(NotUnderstood, match="names no country"):
        ca_travel_advice(country(whole, eng={}, **{"country-eng": ""}), None)
