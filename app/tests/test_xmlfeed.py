"""test_xmlfeed.py: the xml adapter, and the terrorism advisories end to end.

The advisories are read from a response written by hand: the licence does
not allow a recording, and no advisory was in force when the feed was asked.
The answer the feed did give, with no advisory in it, is here byte for byte.

The second half breaks the answer one way at a time. Each break must leave
the source not reached, and never "nothing found". A page of HTML is the
case that matters most here, because it can parse.
"""

import hashlib
from pathlib import Path

import httpx
import pytest

from agents.sources import recorder
from agents.sources.adapters import xmlfeed
from agents.sources.answer import Answer
from agents.sources.outlines import Outlines
from agents.sources.registry import Registry, Source
from agents.sources.resolvers import place
from support import START, WEEK, ask, box

FLORIDA = box(-83, 27, -80, 29)
ATLANTIC = box(-40, 30, -39, 31)

# What the feed answered on 2026-12-11, whole.
NO_ADVISORY = '<?xml version="1.0" encoding="UTF-8"?>\n<alerts>\n</alerts>\n'

ONE = (
    '<alert start="2026/12/01 14:00" end="2027/06/01 14:00" type="Elevated Threat" '
    'link="https://www.dhs.gov/ntas/advisory/invented-for-a-test-1">'
    "<summary>Invented for a test</summary>"
    "<locations><location>United States</location></locations>"
    "</alert>"
)


def feed(*alerts: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<alerts>\n{"".join(alerts)}\n</alerts>\n'


def answering(body: str | bytes, status: int = 200) -> httpx.MockTransport:
    content = body.encode() if isinstance(body, str) else body
    return httpx.MockTransport(lambda request: httpx.Response(status, content=content))


@pytest.fixture
def advisories(registry: Registry) -> Source:
    return registry["us-dhs-ntas"]


@pytest.fixture(scope="module")
def answered(registry: Registry, fixtures: Path, outlines: Outlines) -> Answer:
    return ask(registry["us-dhs-ntas"], recorder.replay(recorder.load_all(fixtures)), FLORIDA, outlines=outlines)


def test_the_request_is_the_address_and_nothing_more(advisories: Source) -> None:
    assert xmlfeed.request(advisories, FLORIDA, WEEK) == ("https://www.dhs.gov/ntas/1.1/feed.xml", {})


def test_each_advisory_becomes_a_finding_with_the_levels_its_type_has(answered: Answer) -> None:
    assert answered.reached
    assert not answered.nothing
    assert [(finding["severity"], finding["urgency"]) for finding in answered.findings] == [
        ("Severe", "Expected"),
        ("Extreme", "Immediate"),
    ]
    assert answered.unknown == ()
    assert answered.set_aside == 0


def test_one_advisory_read_whole(answered: Answer, advisories: Source, fixtures: Path, outlines: Outlines) -> None:
    digest = hashlib.sha256((fixtures / "us-dhs-ntas" / "advisories.body").read_bytes()).hexdigest()
    assert advisories.mapping is not None
    assert answered.findings[0] == {
        "id": "us-dhs-ntas-1",
        "source": {"id": "us-dhs-ntas", "tier": 1},
        "kind": "advisory",
        "domain": "security",
        "category": "Security",
        "severity": "Severe",
        "urgency": "Expected",
        "certainty": "Likely",
        "response": "Monitor",
        # The whole of what the source covers: the states and five territories.
        "area": {"geometry": place(advisories.mapping, {}, None, outlines, advisories.coverage)},
        "effective": "2026-12-01T14:00:00Z",
        "expires": "2027-06-01T14:00:00Z",
        "fetched": "2026-12-11T12:00:00Z",
        "headline": "Invented for a test: a bulletin about a heightened threat environment",
        "link": "https://www.dhs.gov/ntas/advisory/invented-for-a-test-1",
        "evidence": {"sha256": digest, "location": f"s3://gonogo-evidence-test/us-dhs-ntas/{digest}.xml"},
        "method": "mapped",
    }
    assert answered.fetched == START


def test_an_advisory_is_about_the_country_so_a_plan_elsewhere_sets_it_aside(
    advisories: Source, fixtures: Path, outlines: Outlines
) -> None:
    answer = ask(advisories, recorder.replay(recorder.load_all(fixtures)), ATLANTIC, outlines=outlines)
    assert answer.reached
    assert answer.nothing
    assert answer.findings == ()
    assert answer.set_aside == 2


def test_the_answer_the_feed_gave_holds_no_advisory_and_that_is_nothing(advisories: Source, outlines: Outlines) -> None:
    answer = ask(advisories, answering(NO_ADVISORY), FLORIDA, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.nothing
    assert answer.findings == ()
    assert answer.set_aside == 0


@pytest.mark.parametrize(
    "body",
    [
        pytest.param('<?xml version="1.0" encoding="UTF-8"?><alerts/>', id="closed in one"),
        pytest.param("<alerts></alerts>", id="no declaration"),
        pytest.param(feed("<!-- no advisory is in force -->"), id="a comment"),
    ],
)
def test_an_outermost_element_with_no_record_is_nothing(advisories: Source, outlines: Outlines, body: str) -> None:
    answer = ask(advisories, answering(body), FLORIDA, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.nothing


def test_one_good_advisory_is_an_answer(advisories: Source, outlines: Outlines) -> None:
    answer = ask(advisories, answering(feed(ONE)), FLORIDA, outlines=outlines)
    assert answer.reached, answer.problem
    assert len(answer.findings) == 1
    assert answer.findings[0]["headline"] == "Invented for a test"


# A record's fields.


def test_a_field_is_an_attribute_or_the_text_of_a_child_that_holds_no_element(
    advisories: Source, outlines: Outlines
) -> None:
    """The list of locations holds elements, so it is no field. Text in a
    marked section is text."""
    marked = ONE.replace(
        "<summary>Invented for a test</summary>", "<summary><![CDATA[ A <b>bold</b> claim ]]></summary>"
    )
    answer = ask(advisories, answering(feed(marked)), FLORIDA, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.findings[0]["headline"] == "A <b>bold</b> claim"


def test_a_type_the_entry_has_no_row_for_is_unknown_and_counted(advisories: Source, outlines: Outlines) -> None:
    answer = ask(advisories, answering(feed(ONE.replace("Elevated Threat", "Guarded"))), FLORIDA, outlines=outlines)
    assert answer.reached, answer.problem
    assert (answer.findings[0]["severity"], answer.findings[0]["urgency"]) == ("Unknown", "Unknown")
    assert answer.unknown == ("severity: type='Guarded'", "urgency: type='Guarded'")


def test_an_advisory_with_no_end_has_no_time_of_expiry(advisories: Source, outlines: Outlines) -> None:
    answer = ask(advisories, answering(feed(ONE.replace(' end="2027/06/01 14:00"', ""))), FLORIDA, outlines=outlines)
    assert answer.reached, answer.problem
    assert "expires" not in answer.findings[0]
    assert answer.findings[0]["effective"] == "2026-12-01T14:00:00Z"


# What is not an answer.

# Entities that grow when read. The parser must refuse the document, not read it.
GROWING = (
    '<?xml version="1.0"?>\n<!DOCTYPE alerts [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>\n'
    "<alerts><alert><summary>&b;</summary></alert></alerts>"
)
# A file on the machine that reads the answer.
OUTSIDE = (
    '<?xml version="1.0"?>\n<!DOCTYPE alerts [<!ENTITY file SYSTEM "file:///etc/passwd">]>\n'
    "<alerts><alert><summary>&file;</summary></alert></alerts>"
)


@pytest.mark.parametrize(
    ("body", "status", "problem"),
    [
        pytest.param(NO_ADVISORY, 404, "NotReached: www.dhs.gov answered 404", id="an error"),
        pytest.param(NO_ADVISORY, 503, "NotReached: www.dhs.gov answered 503", id="a fault"),
        pytest.param(
            "<html><head><title>Page Not Found</title></head><body><p>Sorry.</p></body></html>",
            200,
            "NotUnderstood: the outermost element is html, not alerts",
            id="a page that parses",
        ),
        pytest.param(
            "<!DOCTYPE html><html><body><br><p>Maintenance</body></html>",
            200,
            "NotUnderstood: the body is not XML this client reads",
            id="a page that does not",
        ),
        pytest.param(
            '<rss version="2.0"><channel><title>Advisories</title></channel></rss>',
            200,
            "NotUnderstood: the outermost element is rss, not alerts",
            id="another feed",
        ),
        pytest.param("", 200, "NotUnderstood: the body is not XML this client reads", id="an empty body"),
        pytest.param(feed(ONE)[:-20], 200, "NotUnderstood: the body is not XML this client reads", id="cut off"),
        pytest.param('{"alerts": []}', 200, "NotUnderstood: the body is not XML this client reads", id="JSON"),
        pytest.param(GROWING, 200, "NotUnderstood: the body is not XML this client reads", id="entities that grow"),
        pytest.param(OUTSIDE, 200, "NotUnderstood: the body is not XML this client reads", id="a file from outside"),
        pytest.param(
            feed(ONE, "<notice>The feed moves next month.</notice>"),
            200,
            "NotUnderstood: element 2 is a notice, not a alert",
            id="a child that is not a record",
        ),
        pytest.param(
            "<Alerts></Alerts>", 200, "NotUnderstood: the outermost element is Alerts, not alerts", id="another case"
        ),
        pytest.param(
            '<alerts xmlns="https://www.dhs.gov/ntas"></alerts>',
            200,
            "NotUnderstood: the outermost element is {https://www.dhs.gov/ntas}alerts, not alerts",
            id="a namespace",
        ),
        pytest.param(
            feed(ONE.replace("<summary>Invented for a test</summary>", "")),
            200,
            "NotUnderstood: a record has no summary",
            id="no summary",
        ),
        pytest.param(
            feed(ONE.replace("<summary>Invented for a test</summary>", "<summary>  </summary>")),
            200,
            "NotUnderstood: a record has no summary",
            id="an empty summary",
        ),
        pytest.param(
            feed(ONE.replace("<summary>Invented for a test</summary>", "<summary><p>Invented</p></summary>")),
            200,
            "NotUnderstood: a record has no summary",
            id="a summary that holds elements",
        ),
        pytest.param(
            feed(ONE.replace(' link="https://www.dhs.gov/ntas/advisory/invented-for-a-test-1"', "")),
            200,
            "NotUnderstood: a record has no link",
            id="no link",
        ),
        pytest.param(
            feed(ONE.replace('link="https://', 'link="http://')),
            200,
            "NotUnderstood: a record's link is not an https address",
            id="a link that is not https",
        ),
        pytest.param(
            feed(ONE.replace("2026/12/01 14:00", "December 1, 2026")),
            200,
            "NotUnderstood: a record's start is not a time",
            id="a time in words",
        ),
        pytest.param(
            feed(ONE.replace("2027/06/01 14:00", "2027-06-01T14:00:00Z")),
            200,
            "NotUnderstood: a record's end is not a time",
            id="a time written another way",
        ),
    ],
)
def test_what_is_not_an_answer_is_not_reached_and_never_nothing(
    advisories: Source, outlines: Outlines, body: str, status: int, problem: str
) -> None:
    answer = ask(advisories, answering(body, status), FLORIDA, outlines=outlines)
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert answer.problem is not None
    assert answer.problem.startswith(problem), answer.problem


def test_one_bad_advisory_fails_the_whole_answer(advisories: Source, outlines: Outlines) -> None:
    bad = ONE.replace("2026/12/01 14:00", "soon")
    answer = ask(advisories, answering(feed(ONE, bad, ONE)), FLORIDA, outlines=outlines)
    assert not answer.reached
    assert answer.findings == ()


def test_a_body_in_another_encoding_is_read_by_its_declaration(advisories: Source, outlines: Outlines) -> None:
    body = feed(ONE.replace("Invented for a test", "Inventé pour un essai")).replace("UTF-8", "ISO-8859-1")
    answer = ask(advisories, answering(body.encode("iso-8859-1")), FLORIDA, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.findings[0]["headline"] == "Inventé pour un essai"


def test_asking_without_the_outlines_is_the_callers_fault(advisories: Source) -> None:
    with pytest.raises(ValueError, match="needs the outlines"):
        ask(advisories, answering(feed(ONE)), FLORIDA)


def test_an_entry_of_another_pattern_is_refused(registry: Registry) -> None:
    with pytest.raises(ValueError, match="us-usgs-earthquakes"):
        xmlfeed.request(registry["us-usgs-earthquakes"], FLORIDA, WEEK)
