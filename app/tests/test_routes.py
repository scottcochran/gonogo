"""test_routes.py: asking the router, and running it on this machine
(ADR 0024).

The answers are recorded from a real router (tests/routes). No router runs
here: the one started below is a stand-in, a few lines of Python.
"""

import datetime
import json
import stat
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from agents.policy.local import free_port
from agents.routes import local
from agents.routes.client import (
    COSTING,
    MOST_AVOIDED,
    NoRoute,
    Position,
    Route,
    Router,
    RouterFailure,
    apart_m,
    decoded,
)
from agents.routes.local import LocalRouter
from support import LOCAL_ADDRESSES, run

DAY = datetime.date(2026, 12, 20)
LUTSEN = (-90.675, 47.647)
GRAND_MARAIS = (-90.334, 47.75)
BETWEEN = (-90.5, 47.70)
SHORE_ROAD = (-90.5, 47.706)


def recorded(name: str) -> dict[str, Any]:
    kept: dict[str, Any] = json.loads((Path(__file__).parent / "routes" / f"{name}.json").read_text(encoding="utf-8"))
    return kept


def replaying(name: str) -> httpx.MockTransport:
    """The recorded answer, for the recorded question and no other."""
    kept = recorded(name)

    def answer(request: httpx.Request) -> httpx.Response:
        assert (request.method, request.url.path, request.url.query) == ("POST", "/route", b"")
        assert json.loads(request.content) == kept["question"]
        return httpx.Response(kept["status"], json=kept["answer"])

    return httpx.MockTransport(answer)


def ask(
    transport: httpx.MockTransport, *places: Position, mode: str = "drive", avoid: tuple[Position, ...] = ()
) -> Route:
    async def work() -> Route:
        async with Router("http://router.test", DAY, transport=transport) as router:
            return await router.route(places, mode, avoid=avoid)

    return run(work())


def saying(body: Any, status: int = 200) -> httpx.MockTransport:
    return httpx.MockTransport(lambda _: httpx.Response(status, json=body))


# A route


def test_a_route_is_a_line_a_length_a_time_and_the_day_of_its_data() -> None:
    route = ask(replaying("drive"), LUTSEN, GRAND_MARAIS)
    assert route.distance_m == 28_726
    assert route.duration_minutes == 21
    assert route.data_date == DAY
    assert apart_m(route.line[0], LUTSEN) < 100
    assert apart_m(route.line[-1], GRAND_MARAIS) < 100
    assert max(route.gaps_m) < 100
    assert route.geojson() == {"type": "LineString", "coordinates": [list(point) for point in route.line]}


@pytest.mark.parametrize("name", ["drive", "walk", "through", "avoid"])
def test_the_line_is_as_long_as_the_router_says(name: str) -> None:
    """So the line was decoded whole, and in the right order."""
    asked = [(place["lon"], place["lat"]) for place in recorded(name)["question"]["locations"]]
    avoid = tuple((place["lon"], place["lat"]) for place in recorded(name)["question"].get("exclude_locations", ()))
    route = ask(replaying(name), *asked, mode="walk" if name == "walk" else "drive", avoid=avoid)
    drawn = sum(apart_m(a, b) for a, b in zip(route.line, route.line[1:], strict=False))
    assert drawn == pytest.approx(route.distance_m, rel=0.01)


def test_a_way_through_a_point_is_one_line() -> None:
    route = ask(replaying("through"), LUTSEN, BETWEEN, GRAND_MARAIS)
    assert len(recorded("through")["answer"]["trip"]["legs"]) == 2
    assert len(route.gaps_m) == 3
    assert all(a != b for a, b in zip(route.line, route.line[1:], strict=False))


def test_a_road_ruled_out_is_not_used() -> None:
    first = ask(replaying("drive"), LUTSEN, GRAND_MARAIS)
    other = ask(replaying("avoid"), LUTSEN, GRAND_MARAIS, avoid=(SHORE_ROAD,))
    assert min(apart_m(point, SHORE_ROAD) for point in first.line) < 1_000
    assert min(apart_m(point, SHORE_ROAD) for point in other.line) > 1_000
    assert other.distance_m > first.distance_m


def test_a_place_far_from_any_road_is_told_by_its_gap() -> None:
    """The router answers from the nearest road and says nothing of it."""
    route = ask(replaying("lake"), (-90.3, 47.55), GRAND_MARAIS)
    assert route.gaps_m[0] == pytest.approx(22_000, abs=1_000)
    assert route.gaps_m[1] < 100


def test_the_way_in_a_plan_runs_from_place_to_place() -> None:
    """So the ground between a place and its road is assessed too."""
    places = ((-90.3, 47.55), GRAND_MARAIS)
    route = ask(replaying("lake"), *places)
    line = route.joined(places)["coordinates"]
    assert (line[0], line[-1]) == (list(places[0]), list(places[1]))
    assert line[1:-1] == route.geojson()["coordinates"]
    assert route.joined((route.line[0], route.line[-1])) == route.geojson()


# No route, and no answer


@pytest.mark.parametrize(
    ("name", "places", "mode", "why"),
    [
        ("outside", ((-105, 39.7), GRAND_MARAIS), "drive", "no road the router knows is near one of the places"),
        ("too-far-to-walk", ((-93.265, 44.978), GRAND_MARAIS), "walk", "it is too far for this way of travelling"),
    ],
)
def test_no_way_is_an_answer(name: str, places: tuple[Position, ...], mode: str, why: str) -> None:
    with pytest.raises(NoRoute) as raised:
        ask(replaying(name), *places, mode=mode)
    assert str(raised.value) == why


@pytest.mark.parametrize("code", [170, 442])
def test_places_no_road_joins_have_no_way(code: int) -> None:
    with pytest.raises(NoRoute):
        ask(saying({"error_code": code}, 400), LUTSEN, GRAND_MARAIS)


def test_a_question_the_router_refuses_is_a_failure_and_not_no_way() -> None:
    with pytest.raises(RouterFailure, match="with its error 110"):
        ask(saying({"error_code": 110, "error": "near 47.647"}, 400), LUTSEN, GRAND_MARAIS)


def test_a_router_that_is_not_there_is_a_failure() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused at 47.647", request=request)

    with pytest.raises(RouterFailure) as raised:
        ask(httpx.MockTransport(refuse), LUTSEN, GRAND_MARAIS)
    assert "47" not in str(raised.value)


def _changed(change: Callable[[dict[str, Any]], object]) -> dict[str, Any]:
    body: dict[str, Any] = recorded("drive")["answer"]
    change(body["trip"])
    return body


@pytest.mark.parametrize(
    "body",
    [
        pytest.param([], id="not an object"),
        pytest.param({}, id="no trip"),
        pytest.param(_changed(lambda trip: trip.update(legs=[])), id="no legs"),
        pytest.param(_changed(lambda trip: trip["legs"].append(trip["legs"][0])), id="a leg too many"),
        pytest.param(_changed(lambda trip: trip.update(units="miles")), id="miles"),
        pytest.param(_changed(lambda trip: trip.update(status=1)), id="a status that is not found"),
        pytest.param(_changed(lambda trip: trip["summary"].pop("time")), id="no time"),
        pytest.param(_changed(lambda trip: trip["summary"].update(length=-1)), id="a length below nothing"),
        pytest.param(_changed(lambda trip: trip["legs"][0].update(shape="ylc{")), id="a line cut short"),
        pytest.param(_changed(lambda trip: trip["legs"][0].update(shape=None)), id="no line"),
    ],
)
def test_an_answer_that_is_not_a_route_is_a_failure(body: Any) -> None:
    with pytest.raises(RouterFailure):
        ask(saying(body), LUTSEN, GRAND_MARAIS)


def test_an_answer_that_is_not_json_is_a_failure() -> None:
    with pytest.raises(RouterFailure, match="not in JSON"):
        ask(httpx.MockTransport(lambda _: httpx.Response(502, text="<html>")), LUTSEN, GRAND_MARAIS)


def test_what_cannot_be_asked_is_refused_here() -> None:
    with pytest.raises(ValueError, match="two ends"):
        ask(saying({}), LUTSEN)
    with pytest.raises(ValueError, match="no more than 50"):
        ask(saying({}), LUTSEN, GRAND_MARAIS, avoid=(SHORE_ROAD,) * (MOST_AVOIDED + 1))


def test_every_mode_of_a_plan_has_a_way_to_be_asked(repository: Path) -> None:
    schema = json.loads((repository / "app/schemas/plan/plan.v1.schema.json").read_text(encoding="utf-8"))
    assert list(COSTING) == schema["$defs"]["leg"]["properties"]["mode"]["enum"]


# The encoded line


def test_an_encoded_line_is_read() -> None:
    # The example of the format's own description, in five decimals; the
    # router writes six, so each number is a tenth of what is given there.
    assert decoded("_p~iF~ps|U_ulLnnqC_mqNvxq`@") == [(-12.02, 3.85), (-12.095, 4.07), (-12.6453, 4.3252)]
    assert decoded("") == []


@pytest.mark.parametrize("shape", ["_p~iF", "_p~iF~ps", "_p iF~ps|U"])
def test_a_line_cut_short_or_misspelt_is_refused(shape: str) -> None:
    with pytest.raises(ValueError, match="line"):
        decoded(shape)


# The router on this machine

STAND_IN = """#!{python}
import http.server, json, sys
settings = json.load(open(sys.argv[2]))
port = int(settings["httpd"]["service"]["listen"].rsplit(":", 1)[1])
class Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{{}}")
    def log_message(self, *_):
        pass
http.server.HTTPServer(("127.0.0.1", port), Answer).serve_forever()
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    data = tmp_path / "routes"
    data.mkdir()
    (data / "tiles.tar").write_bytes(b"roads")
    settings = {
        "httpd": {"service": {"listen": "tcp://*:8002"}},
        "mjolnir": {"tile_extract": "/build/tiles.tar", "tile_dir": "/build/tiles"},
        "logging": {"type": "std_out"},
    }
    (data / "valhalla.json").write_text(json.dumps(settings), encoding="utf-8")
    (data / "routes.json").write_text(json.dumps({"state": "minnesota", "data_date": "2026-12-20"}), encoding="utf-8")
    return data


@pytest.fixture
def its_port(monkeypatch: pytest.MonkeyPatch) -> Iterator[int]:
    """The port the router will be given, let through the network guard."""
    port = free_port()
    monkeypatch.setattr(local, "free_port", lambda: port)
    LOCAL_ADDRESSES.add(("127.0.0.1", port))
    yield port
    LOCAL_ADDRESSES.discard(("127.0.0.1", port))


def service(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "service"
    path.write_text(text.format(python=sys.executable), encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_the_router_listens_on_this_machine_only_and_logs_nothing(folder: Path, tmp_path: Path) -> None:
    settings = LocalRouter(folder, service=tmp_path).settings(18002)
    assert settings["httpd"]["service"]["listen"] == "tcp://127.0.0.1:18002"
    assert settings["mjolnir"] == {"tile_extract": str(folder / "tiles.tar"), "tile_dir": ""}
    assert settings["logging"] == {"type": ""}


def test_the_router_runs_until_the_block_ends(folder: Path, tmp_path: Path, its_port: int) -> None:
    with LocalRouter(folder, service=service(tmp_path, STAND_IN)) as router:
        assert router.address == f"http://127.0.0.1:{its_port}"
        assert (router.state, router.data_date) == ("minnesota", DAY)
        assert httpx.get(f"{router.address}/status").status_code == 200
    with pytest.raises(httpx.ConnectError):
        httpx.get(f"{router.address}/status")


@pytest.mark.usefixtures("its_port")
def test_a_router_that_stops_as_it_starts_is_said(folder: Path, tmp_path: Path) -> None:
    broken = LocalRouter(folder, service=service(tmp_path, "#!{python}\nraise SystemExit(3)\n"))
    with pytest.raises(RuntimeError, match="with status 3"):
        broken.start()


@pytest.mark.parametrize("name", ["tiles.tar", "valhalla.json", "routes.json"])
def test_data_that_is_not_whole_says_how_to_build_it(folder: Path, tmp_path: Path, name: str) -> None:
    (folder / name).unlink()
    with pytest.raises(FileNotFoundError, match=r"build-routes\.sh"):
        LocalRouter(folder, service=tmp_path)


def test_a_router_that_is_not_installed_says_how_to_install_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("importlib.util.find_spec", lambda _: None)
    with pytest.raises(FileNotFoundError, match="--group router"):
        local.program()
