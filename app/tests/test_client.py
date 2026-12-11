"""test_client.py: the client keeps the rules of a good client (ADR 0022).

Every test answers from a function. Nothing here reaches the network.
"""

import socket

import httpx
import pytest

from agents.sources.client import CONTACT, Client, Response
from agents.sources.manners import Manners
from agents.sources.reached import NotReached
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
    key: str | None = None,
    manners: Manners | None = None,
    time: FakeTime | None = None,
) -> Response:
    time = time or FakeTime()

    async def work() -> Response:
        async with Client(
            "ops@gonogo.example", transport=transport(counter), manners=manners, clock=time.clock, sleep=time.sleep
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


def test_a_source_that_needs_a_key_is_not_asked_yet() -> None:
    counter = Counter(ok())
    assert refused(counter, key="TEST_API_KEY") == "waiting for a key: TEST_API_KEY"
    assert counter.asked == []


def test_a_test_that_opens_a_real_connection_fails() -> None:
    """The guard in conftest.py. The address is one that routes nowhere."""
    with socket.socket() as plain, pytest.raises(AssertionError, match="a test opened a connection to"):
        plain.connect(("192.0.2.1", 443))
