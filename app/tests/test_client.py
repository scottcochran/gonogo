"""test_client.py: the client keeps the rules of a good client (ADR 0022).

Every test answers from a function. Nothing here reaches the network.
"""

import logging
import socket
import traceback

import httpx
import pytest

from agents.sources.client import CONTACT, Client, Response
from agents.sources.manners import Manners
from agents.sources.reached import Blocked, NotReached
from agents.sources.registry import KeyName
from support import START, FakeTime, access, run, transport

ADDRESS = "https://api.alerts.example/alerts"


class Counter:
    """Answers each request with the next of its answers, then the last
    again, and keeps what was asked."""

    def __init__(self, *answers: httpx.Response | Exception) -> None:
        self._answers = list(answers)
        self.asked: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request)
        answer = self._answers[min(len(self.asked), len(self._answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer


def ask(
    counter: Counter,
    *,
    address: str = ADDRESS,
    hosts: tuple[str, ...] = ("api.alerts.example",),
    key: KeyName | None = None,
    keys: dict[str, str] | None = None,
    manners: Manners | None = None,
    time: FakeTime | None = None,
) -> Response:
    time = time or FakeTime()

    async def work() -> Response:
        async with Client(
            "ops@gonogo.example",
            keys=keys,
            transport=transport(counter),
            manners=manners,
            clock=time.clock,
            sleep=time.sleep,
        ) as client:
            return await client.get(access(*hosts, key=key), address, {"area": "CO"})

    return run(work())


def refused(counter: Counter, **how: object) -> str:
    with pytest.raises(NotReached) as raised:
        ask(counter, **how)  # type: ignore[arg-type]
    return str(raised.value)


def ok(body: bytes = b"{}") -> httpx.Response:
    return httpx.Response(200, content=body, headers={"content-type": "application/json"})


# What is sent.


def test_a_request_names_the_project_and_a_contact() -> None:
    counter = Counter(ok())
    ask(counter)
    (request,) = counter.asked
    assert request.headers["user-agent"] == "gonogo (ops@gonogo.example)"
    assert str(request.url) == "https://api.alerts.example/alerts?area=CO"


@pytest.mark.parametrize("contact", ["", "   ", "ops@gonogo.example\r\nX-Other: 1"])
def test_nothing_is_sent_without_a_contact(contact: str) -> None:
    with pytest.raises(ValueError, match=CONTACT):
        Client(contact)


def test_the_contact_is_read_from_the_environment() -> None:
    counter = Counter(ok())

    async def work() -> None:
        async with Client.from_environment({CONTACT: "ops@gonogo.example"}) as client:
            client._http = httpx.AsyncClient(transport=transport(counter), headers=client._http.headers)
            await client.get(access(), ADDRESS, {})

    run(work())
    assert counter.asked[0].headers["user-agent"] == "gonogo (ops@gonogo.example)"
    with pytest.raises(ValueError, match=CONTACT):
        Client.from_environment({})


def test_an_answer_is_the_body_as_it_arrived_and_when() -> None:
    body = b'{"type": "FeatureCollection",  "features": []}\n'
    response = ask(Counter(ok(body)))
    assert response == Response(body=body, content_type="application/json", fetched=START)


# Where a request may go.


def test_a_host_the_entry_does_not_list_is_never_asked() -> None:
    counter = Counter(ok())
    assert refused(counter, address="https://elsewhere.example/alerts") == (
        "elsewhere.example is not a host the entry lists"
    )
    assert counter.asked == []


def test_an_address_without_tls_is_never_asked() -> None:
    counter = Counter(ok())
    assert refused(counter, address="http://api.alerts.example/alerts") == "http is not https"
    assert counter.asked == []


def test_a_redirect_to_a_listed_host_is_followed() -> None:
    moved = httpx.Response(302, headers={"location": "https://www.alerts.example/v2/alerts?area=CO"})
    counter = Counter(moved, ok(b"here"))
    response = ask(counter, hosts=("api.alerts.example", "www.alerts.example"))
    assert response.body == b"here"
    assert [str(request.url) for request in counter.asked] == [
        "https://api.alerts.example/alerts?area=CO",
        "https://www.alerts.example/v2/alerts?area=CO",
    ]


def test_a_redirect_to_any_other_host_is_not_followed() -> None:
    counter = Counter(httpx.Response(301, headers={"location": "https://elsewhere.example/alerts"}), ok())
    assert refused(counter) == "elsewhere.example is not a host the entry lists"
    assert len(counter.asked) == 1


def test_a_redirect_from_tls_to_none_is_not_followed() -> None:
    counter = Counter(httpx.Response(301, headers={"location": "http://api.alerts.example/alerts"}), ok())
    assert refused(counter) == "http is not https"
    assert len(counter.asked) == 1


def test_redirects_are_followed_a_few_times_and_no_more() -> None:
    counter = Counter(httpx.Response(302, headers={"location": "/alerts"}))
    assert refused(counter) == "more than 3 redirects"
    assert len(counter.asked) == 4


def test_a_redirect_to_nowhere_is_not_an_answer() -> None:
    assert refused(Counter(httpx.Response(302))) == "api.alerts.example redirected to nowhere"


# What counts as an answer.


@pytest.mark.parametrize("status", [204, 400, 403, 404])
def test_only_status_200_is_an_answer_and_a_refusal_is_not_tried_again(status: int) -> None:
    counter = Counter(httpx.Response(status, content=b"Error"))
    assert refused(counter) == f"api.alerts.example answered {status}"
    assert len(counter.asked) == 1


@pytest.mark.parametrize("status", [401, 403, 451])
def test_a_refusal_is_told_apart_from_a_failure(status: int) -> None:
    """A source may refuse the address a cloud asks from (ADR 0022)."""
    with pytest.raises(Blocked, match=f"answered {status}$"):
        ask(Counter(httpx.Response(status)))


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_try_later_is_tried_again_after_a_wait(status: int) -> None:
    time = FakeTime()
    counter = Counter(httpx.Response(status), httpx.Response(status), ok(b"at last"))
    assert ask(counter, time=time).body == b"at last"
    assert len(counter.asked) == 3
    assert time.slept == [1.0, 2.0]


def test_tries_are_bounded() -> None:
    time = FakeTime()
    counter = Counter(httpx.Response(503))
    assert refused(counter, time=time) == "api.alerts.example answered 503"
    assert len(counter.asked) == 3
    assert time.slept == [1.0, 2.0]


def test_no_answer_is_tried_again_then_given_up() -> None:
    counter = Counter(httpx.ConnectError("refused"), ok(b"second time"))
    assert ask(counter).body == b"second time"

    counter = Counter(httpx.ReadTimeout("slow"))
    assert refused(counter) == "api.alerts.example did not answer: ReadTimeout"
    assert len(counter.asked) == 3


def test_a_response_past_the_size_limit_is_cut_off_and_is_not_an_answer() -> None:
    manners = Manners(max_bytes=10)
    assert ask(Counter(ok(b"0123456789")), manners=manners).body == b"0123456789"
    assert refused(Counter(ok(b"0123456789A")), manners=manners) == "api.alerts.example sent more than 10 bytes"


def test_a_comma_in_a_list_is_sent_as_a_comma() -> None:
    """The Park Service reads a list written with %2C as its first item."""

    async def work(counter: Counter) -> None:
        async with Client("ops@gonogo.example", keys=KEYS, transport=transport(counter)) as client:
            await client.get(access(key=IN_A_PARAMETER), ADDRESS, {"parks": "grte,yell", "note": "a&b c"})

    counter = Counter(ok())
    run(work(counter))
    (sent,) = counter.asked
    assert b"parks=grte,yell" in sent.url.query
    assert dict(sent.url.params) == {"parks": "grte,yell", "note": "a&b c", "API_KEY": "not-a-real-key"}


# A source that needs a key.


IN_A_HEADER = KeyName(name="TEST_API_KEY", header="X-Api-Key", parameter=None)
IN_A_PARAMETER = KeyName(name="TEST_API_KEY", header=None, parameter="API_KEY")
KEYS = {"TEST_API_KEY": "not-a-real-key"}


@pytest.mark.parametrize("keys", [{}, {"TEST_API_KEY": ""}, {"TEST_API_KEY": "  "}, {"OTHER_API_KEY": "x"}])
def test_a_source_whose_key_is_not_here_is_not_asked(keys: dict[str, str]) -> None:
    counter = Counter(ok())
    assert refused(counter, key=IN_A_HEADER, keys=keys) == "waiting for a key: TEST_API_KEY"
    assert counter.asked == []


@pytest.mark.parametrize("value", ["two words", "a\nline", "clé"])
def test_something_that_is_no_key_is_not_sent_and_not_repeated(value: str) -> None:
    counter = Counter(ok())
    assert refused(counter, key=IN_A_HEADER, keys={"TEST_API_KEY": value}) == "TEST_API_KEY does not hold a key"
    assert counter.asked == []


def test_a_key_goes_in_the_header_the_entry_names_and_nowhere_else() -> None:
    counter = Counter(ok())
    ask(counter, key=IN_A_HEADER, keys=KEYS)
    (sent,) = counter.asked
    assert sent.headers["X-Api-Key"] == "not-a-real-key"
    assert str(sent.url) == f"{ADDRESS}?area=CO"


def test_a_key_goes_in_the_parameter_the_entry_names_and_nowhere_else() -> None:
    counter = Counter(ok())
    ask(counter, key=IN_A_PARAMETER, keys=KEYS)
    (sent,) = counter.asked
    assert dict(sent.url.params) == {"area": "CO", "API_KEY": "not-a-real-key"}
    assert "not-a-real-key" not in str(sent.headers)


def test_a_source_that_needs_no_key_is_sent_none() -> None:
    counter = Counter(ok())
    ask(counter, keys=KEYS)
    assert "not-a-real-key" not in f"{counter.asked[0].url} {counter.asked[0].headers}"


@pytest.mark.parametrize("name", [IN_A_HEADER, IN_A_PARAMETER])
def test_a_key_is_sent_again_to_the_host_that_was_asked_and_to_no_other(name: KeyName) -> None:
    def moved(to: str) -> httpx.Response:
        return httpx.Response(302, headers={"location": to})

    counter = Counter(moved("https://api.alerts.example/b"), moved("https://files.alerts.example/c"), ok())
    ask(counter, key=name, keys=KEYS, hosts=("api.alerts.example", "files.alerts.example"))
    held = ["not-a-real-key" in f"{one.url} {dict(one.headers)}" for one in counter.asked]
    assert held == [True, True, False]


@pytest.mark.parametrize("name", [IN_A_HEADER, IN_A_PARAMETER])
@pytest.mark.parametrize(
    "answer",
    [
        ok(),
        httpx.Response(401),
        httpx.Response(403),
        httpx.Response(500),
        httpx.ConnectError("no"),
        ok(b"not-a-real-key"),
    ],
)
def test_a_key_is_in_no_message_and_no_log(
    caplog: pytest.LogCaptureFixture, name: KeyName, answer: httpx.Response | Exception
) -> None:
    """Logging is turned on for everything, as a worker's might be."""
    caplog.set_level(logging.INFO)
    said = ""
    try:
        ask(Counter(answer), key=name, keys=KEYS)
    except NotReached as error:
        said = "".join(traceback.format_exception(error))
    assert "not-a-real-key" not in said
    assert "not-a-real-key" not in caplog.text


def test_a_key_that_is_refused_is_named() -> None:
    message = refused(Counter(httpx.Response(403)), key=IN_A_HEADER, keys=KEYS)
    assert message == "api.alerts.example answered 403: it may not accept TEST_API_KEY"


def test_an_answer_that_repeats_the_key_is_not_kept() -> None:
    message = refused(Counter(ok(b'{"you sent": "not-a-real-key"}')), key=IN_A_HEADER, keys=KEYS)
    assert message == "api.alerts.example repeated TEST_API_KEY in its answer"


def test_keys_are_read_from_the_environment() -> None:
    client = Client.from_environment({CONTACT: "ops@gonogo.example", **KEYS})
    assert client.key_for(access(key=IN_A_HEADER)) == "not-a-real-key"
    assert client.key_for(access()) is None


def test_a_test_that_opens_a_real_connection_fails() -> None:
    """The guard in conftest.py. The address is one that routes nowhere."""
    with socket.socket() as plain, pytest.raises(AssertionError, match="a test opened a connection to"):
        plain.connect(("192.0.2.1", 443))
