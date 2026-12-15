"""The api serves the built web app, with the headers in web/headers.json
on every response (ADR 0032, 0038)."""

import json
import shutil
from pathlib import Path
from typing import cast

import httpx
import pytest

from agents.runs.api import Runs, create
from agents.runs.serve import ROOT, basemap
from agents.runs.web import FOREVER, headers
from support import run

WEB = ROOT / "web"


@pytest.fixture
def web(tmp_path: Path) -> Path:
    """A built app in miniature, with the real headers."""
    shutil.copy(WEB / "headers.json", tmp_path / "headers.json")
    (tmp_path / "dist" / "assets").mkdir(parents=True)
    (tmp_path / "dist" / "index.html").write_text("<!doctype html><title>gonogo</title>", encoding="utf-8")
    (tmp_path / "dist" / "assets" / "index-abc123.js").write_text("export {};", encoding="utf-8")
    return tmp_path


def ask(web: Path, *requests: tuple[str, str]) -> list[httpx.Response]:
    """Each (method, path) asked of the api over a miniature build. The
    routes asked here never reach the runs."""
    api = create(cast(Runs, object()), web)

    async def asking() -> list[httpx.Response]:
        transport = httpx.ASGITransport(app=api)
        async with httpx.AsyncClient(transport=transport, base_url="http://gonogo") as http:
            return [
                await http.request(method, path, json={} if method == "POST" else None) for method, path in requests
            ]

    return run(asking())


def test_the_policy_allows_nothing_inline_and_nothing_from_elsewhere() -> None:
    policy = dict(
        part.strip().split(" ", 1) for part in headers(WEB)["Content-Security-Policy"].split(";") if part.strip()
    )
    assert policy["default-src"] == "'self'"
    assert policy["script-src"] == "'self'"
    assert policy["style-src"] == "'self'"
    assert policy["frame-ancestors"] == "'none'"
    assert policy["object-src"] == "'none'"
    assert not any("unsafe" in value or "*" in value or "http" in value for value in policy.values())


def test_the_app_is_served_with_the_headers(web: Path) -> None:
    [page] = ask(web, ("GET", "/"))
    assert page.status_code == 200
    assert "<title>gonogo</title>" in page.text
    for name, value in json.loads((web / "headers.json").read_text(encoding="utf-8")).items():
        assert page.headers[name] == value
    assert page.headers["Cache-Control"] == "no-cache"


def test_hashed_files_may_be_kept_and_the_page_is_checked_each_time(web: Path) -> None:
    asset, page = ask(web, ("GET", "/assets/index-abc123.js"), ("GET", "/index.html"))
    assert asset.status_code == 200
    assert asset.headers["Cache-Control"] == FOREVER
    assert page.headers["Cache-Control"] == "no-cache"


def test_the_api_s_own_answers_carry_the_headers_too(web: Path) -> None:
    [refused] = ask(web, ("POST", "/runs"))
    assert refused.status_code == 422
    assert refused.headers["Content-Security-Policy"] == headers(WEB)["Content-Security-Policy"]
    assert refused.headers["X-Frame-Options"] == "DENY"


def test_without_a_build_the_api_runs_and_says_so(web: Path, capsys: pytest.CaptureFixture[str]) -> None:
    shutil.rmtree(web / "dist")
    missing, refused = ask(web, ("GET", "/"), ("POST", "/runs"))
    assert missing.status_code == 404
    assert refused.status_code == 422
    assert "npm run build" in capsys.readouterr().err


def test_headers_must_be_names_and_values(tmp_path: Path) -> None:
    (tmp_path / "headers.json").write_text('{"X-Count": 3}', encoding="utf-8")
    with pytest.raises(ValueError, match="header names"):
        headers(tmp_path)


def test_the_basemap_is_served_a_range_at_a_time(tmp_path: Path) -> None:
    tiles = tmp_path / "basemap.pmtiles"
    tiles.write_bytes(bytes(range(256)) * 4)
    api = create(cast(Runs, object()), None, tiles)

    async def asking() -> list[httpx.Response]:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api), base_url="http://gonogo") as http:
            return [
                await http.get("/tiles/basemap.pmtiles", headers={"Range": "bytes=0-126"}),
                await http.get("/tiles/basemap.pmtiles", headers={"Range": "bytes=1000-1023"}),
            ]

    first, last = run(asking())
    assert first.status_code == 206
    assert first.content == bytes(range(127))
    assert first.headers["Content-Range"] == "bytes 0-126/1024"
    assert last.content == bytes(range(232, 256))


def test_with_no_basemap_the_route_says_where_to_get_one() -> None:
    api = create(cast(Runs, object()), None, None)

    async def asking() -> httpx.Response:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api), base_url="http://gonogo") as http:
            return await http.get("/tiles/basemap.pmtiles")

    missing = run(asking())
    assert missing.status_code == 404
    assert "get-basemap.sh" in missing.json()["detail"]


def test_the_basemap_must_be_outside_the_repository(tmp_path: Path) -> None:
    assert basemap({"GONOGO_BASEMAP": str(tmp_path / "b.pmtiles")}) == (tmp_path / "b.pmtiles").resolve()
    assert basemap({}) is None
    with pytest.raises(SystemExit, match="outside the repository"):
        basemap({"GONOGO_BASEMAP": str(ROOT / "web" / "tests" / "fixtures" / "basemap.pmtiles")})
