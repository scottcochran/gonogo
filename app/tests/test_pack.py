"""test_pack.py: the download pack (ADR 0037).

Packs are built from the briefing schema's own examples and the web app's
small basemap, and read back as a user's software would read them: the zip,
the PDF's tags, the GPX, the GeoJSON and the PMTiles.
"""

import copy
import datetime
import io
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Any

import pikepdf
import pytest
from defusedxml import ElementTree
from pmtiles.reader import MemorySource, Reader

from agents.graph.services import Documents
from agents.pack import words
from agents.pack.build import FALLBACK_NUMBERS, Limits, Pack, build
from agents.pack.document import html
from agents.pack.extract import count, cut, deepest
from agents.pack.routes import GPX
from agents.pack.stamp import CHECK_AGAIN, OSM, stamp
from agents.pack.withheld import for_the_pack
from agents.sources.registry import Registry

NOW = datetime.datetime(2026, 7, 18, 3, 0, tzinfo=datetime.UTC)
EXPIRES = datetime.datetime(2026, 7, 25, 2, 0, tzinfo=datetime.UTC)
EXAMPLES = ("assessed-do-not-proceed", "assessed-proceed", "emergency", "not-assessed")
# The box of the small basemap (web/tests/fixtures/basemap.pmtiles.json).
LEADVILLE = (-106.36, 39.21, -106.22, 39.30)
# In the examples, the one source whose terms forbid passing its results on.
WITHHELD = "us-nifc-fire-history"


@pytest.fixture(scope="session")
def basemap(repository: Path) -> Path:
    return repository / "web" / "tests" / "fixtures" / "basemap.pmtiles"


def example(repository: Path, name: str) -> dict[str, Any]:
    path = repository / "app" / "schemas" / "briefing" / "examples" / "v1" / "valid" / f"{name}.json"
    found: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return found


def made(briefing: dict[str, Any], registry: Registry, basemap: Path | None = None) -> Pack:
    return build(briefing, registry, Limits(max_zoom=15, max_tiles=2000), NOW, EXPIRES, basemap)


def files(pack: Pack) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(pack.data)) as archive:
        assert archive.testzip() is None
        return {name.split("/", 1)[1]: archive.read(name) for name in archive.namelist()}


# The pack


@pytest.mark.parametrize("name", EXAMPLES)
def test_every_kind_of_briefing_makes_a_whole_pack(
    name: str, repository: Path, registry: Registry, basemap: Path
) -> None:
    pack = made(example(repository, name), registry, basemap)
    held = files(pack)
    assert list(held) == ["READ-ME.txt", "briefing.pdf", "briefing.json", "routes.gpx", "routes.geojson", "map.pmtiles"]
    # The first line a reader sees (ADR 0037).
    assert held["READ-ME.txt"].decode().splitlines()[0] == CHECK_AGAIN.upper()
    assert "2026-07-25T02:00:00Z" in held["READ-ME.txt"].decode()
    briefing = json.loads(held["briefing.json"])
    assert Documents(repository / "app" / "schemas").faults("urn:gonogo:schema:briefing:v1", briefing) == []


def test_the_same_briefing_makes_the_same_pack(repository: Path, registry: Registry, basemap: Path) -> None:
    briefing = example(repository, "assessed-proceed")
    before = copy.deepcopy(briefing)
    assert made(briefing, registry, basemap).data == made(briefing, registry, basemap).data
    assert briefing == before


def test_without_a_basemap_the_pack_says_it_has_no_map(repository: Path, registry: Registry) -> None:
    held = files(made(example(repository, "assessed-proceed"), registry))
    assert "map.pmtiles" not in held
    assert "No map extract" in held["READ-ME.txt"].decode()


def test_the_web_app_s_pack_is_one_this_code_makes(repository: Path, registry: Registry, basemap: Path) -> None:
    """The web app's tests open a real pack, web/tests/fixtures/pack.zip. If
    the pack's form changes, this fails until the pack is written again, and
    then the web app's tests say whether the app can still open it. The PDF is
    not compared, for its bytes follow the fonts of the machine that made it,
    and the map is compared by what it says, for its index is compressed.

    To write it again: GONOGO_WRITE_FIXTURES=1 uv run pytest tests/test_pack.py
    """
    path = repository / "web" / "tests" / "fixtures" / "pack.zip"
    # Few tiles, so the file stays small.
    limits = Limits(max_zoom=15, max_tiles=40)
    pack = build(example(repository, "assessed-proceed"), registry, limits, NOW, EXPIRES, basemap)
    if os.environ.get("GONOGO_WRITE_FIXTURES"):
        path.write_bytes(pack.data)

    def said(name: str, held: bytes) -> Any:
        if name.endswith(".pdf"):
            return None
        if name.endswith(".pmtiles"):
            reader = Reader(MemorySource(held))
            header = reader.header()
            return reader.metadata(), [header[key] for key in ("min_zoom", "max_zoom", "addressed_tiles_count")]
        return held.decode()

    def told(data: bytes) -> list[Any]:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return [
                (each.filename, each.compress_type, said(each.filename, archive.read(each)))
                for each in archive.infolist()
            ]

    assert told(path.read_bytes()) == told(pack.data)


# What is left out


def test_a_source_that_may_not_be_passed_on_is_left_out_everywhere(
    repository: Path, registry: Registry, basemap: Path
) -> None:
    briefing = example(repository, "assessed-proceed")
    secret = next(f for f in briefing["findings"] if f["source"]["id"] == WITHHELD)
    assert "6 of the last 20" in briefing["summary"]["text"]
    pack = made(briefing, registry, basemap)
    held = files(pack)
    kept = json.loads(held["briefing.json"])
    for name in ("READ-ME.txt", "briefing.json", "routes.gpx", "routes.geojson"):
        assert secret["headline"] not in held[name].decode(), name
        # The summary tells the finding again in its own words.
        assert "6 of the last 20" not in held[name].decode(), name
    assert all(finding["source"]["id"] != WITHHELD for finding in kept["findings"])
    assert "summary" not in kept
    assert kept["notices"][-1] == {"key": "summary-withheld", "text": words.SUMMARY_LEFT_OUT}
    # The verdict is gonogo's own, and still counts it.
    assert kept["verdict"] == briefing["verdict"]
    # Named, with where to check.
    (left,) = pack.left
    assert (left.source, left.findings) == (WITHHELD, 1)
    assert left.name in held["READ-ME.txt"].decode() and left.link in held["READ-ME.txt"].decode()


def test_the_pdf_names_what_was_left_out_and_does_not_tell_it(repository: Path, registry: Registry) -> None:
    briefing = example(repository, "assessed-proceed")
    secret = next(f for f in briefing["findings"] if f["source"]["id"] == WITHHELD)
    kept, left = for_the_pack(briefing, registry)
    page = html(kept, briefing, left, stamp(briefing, NOW), FALLBACK_NUMBERS, [], False)
    assert secret["headline"] not in page and "6 of the last 20" not in page
    assert page.index("Not in this pack") < page.index(words.VERDICT_WORDS["proceed"])
    assert f"A finding from {left[0].name}, which is not in this pack" in page


def test_a_summary_stays_when_nothing_is_left_out(repository: Path, registry: Registry) -> None:
    briefing = example(repository, "assessed-proceed")
    briefing["findings"] = [f for f in briefing["findings"] if f["source"]["id"] != WITHHELD]
    kept, left = for_the_pack(briefing, registry)
    assert left == []
    assert kept == briefing


def test_emergency_points_and_gaps_follow_their_source(repository: Path, registry: Registry) -> None:
    briefing = example(repository, "assessed-proceed")
    plan = briefing["emergency_plan"]
    plan["facilities"][0]["source"] = WITHHELD
    plan["communications"]["gaps"][0]["source"] = "a-source-nobody-registered"
    kept, left = for_the_pack(briefing, registry)
    assert len(kept["emergency_plan"]["facilities"]) == len(plan["facilities"]) - 1
    assert len(kept["emergency_plan"]["communications"]["gaps"]) == len(plan["communications"]["gaps"]) - 1
    assert {each.source: (each.facilities, each.gaps) for each in left} == {
        WITHHELD: (1, 0),
        "a-source-nobody-registered": (0, 1),
    }


# The PDF


@pytest.mark.parametrize("name", EXAMPLES)
def test_the_pdf_is_tagged_for_screen_readers(name: str, repository: Path, registry: Registry) -> None:
    """PDF/UA-1's marks: tags, a language, a title that is shown, and the
    structure a reader moves by. veraPDF checks the whole profile by hand."""
    briefing = example(repository, name)
    with pikepdf.open(io.BytesIO(files(made(briefing, registry))["briefing.pdf"])) as document:
        root = document.Root
        assert bool(root.MarkInfo.Marked)
        assert str(root.Lang) == "en-US"
        assert bool(root.ViewerPreferences.DisplayDocTitle)
        with document.open_metadata() as metadata:
            assert metadata["pdfuaid:part"] == "1"
            assert metadata["dc:title"] == f"gonogo briefing, made {briefing['generated']}"
            assert CHECK_AGAIN in metadata["dc:description"]
            assert briefing["provenance"]["policy"]["digest"] in metadata["dc:description"]
        tags = list(_tags(root.StructTreeRoot))
    kinds = [kind for kind, _ in tags]
    assert {"H1", "H2", "L", "LI", "Table", "TH", "TD"} <= set(kinds)
    figures = [alt for kind, alt in tags if kind == "Figure"]
    assert figures and all(figures), "every drawing has words in its place"


def _tags(node: Any) -> list[tuple[str, str]]:
    """(tag, alternative text) for each element of the structure tree."""
    found = []
    if isinstance(node, pikepdf.Array):
        for each in node:
            found += _tags(each)
    elif isinstance(node, pikepdf.Dictionary):
        if "/S" in node:
            found.append((str(node.S).lstrip("/"), str(node.get("/Alt", ""))))
        if "/K" in node:
            found += _tags(node.K)
    return found


def test_every_page_carries_the_times_and_the_policy(repository: Path, registry: Registry) -> None:
    briefing = example(repository, "assessed-proceed")
    page = html(briefing, briefing, [], stamp(briefing, NOW), FALLBACK_NUMBERS, [], False)
    for part in ("check", "times", "digest"):
        assert f"string({part})" in page and f"string-set: {part} content()" in page
    assert re.search(rf'<p class="times">[^<]*{briefing["generated"]}[^<]*{briefing["valid_until"]}', page)
    assert re.search(rf'<p class="digest">[^<]*{briefing["provenance"]["policy"]["digest"]}', page)


def test_an_emergency_gives_the_numbers_first(repository: Path) -> None:
    briefing = example(repository, "emergency")
    page = html(briefing, briefing, [], stamp(briefing, NOW), [{"service": "Rescue", "number": "999"}], [], False)
    assert page.index("<strong>999</strong>") < page.index("<h2>Map</h2>")


def test_a_way_round_a_closure_names_it(repository: Path) -> None:
    """ADR 0053. A way that is lost says so too."""
    briefing = example(repository, "assessed-proceed")
    way, found = briefing["routes"]["egress"][0], briefing["findings"][0]
    way["avoids"], found["headline"] = [found["id"]], "Road <shut> at the bridge"

    def page() -> str:
        return html(briefing, briefing, [], stamp(briefing, NOW), FALLBACK_NUMBERS, [], False)

    assert "Goes round: Road &lt;shut&gt; at the bridge" in page()
    del way["avoids"]
    way["lost"] = True
    assert "Lost: a closure lies on it with no way round" in page()


def test_what_a_source_wrote_is_shown_as_text(repository: Path, registry: Registry) -> None:
    """Fetched text is data (ADR 0023): markup in it is never rendered."""
    briefing = example(repository, "assessed-proceed")
    briefing["findings"][0]["headline"] = '<img src="https://example.org/x.png"><script>x</script> & more'
    page = html(briefing, briefing, [], stamp(briefing, NOW), FALLBACK_NUMBERS, [], False)
    assert "<script" not in page and "https://example.org/x.png&quot;" in page
    held = files(made(briefing, registry))
    ElementTree.fromstring(held["routes.gpx"])


# The routes


def test_the_gpx_holds_the_routes_the_places_and_the_stamp(repository: Path, registry: Registry) -> None:
    briefing = example(repository, "assessed-proceed")
    root = ElementTree.fromstring(files(made(briefing, registry))["routes.gpx"])
    space = {"g": GPX}
    assert root.get("version") == "1.1"
    names = [each.text for each in root.findall("g:rte/g:name", space)]
    assert names == ["Way in", "Way in, alternate", "Way out", "Way out, alternate"]
    route = briefing["routes"]["ingress"][0]["geometry"]["coordinates"]
    points = root.findall("g:rte", space)[0].findall("g:rtept", space)
    assert [(float(p.attrib["lon"]), float(p.attrib["lat"])) for p in points] == [tuple(p[:2]) for p in route]
    marks = [each.text for each in root.findall("g:wpt/g:name", space)]
    assert "Hospital: Estes Park hospital" in marks
    about = root.findtext("g:metadata/g:desc", namespaces=space) or ""
    assert about.startswith(CHECK_AGAIN) and briefing["valid_until"] in about
    copyright_ = root.find("g:metadata/g:copyright", space)
    assert copyright_ is not None and copyright_.get("author") == OSM


def test_the_geojson_holds_every_layer_and_the_stamp(repository: Path, registry: Registry) -> None:
    briefing = example(repository, "assessed-proceed")
    document = json.loads(files(made(briefing, registry))["routes.geojson"])
    assert document["type"] == "FeatureCollection"
    assert {each["properties"]["layer"] for each in document["features"]} == {
        "area-assessed", "route", "place", "finding", "coverage-gap",
    }  # fmt: skip
    assert document["gonogo"]["valid_until"] == briefing["valid_until"]
    assert OSM in document["gonogo"]["attribution"]


# The map extract


def test_the_extract_goes_as_deep_as_its_tiles_allow() -> None:
    whole = deepest(LEADVILLE, 15, 2000)
    assert whole.zoom == 15 and whole.tiles <= 2000
    few = deepest(LEADVILLE, 15, 30)
    assert few.zoom < 15 and few.tiles <= 30
    assert sum(count(LEADVILLE, zoom) for zoom in range(few.zoom + 2)) > 30
    # A pack is never refused for its size: there is always a map.
    assert deepest((-179, -80, 179, 80), 15, 1).zoom == 0


def test_the_extract_is_a_basemap_the_app_can_read(basemap: Path, repository: Path, tmp_path: Path) -> None:
    mark = stamp(example(repository, "assessed-proceed"), NOW)
    into = tmp_path / "map.pmtiles"
    found = cut(basemap, LEADVILLE, 10, 2000, mark, into)
    assert found is not None and found.zoom == 10
    reader = Reader(MemorySource(into.read_bytes()))
    original = Reader(MemorySource(basemap.read_bytes()))
    header, metadata = reader.header(), reader.metadata()
    assert (header["min_zoom"], header["max_zoom"]) == (0, 10)
    assert header["tile_compression"] == original.header()["tile_compression"]
    assert reader.get(0, 0, 0) == original.get(0, 0, 0)
    assert "OpenStreetMap" in metadata["attribution"]
    assert metadata["gonogo"]["valid_until"] == mark.valid_until
    # The style reads the basemap's own layers.
    assert metadata["vector_layers"] == original.metadata()["vector_layers"]


def test_the_extract_says_the_zoom_it_reached(basemap: Path, repository: Path, tmp_path: Path) -> None:
    """The basemap is one region: away from it, only its low zooms reach."""
    mark = stamp(example(repository, "assessed-proceed"), NOW)
    away = cut(basemap, (2.2, 48.8, 2.4, 48.9), 12, 2000, mark, tmp_path / "away.pmtiles")
    assert away is not None and away.zoom < 12


# The words


def test_the_pdf_uses_the_web_app_s_words(repository: Path) -> None:
    """A briefing reads the same on paper as on screen."""
    source = (repository / "web" / "src" / "lib" / "briefing.ts").read_text(encoding="utf-8")

    def table(name: str) -> dict[str, str]:
        found = re.search(rf"const {name}[^=]*= \{{(.*?)\}}", source, re.DOTALL)
        assert found, name
        pairs = re.findall(r'(?:"([^"]+)"|(\w+)):\s*"([^"]*)"', found.group(1))
        return {quoted or plain: text for quoted, plain, text in pairs}

    for name in ("VERDICT_WORDS", "DOMAIN_WORDS", "STATUS_WORDS", "FACILITY_WORDS", "PROFILE_WORDS", "MODE_WORDS",
                 "ELEMENT_WORDS", "BLOCK_WORDS", "CONDITION_WORDS", "NO_SECOND_WAY_WORDS"):  # fmt: skip
        assert getattr(words, name) == table(name), name
    failure = table("FAILURE")
    assert (
        failure["word"],
        failure["sentence"],
        failure["notice"],
    ) == (words.FAILURE_WORD, words.FAILURE_SENTENCE, words.FAILURE_NOTICE)


def test_distances_and_times_read_as_the_web_app_s() -> None:
    assert [words.distance(m) for m in (60, 999, 16900)] == ["60 m", "999 m", "16.9 km (10.5 mi)"]
    assert [words.duration(m) for m in (31, 60, 95)] == ["31 min", "1 h", "1 h 35 min"]


def test_a_source_with_no_status_is_described_from_its_facts() -> None:
    reached = {"covered": True, "reached": True}
    assert words.status({"facts": {**reached, "reported": "nothing"}}) == words.STATUS_WORDS["empty"]
    assert words.status({"facts": {**reached, "reported": "findings"}}) == words.STATUS_WORDS["answered"]
    assert words.status({"facts": {**reached, "reached": False}}) == words.STATUS_WORDS["unreachable"]
    assert words.status({"facts": {**reached, "covered": False}}) == words.STATUS_WORDS["not-covered"]
    assert words.status({}) == words.STATUS_WORDS["link-only"]


def test_records_that_cannot_tell_of_a_risk_are_counted_in_words() -> None:
    assert words.left_out({}) == words.left_out({"facts": {"covered": True, "reached": True}}) == ""
    assert words.left_out({"facts": {"left_out": 1}}) == "1 record here cannot tell of a risk, and is not listed."
    assert words.left_out({"facts": {"left_out": 10}}) == "10 records here cannot tell of a risk, and are not listed."


def test_the_numbers_held_in_code_are_the_page_s_own(repository: Path) -> None:
    page = (repository / "web" / "index.html").read_text(encoding="utf-8")
    assert all(entry["number"] in page for entry in FALLBACK_NUMBERS)
