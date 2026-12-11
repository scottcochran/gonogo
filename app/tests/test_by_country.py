"""test_by_country.py: a source asked by country, and the United Kingdom's travel advice end to end.

The advice has a page for each place. The adapter asks for the page of each
country the envelope touches, by the United Kingdom's name for it, and each
page is one record. Three pages are read here from recordings: one place
with no warning, one with a warning about parts of it, and one with a
warning about the whole of it.

The second half breaks the answer one way at a time. Each break must leave
the source not reached. This source never says "nothing found", so no break
may either.
"""

import copy
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.sources import recorder
from agents.sources.adapters import plainjson
from agents.sources.manners import Manners
from agents.sources.mappers import uk_travel_advice
from agents.sources.outlines import Outlines
from agents.sources.reached import NotUnderstood
from agents.sources.registry import Registry, Source
from support import START, WEEK, ask, box

ADDRESS = "https://www.gov.uk/api/content/foreign-travel-advice"

MEXICO_CITY = box(-99.3, 19.2, -99.0, 19.6)
KABUL = box(69.0, 34.4, 69.3, 34.7)
HANOI = box(105.7, 20.9, 106.0, 21.2)
# El Paso and Ciudad Juárez: one city on each side of a border.
BORDER = box(-106.6, 31.6, -106.3, 31.9)
ATLANTIC = box(-40, 30, -39, 31)
LONDON = box(-0.3, 51.4, 0.1, 51.6)


@pytest.fixture
def advice(registry: Registry) -> Source:
    return registry["uk-fcdo-travel-advice"]


@pytest.fixture(scope="module")
def recorded(recordings: Path) -> httpx.MockTransport:
    return recorder.replay(recorder.load_all(recordings))


@pytest.fixture(scope="module")
def mexico(recordings: Path) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((recordings / "uk-fcdo-travel-advice" / "mexico.body").read_bytes())
    return body


# What is asked.


@pytest.mark.parametrize(
    ("envelope", "names"),
    [
        pytest.param(MEXICO_CITY, ["mexico"], id="one country"),
        pytest.param(BORDER, ["mexico", "usa"], id="two, in the order of their names"),
        pytest.param(box(-16.0, 27.9, -15.3, 28.3), ["spain"], id="the Canary Islands, drawn apart from Spain"),
        pytest.param(box(-25.9, 37.6, -25.1, 37.95), ["portugal"], id="the Azores"),
        pytest.param(box(-170.0, -19.2, -169.7, -18.9), ["cook-islands-tokelau-and-niue"], id="one page for three"),
        pytest.param(box(-6.1, 4.9, -3.9, 5.5), ["cote-d-ivoire"], id="a name that is not the country's own"),
        pytest.param(ATLANTIC, [], id="open sea"),
        pytest.param(LONDON, [], id="home, which the advice is not about"),
        pytest.param(box(-66.5, 18.0, -66.0, 18.5), [], id="Puerto Rico, which has no page of its own"),
    ],
)
def test_one_page_is_asked_for_each_country_the_envelope_touches(
    advice: Source, outlines: Outlines, envelope: dict[str, Any], names: list[str]
) -> None:
    assert plainjson.requests(advice, envelope, WEEK, outlines) == [(name, f"{ADDRESS}/{name}", {}) for name in names]


def test_asking_by_country_without_the_outlines_is_the_callers_fault(advice: Source) -> None:
    with pytest.raises(ValueError, match="needs the outlines"):
        plainjson.requests(advice, MEXICO_CITY, WEEK, None)


def test_a_source_asked_another_way_has_no_requests_by_country(registry: Registry, outlines: Outlines) -> None:
    with pytest.raises(ValueError, match="is not asked by the countries"):
        plainjson.requests(registry["ca-travel-advice"], MEXICO_CITY, WEEK, outlines)


# The pages as recorded.


def test_one_page_read_whole(
    advice: Source, recorded: httpx.MockTransport, recordings: Path, outlines: Outlines, mexico: dict[str, Any]
) -> None:
    answer = ask(advice, recorded, MEXICO_CITY, outlines=outlines)
    digest = hashlib.sha256((recordings / "uk-fcdo-travel-advice" / "mexico.body").read_bytes()).hexdigest()
    assert answer.reached, answer.problem
    assert not answer.nothing
    assert mexico["details"]["alert_status"] == ["avoid_all_but_essential_travel_to_parts"]
    assert answer.findings == (
        {
            "id": "uk-fcdo-travel-advice-1",
            "source": {"id": "uk-fcdo-travel-advice", "tier": 2},
            "kind": "advisory",
            "domain": "advisories",
            "category": "Safety",
            "severity": "Moderate",
            "urgency": "Immediate",
            "certainty": "Likely",
            "response": "Monitor",
            "area": {"name": "Mexico", "geometry": outlines.get("MX")},
            "headline": "Mexico travel advice",
            "link": "https://www.gov.uk/foreign-travel-advice/mexico",
            "issued": "2026-11-24T10:36:16Z",
            "fetched": "2026-12-11T12:00:00Z",
            "evidence": {
                "sha256": digest,
                "location": f"s3://gonogo-evidence-test/uk-fcdo-travel-advice/{digest}.json",
            },
            "method": "mapped",
        },
    )
    assert answer.unknown == ()
    assert answer.set_aside == 0
    assert answer.fetched == START


@pytest.mark.parametrize(
    ("envelope", "name", "severity"),
    [
        pytest.param(HANOI, "Vietnam", "Minor", id="no warning"),
        pytest.param(MEXICO_CITY, "Mexico", "Moderate", id="all but essential travel, to parts"),
        pytest.param(KABUL, "Afghanistan", "Extreme", id="all travel, to the whole country"),
    ],
)
def test_each_recorded_page_has_the_level_its_warnings_have(
    advice: Source,
    recorded: httpx.MockTransport,
    outlines: Outlines,
    envelope: dict[str, Any],
    name: str,
    severity: str,
) -> None:
    answer = ask(advice, recorded, envelope, outlines=outlines)
    assert answer.reached, answer.problem
    assert [(finding["area"]["name"], finding["severity"]) for finding in answer.findings] == [(name, severity)]
    assert answer.unknown == ()


def test_a_time_with_an_offset_is_read_into_utc(
    advice: Source, recorded: httpx.MockTransport, outlines: Outlines
) -> None:
    """Afghanistan's page was last changed in British Summer Time."""
    answer = ask(advice, recorded, KABUL, outlines=outlines)
    assert answer.findings[0]["issued"] == "2026-07-30T10:36:13Z"


# Pages made from the recorded one.


def page(whole: dict[str, Any], slug: str = "mexico", name: str = "Mexico", **changed: Any) -> dict[str, Any]:
    """The recorded page, cut down to what is read, for another place."""
    made: dict[str, Any] = {
        "base_path": f"/foreign-travel-advice/{slug}",
        "title": f"{name} travel advice",
        "public_updated_at": whole["public_updated_at"],
        "document_type": whole["document_type"],
        "details": {
            "alert_status": copy.deepcopy(whole["details"]["alert_status"]),
            "country": {"name": name, "slug": slug, "synonyms": []},
        },
    }
    made["details"].update(changed.pop("details", {}))
    made.update(changed)
    return made


def answering(pages: dict[str, Any], status: int = 200) -> tuple[httpx.MockTransport, list[str]]:
    """A transport that answers each name with its page, and notes what was
    asked. A name with no page answers 404, as the service does."""
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        name = request.url.path.removeprefix("/api/content/foreign-travel-advice/")
        asked.append(name)
        if name not in pages:
            return httpx.Response(404, content=b"<html>Page not found</html>")
        body = pages[name]
        content = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        return httpx.Response(status, content=content)

    return httpx.MockTransport(answer), asked


def test_two_countries_are_two_pages_and_two_findings(
    advice: Source, outlines: Outlines, mexico: dict[str, Any]
) -> None:
    usa = page(mexico, "usa", "USA", details={"alert_status": []})
    transport, asked = answering({"mexico": page(mexico), "usa": usa})
    answer = ask(advice, transport, BORDER, outlines=outlines)
    assert answer.reached, answer.problem
    assert asked == ["mexico", "usa"]
    assert [(finding["id"], finding["area"]["name"], finding["severity"]) for finding in answer.findings] == [
        ("uk-fcdo-travel-advice-1", "Mexico", "Moderate"),
        ("uk-fcdo-travel-advice-2", "USA", "Minor"),
    ]
    assert answer.findings[1]["area"]["geometry"] == outlines.get("US")
    assert answer.findings[0]["evidence"] != answer.findings[1]["evidence"]


def test_a_page_for_several_places_is_placed_in_all_of_them(
    advice: Source, outlines: Outlines, mexico: dict[str, Any]
) -> None:
    spain = page(mexico, "spain", "Spain", details={"alert_status": []})
    transport, asked = answering({"spain": spain})
    answer = ask(advice, transport, box(-16.0, 27.9, -15.3, 28.3), outlines=outlines)
    assert answer.reached, answer.problem
    assert asked == ["spain"]
    assert answer.findings[0]["area"]["geometry"] == outlines.named("gov-uk-names", "spain")


@pytest.mark.parametrize(
    ("warnings", "severity"),
    [
        ([], "Minor"),
        (["avoid_all_but_essential_travel_to_parts"], "Moderate"),
        (["avoid_all_travel_to_parts"], "Severe"),
        (["avoid_all_travel_to_parts", "avoid_all_but_essential_travel_to_parts"], "Severe"),
        (["avoid_all_but_essential_travel_to_whole_country"], "Severe"),
        (["avoid_all_travel_to_parts", "avoid_all_but_essential_travel_to_whole_country"], "Extreme"),
        (["avoid_all_travel_to_whole_country"], "Extreme"),
    ],
)
def test_each_list_of_warnings_the_entry_has_a_row_for(
    advice: Source, outlines: Outlines, mexico: dict[str, Any], warnings: list[str], severity: str
) -> None:
    transport, _ = answering({"mexico": page(mexico, details={"alert_status": warnings})})
    answer = ask(advice, transport, MEXICO_CITY, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.findings[0]["severity"] == severity
    assert answer.unknown == ()


@pytest.mark.parametrize(
    ("warnings", "missed"),
    [
        pytest.param(["avoid_all_travel_by_sea"], "severity: level='avoid_all_travel_by_sea'", id="a new warning"),
        pytest.param(
            ["avoid_all_travel_to_whole_country", "avoid_all_travel_to_parts"],
            "severity: level='avoid_all_travel_to_parts+avoid_all_travel_to_whole_country'",
            id="two that were not seen together",
        ),
        pytest.param("avoid_all_travel_to_parts", "severity: level=None", id="not a list"),
        pytest.param(None, "severity: level=None", id="no list"),
        pytest.param([3], "severity: level=None", id="a list of numbers"),
    ],
)
def test_warnings_with_no_row_are_unknown_and_counted(
    advice: Source, outlines: Outlines, mexico: dict[str, Any], warnings: Any, missed: str
) -> None:
    transport, _ = answering({"mexico": page(mexico, details={"alert_status": warnings})})
    answer = ask(advice, transport, MEXICO_CITY, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.findings[0]["severity"] == "Unknown"
    assert answer.unknown == (missed,)


# What is not an answer.


def refused(answer: Any, problem: str) -> None:
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


@pytest.mark.parametrize("envelope", [ATLANTIC, LONDON], ids=["open sea", "home"])
def test_an_envelope_in_no_country_the_source_names_is_not_asked_about_and_is_never_nothing(
    advice: Source, outlines: Outlines, envelope: dict[str, Any]
) -> None:
    transport, asked = answering({})
    answer = ask(advice, transport, envelope, outlines=outlines)
    refused(answer, "NotReached: the envelope touches no country this source is asked about")
    assert asked == []


def test_one_page_that_fails_fails_the_whole_answer(advice: Source, outlines: Outlines, mexico: dict[str, Any]) -> None:
    transport, asked = answering({"mexico": page(mexico)})
    answer = ask(advice, transport, BORDER, outlines=outlines)
    refused(answer, "NotReached: www.gov.uk answered 404")
    assert asked[:2] == ["mexico", "usa"]


def test_a_page_about_somewhere_else_is_not_the_answer(
    advice: Source, outlines: Outlines, mexico: dict[str, Any]
) -> None:
    """Mexico would be left with no advice, and the answer would look whole."""
    transport, _ = answering({"mexico": page(mexico, "vietnam", "Vietnam")})
    refused(
        ask(advice, transport, MEXICO_CITY, outlines=outlines),
        "NotUnderstood: the answer for mexico is about somewhere else",
    )


def test_more_countries_than_the_client_asks_about_is_not_reached(
    advice: Source, outlines: Outlines, mexico: dict[str, Any]
) -> None:
    transport, asked = answering({"mexico": page(mexico), "usa": page(mexico, "usa", "USA")})
    answer = ask(advice, transport, BORDER, outlines=outlines, manners=Manners(max_pages=1))
    refused(answer, "NotReached: the envelope touches 2 countries; more than 1 are not asked about")
    assert asked == []


Change = Callable[[dict[str, Any]], Any]


def without(*path: str) -> Change:
    def change(made: dict[str, Any]) -> dict[str, Any]:
        held = made
        for part in path[:-1]:
            held = held[part]
        del held[path[-1]]
        return made

    return change


def having(**changed: Any) -> Change:
    return lambda made: {**made, **changed}


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        pytest.param(lambda made: [made], "NotUnderstood: the body is not an object", id="a list"),
        pytest.param(lambda made: '{"details": {', "NotUnderstood: the body is not JSON", id="cut off"),
        pytest.param(lambda made: "<html>Maintenance</html>", "NotUnderstood: the body is not JSON", id="a page"),
        pytest.param(lambda made: {}, "NotUnderstood: the advice names no country", id="an empty object"),
        pytest.param(
            lambda made: {"error": "not found"}, "NotUnderstood: the advice names no country", id="an error in JSON"
        ),
        pytest.param(without("details"), "NotUnderstood: the advice names no country", id="no details"),
        pytest.param(without("details", "country"), "NotUnderstood: the advice names no country", id="no country"),
        pytest.param(without("details", "country", "slug"), "Unresolved: the record names no country", id="no slug"),
        pytest.param(without("base_path"), "NotUnderstood: the advice for Mexico has no page", id="no path"),
        pytest.param(
            having(base_path="/foreign-travel-advice/mexico/../../login"),
            "NotUnderstood: the advice for Mexico has no page",
            id="a path that leaves the advice",
        ),
        pytest.param(
            having(base_path="/world/mexico"), "NotUnderstood: the advice for Mexico has no page", id="another"
        ),
        pytest.param(without("title"), "NotUnderstood: a record has no headline", id="no title"),
        pytest.param(
            having(public_updated_at="24 November 2026"),
            "NotUnderstood: a record's updated is not a time",
            id="a time in words",
        ),
    ],
)
def test_a_page_that_is_not_advice_is_not_reached_and_never_nothing(
    advice: Source, outlines: Outlines, mexico: dict[str, Any], change: Change, problem: str
) -> None:
    transport, _ = answering({"mexico": change(page(mexico))})
    refused(ask(advice, transport, MEXICO_CITY, outlines=outlines), problem)


def test_a_place_the_list_does_not_name_cannot_be_placed(
    advice: Source, outlines: Outlines, mexico: dict[str, Any]
) -> None:
    transport, _ = answering({"mexico": page(mexico, "atlantis", "Atlantis")})
    refused(ask(advice, transport, MEXICO_CITY, outlines=outlines), "Unresolved: no outline is kept for atlantis")


# The mapper alone.


def test_the_mapper_lays_a_page_out_as_plain_fields(mexico: dict[str, Any]) -> None:
    fields, geometry = uk_travel_advice(mexico, None)
    assert geometry is None
    assert fields == {
        "slug": "mexico",
        "name": "Mexico",
        "level": "avoid_all_but_essential_travel_to_parts",
        "headline": "Mexico travel advice",
        "link": "https://www.gov.uk/foreign-travel-advice/mexico",
        "updated": "2026-11-24T10:36:16+00:00",
    }


def test_the_mapper_writes_a_list_of_warnings_in_one_order_and_once(mexico: dict[str, Any]) -> None:
    listed = ["avoid_all_travel_to_parts", "avoid_all_but_essential_travel_to_parts", "avoid_all_travel_to_parts"]
    fields, _ = uk_travel_advice(page(mexico, details={"alert_status": listed}), None)
    assert fields["level"] == "avoid_all_but_essential_travel_to_parts+avoid_all_travel_to_parts"
    fields, _ = uk_travel_advice(page(mexico, details={"alert_status": []}), None)
    assert fields["level"] == "none"


def test_the_mapper_refuses_a_page_with_no_country() -> None:
    with pytest.raises(NotUnderstood, match="the advice names no country"):
        uk_travel_advice({"details": {"country": {"name": "  "}}}, None)
