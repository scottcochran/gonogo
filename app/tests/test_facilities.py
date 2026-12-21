"""test_facilities.py: the facility sources, and the nearest help they give
(ADR 0031, 0050).

The structures data is read from a recording made near Leadville, Colorado:
its licence allows one. The open shelters are read from responses written by
hand: their terms do not, and no shelter was open when the service was asked.

No test calls a source.
"""

import copy
import datetime
import json
from collections.abc import Callable, Coroutine, Mapping
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

from agents.envelope import distances_m, within
from agents.graph import nearest
from agents.graph.services import Services
from agents.sources import facilities, recorder
from agents.sources.client import Client
from agents.sources.facilities import Listed
from agents.sources.fetch import Fetcher
from agents.sources.manners import Manners
from agents.sources.question import box_around
from agents.sources.registry import Registry, RegistryError, load_registry
from agents.sources.stores import MemoryCache, MemoryEvidence
from graphs import NOW, Clock, FakeAsker, narration, run_to_end, the_plan
from support import FakeTime, run
from test_graph import Setting, setting  # noqa: F401 - the fixture

STRUCTURES = "us-usgs-structures"
SHELTERS = "us-fema-open-shelters"
LAYERS = "https://carto.nationalmap.gov/arcgis/rest/services/structures/MapServer"


@pytest.fixture(scope="module")
def plan(repository: Path) -> dict[str, Any]:
    path = repository / "app" / "tests" / "scenarios" / "plans" / "leadville.json"
    found: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return found


@pytest.fixture(scope="module")
def table(repository: Path) -> dict[str, Any]:
    """The travel profile's distances, as admission returns them."""
    path = repository / "policy" / "bundle" / "gonogo" / "profiles" / "travel" / "emergency" / "data.yaml"
    found: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))["facilities"]
    return found


def ask(
    registry: Registry,
    source: str,
    answers: httpx.AsyncBaseTransport,
    areas: Mapping[str, Mapping[str, Any]],
    manners: Manners | None = None,
) -> Listed:
    time = FakeTime()

    async def work() -> Listed:
        async with Client("ops@gonogo.example", transport=answers, clock=time.clock, sleep=time.sleep) as client:
            fetcher = Fetcher(
                client,
                MemoryCache(),
                MemoryEvidence("s3://gonogo-evidence-test"),
                manners=manners,
                clock=time.clock,
                sleep=time.sleep,
            )
            return await facilities.ask(fetcher, registry[source], areas)

    return run(work())


def recorded(recordings: Path) -> httpx.MockTransport:
    return recorder.replay(recorder.load_all(recordings))


def by_hand(fixtures: Path, name: str) -> httpx.MockTransport:
    return recorder.replay([recorder.load(fixtures, SHELTERS, name)])


def collection(*features: Any, more: bool = False) -> httpx.Response:
    body: dict[str, Any] = {"type": "FeatureCollection", "features": list(features)}
    if more:
        body["properties"] = {"exceededTransferLimit": True}
    return httpx.Response(200, json=body)


def feature(name: Any, position: Any = (-106.3, 39.2), **more: Any) -> dict[str, Any]:
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": list(position)},
        "properties": {"name": name, **more},
    }


# The registry


def test_two_facility_sources_are_read_and_one_waits(registry: Registry) -> None:
    assert [source.id for source in registry.listed()] == [SHELTERS, STRUCTURES]
    lists = {source.id for source in registry.values() if source.facilities}
    assert lists - {source.id for source in registry.listed()} == {"osm-facilities"}, "it has no access yet"


def test_a_facility_source_reports_no_hazard(registry: Registry) -> None:
    for source in registry.listed():
        assert source.mapping is None
        assert source.domains == ()
        assert source not in registry.read()


def test_each_layer_lists_one_kind_and_every_kind_has_a_layer(registry: Registry) -> None:
    structures = registry[STRUCTURES].listing
    assert structures is not None
    assert [(address.removeprefix(LAYERS), kind) for address, kind in structures.layers] == [
        ("/49", "hospital"),
        ("/51", "station"),
        ("/53", "station"),
        ("/67", "station"),
    ]
    for source in registry.listed():
        assert source.listing is not None
        assert source.access is not None
        assert [address for address, _ in source.listing.layers] == list(source.access.addresses)
        assert {kind for _, kind in source.listing.layers} == set(source.facilities)


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (("      kind: hospital", "      kind: shelter"), "shelter is only in the listing"),
        (
            ("MapServer/49\n      kind", "MapServer/48\n      kind"),
            "MapServer/48 is not an address the source is asked at",
        ),
        (
            ("facilities: [hospital, station]", "facilities: [hospital, shelter, station]"),
            "shelter is only in facilities",
        ),
    ],
)
def test_a_listing_that_does_not_match_its_source_is_refused(
    tmp_path: Path, repository: Path, source_schema: Path, change: tuple[str, str], problem: str
) -> None:
    text = (repository / "sources" / f"{STRUCTURES}.yaml").read_text(encoding="utf-8")
    assert text.count(change[0]) == 1
    (tmp_path / f"{STRUCTURES}.yaml").write_text(text.replace(*change), encoding="utf-8")
    with pytest.raises(RegistryError) as refused:
        load_registry(tmp_path, source_schema)
    assert any(problem in one for one in refused.value.problems), refused.value.problems


def test_a_facility_source_may_not_also_report_hazards(tmp_path: Path, repository: Path, source_schema: Path) -> None:
    text = (repository / "sources" / f"{STRUCTURES}.yaml").read_text(encoding="utf-8")
    mapping = (repository / "sources" / "us-usgs-earthquakes.yaml").read_text(encoding="utf-8")
    (tmp_path / f"{STRUCTURES}.yaml").write_text(text + mapping[mapping.index("\nmapping:") :], encoding="utf-8")
    with pytest.raises(RegistryError):
        load_registry(tmp_path, source_schema)


# Reading a list


def test_the_structures_near_leadville_are_read_whole(
    registry: Registry, recordings: Path, plan: dict[str, Any], table: dict[str, Any]
) -> None:
    listed = ask(registry, STRUCTURES, recorded(recordings), nearest.areas(plan, table))
    assert listed.reached, listed.problem
    assert listed.fetched is not None
    assert [place["kind"] for place in listed.places].count("hospital") == 9
    assert [place["kind"] for place in listed.places].count("station") == 47
    for place in listed.places:
        assert set(place) == {"kind", "name", "location"}
        assert place["name"] == place["name"].strip() != ""
        assert place["location"]["type"] == "Point"
        longitude, latitude = place["location"]["coordinates"]
        assert round(longitude, 6) == longitude
        assert round(latitude, 6) == latitude


def test_each_layer_is_asked_about_its_own_kind_s_area(
    registry: Registry, plan: dict[str, Any], table: dict[str, Any]
) -> None:
    asked: list[tuple[str, str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append((request.url.path.removesuffix("/query")[-2:], request.url.params["geometry"]))
        assert request.url.params["outFields"] == "name"
        return collection()

    areas = nearest.areas(plan, table)
    listed = ask(registry, STRUCTURES, httpx.MockTransport(answer), areas)
    assert listed.reached
    assert listed.places == ()
    boxes = {kind: box_around(area) for kind, area in areas.items()}
    assert [layer for layer, _ in asked] == ["49", "51", "53", "67"]
    wide, near = (float(asked[0][1].split(",")[2]) - float(asked[0][1].split(",")[0])), None
    near = float(asked[1][1].split(",")[2]) - float(asked[1][1].split(",")[0])
    assert wide == pytest.approx(boxes["hospital"].east - boxes["hospital"].west, abs=1e-5)
    assert near == pytest.approx(boxes["station"].east - boxes["station"].west, abs=1e-5)
    assert wide > near, "a hospital may be farther off than a station"
    assert asked[1][1] == asked[2][1] == asked[3][1]


def test_a_kind_with_no_area_is_not_asked_about(registry: Registry, plan: dict[str, Any]) -> None:
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        return collection(feature("A hospital"))

    listed = ask(registry, STRUCTURES, httpx.MockTransport(answer), {"hospital": within(plan, 10_000)})
    assert [path.removesuffix("/query")[-2:] for path in asked] == ["49"]
    assert [place["kind"] for place in listed.places] == ["hospital"]
    nothing = ask(registry, SHELTERS, httpx.MockTransport(answer), {"hospital": within(plan, 10_000)})
    assert not nothing.reached
    assert len(asked) == 1


def test_a_layer_is_read_to_its_last_page(registry: Registry, plan: dict[str, Any]) -> None:
    offsets = []

    def answer(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params["resultOffset"])
        offsets.append(offset)
        if offset == 0:
            return collection(feature("First"), feature("Second"), more=True)
        return collection(feature("Third"))

    listed = ask(registry, STRUCTURES, httpx.MockTransport(answer), {"hospital": within(plan, 10_000)})
    assert offsets == [0, 2]
    assert [place["name"] for place in listed.places] == ["First", "Second", "Third"]


def test_a_layer_with_too_many_pages_is_not_a_list(registry: Registry, plan: dict[str, Any]) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        return collection(feature("One more"), more=True)

    listed = ask(
        registry, STRUCTURES, httpx.MockTransport(answer), {"hospital": within(plan, 10_000)}, Manners(max_pages=3)
    )
    assert not listed.reached
    assert listed.places == ()
    assert listed.problem is not None
    assert "more than 3 pages" in listed.problem


@pytest.mark.parametrize(
    ("record", "problem"),
    [
        (feature(None), "record 2 has no name"),
        (feature("   "), "record 2 has no name"),
        (feature(7), "record 2 has no name"),
        ({**feature("Somewhere"), "geometry": None}, "record 2 has no point on the globe"),
        (feature("Somewhere", (-106.3,)), "record 2 has no point on the globe"),
        (feature("Somewhere", (-106.3, 139.2)), "record 2 has no point on the globe"),
        (feature("Somewhere", ("-106.3", "39.2")), "record 2 has no point on the globe"),
        (
            {
                **feature("Somewhere"),
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
            },
            "record 2 has no point on the globe",
        ),
    ],
)
def test_one_record_that_cannot_be_read_fails_the_whole_list(
    registry: Registry, plan: dict[str, Any], record: dict[str, Any], problem: str
) -> None:
    """The place left out might be the nearest."""

    def answer(request: httpx.Request) -> httpx.Response:
        return collection(feature("A good one"), record)

    listed = ask(registry, STRUCTURES, httpx.MockTransport(answer), {"hospital": within(plan, 10_000)})
    assert not listed.reached
    assert listed.places == ()
    assert listed.problem is not None
    assert problem in listed.problem


def test_a_service_s_error_is_not_an_empty_list(registry: Registry, plan: dict[str, Any]) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"error": {"code": 400, "message": "Invalid or missing input parameters."}})

    listed = ask(registry, STRUCTURES, httpx.MockTransport(answer), {"hospital": within(plan, 10_000)})
    assert not listed.reached
    assert listed.problem is not None
    assert "Invalid or missing input parameters" in listed.problem


def test_a_name_s_spaces_are_made_plain(registry: Registry, plan: dict[str, Any]) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        return collection(feature("  Saint  Vincent\n Health "))

    listed = ask(registry, STRUCTURES, httpx.MockTransport(answer), {"hospital": within(plan, 10_000)})
    assert [place["name"] for place in listed.places] == ["Saint Vincent Health"]


# The open shelters


def test_open_shelters_are_listed(
    registry: Registry, fixtures: Path, plan: dict[str, Any], table: dict[str, Any]
) -> None:
    listed = ask(registry, SHELTERS, by_hand(fixtures, "open"), nearest.areas(plan, table))
    assert listed.reached, listed.problem
    assert [(place["kind"], place["name"]) for place in listed.places] == [
        ("shelter", "Invented Middle School Gymnasium"),
        ("shelter", "Invented County Fairgrounds Hall"),
    ]


def test_no_open_shelter_is_an_answer(
    registry: Registry, fixtures: Path, plan: dict[str, Any], table: dict[str, Any]
) -> None:
    listed = ask(registry, SHELTERS, by_hand(fixtures, "none"), nearest.areas(plan, table))
    assert listed.reached
    assert listed.places == ()
    assert listed.problem is None


def test_a_status_nobody_has_seen_fails_the_list(
    registry: Registry, fixtures: Path, plan: dict[str, Any], table: dict[str, Any]
) -> None:
    """A shelter that is not open must never be listed, and the first
    record with another word must be noticed (ADR 0050)."""
    listed = ask(registry, SHELTERS, by_hand(fixtures, "standby"), nearest.areas(plan, table))
    assert not listed.reached
    assert listed.places == ()
    assert listed.problem == "NotUnderstood: record 2 has a shelter_status the entry does not know: 'STANDBY'"


def test_the_shelters_may_not_be_recorded(registry: Registry, recordings: Path) -> None:
    licence = registry[SHELTERS].licence
    assert licence is not None
    assert licence.reading is not None
    assert licence.reading.store
    assert not licence.reading.redistribute
    assert not (recordings / SHELTERS).exists()
    with pytest.raises(PermissionError):
        run(recorder.record_places(registry[SHELTERS], "open", None, {}))  # type: ignore[arg-type]


# How far, and which


def test_distance_is_in_a_straight_line_from_the_nearest_part_of_the_destination() -> None:
    point = {"destination": [{"geometry": {"type": "Point", "coordinates": [-106.0, 39.0]}}]}
    north, east, there = distances_m(point, [[-106.0, 40.0], [-105.0, 39.0], [-106.0, 39.0]])
    assert north == pytest.approx(111_195, abs=5), "one degree of latitude"
    assert east == pytest.approx(86_415, abs=20), "one degree of longitude, at 39 north"
    assert there == 0
    ring = [[-106.1, 38.9], [-105.9, 38.9], [-105.9, 39.1], [-106.1, 39.1], [-106.1, 38.9]]
    area = {"destination": [{"geometry": {"type": "Polygon", "coordinates": [ring]}}]}
    inside, outside = distances_m(area, [[-106.05, 39.05], [-106.0, 40.0]])
    assert inside == 0
    assert outside == pytest.approx(111_195 * 0.9, abs=20), "from its northern edge"
    assert distances_m(point, []) == []


def test_the_area_asked_about_holds_everywhere_within_reach(plan: dict[str, Any], table: dict[str, Any]) -> None:
    areas = nearest.areas(plan, table)
    assert sorted(areas) == ["hospital", "shelter", "station"]
    box = box_around(areas["hospital"])
    longitude, latitude = plan["destination"][0]["geometry"]["coordinates"]
    assert latitude - box.south == pytest.approx(100 / 111.195, abs=0.01)
    assert box.north - latitude == pytest.approx(100 / 111.195, abs=0.01)
    assert box.east - longitude > box.north - latitude, "a degree of longitude is shorter"


def test_the_nearest_three_of_each_kind_are_reported_nearest_first(
    registry: Registry, recordings: Path, plan: dict[str, Any], table: dict[str, Any]
) -> None:
    listed = ask(registry, STRUCTURES, recorded(recordings), nearest.areas(plan, table))
    report = nearest.report(listed, registry[STRUCTURES], plan, table)
    assert report["reached"]
    assert [(place["kind"], place["name"], place["distance_m"]) for place in report["places"]] == [
        ("hospital", "Saint Vincent Health", 12797),
        ("hospital", "Aspen Valley Hospital", 38910),
        ("hospital", "CommonSpirit-Saint Anthony Summit Hospital", 53565),
        ("station", "Leadville Ranger Station", 12403),
        ("station", "Lake County Sheriff's Office", 13572),
        ("station", "Leadville Police Department", 13797),
    ]


def test_a_place_in_a_corner_of_the_box_is_not_listed(
    registry: Registry, recordings: Path, plan: dict[str, Any], table: dict[str, Any]
) -> None:
    """Boulder's hospital is in the box around 100 km, and 138 km away."""
    listed = ask(registry, STRUCTURES, recorded(recordings), nearest.areas(plan, table))
    boulder = [place for place in listed.places if place["name"] == "Boulder Community Health Hospital"]
    assert len(boulder) == 1
    far = {"hospital": {**table["hospital"], "max_distance_km": 1000}, "station": table["station"]}
    everything = nearest.report(listed, registry[STRUCTURES], plan, {**far})
    nearest_first = [place["distance_m"] for place in everything["places"] if place["kind"] == "hospital"]
    assert nearest_first == sorted(nearest_first)
    assert round(distances_m(plan, [boulder[0]["location"]["coordinates"]])[0]) == 137861
    alone = Listed(source=STRUCTURES, reached=True, fetched=NOW, places=tuple(boulder), problem=None)
    assert nearest.report(alone, registry[STRUCTURES], plan, table)["places"] == []


def test_a_list_that_did_not_answer_reports_no_place_and_says_why(
    registry: Registry, plan: dict[str, Any], table: dict[str, Any]
) -> None:
    silent = facilities.not_listed(SHELTERS, "no answer before the run's deadline")
    assert nearest.report(silent, registry[SHELTERS], plan, table) == {
        "id": SHELTERS,
        "reached": False,
        "places": [],
        "problem": "no answer before the run's deadline",
    }


def test_the_briefing_s_places_are_the_nearest_of_every_list(registry: Registry) -> None:
    def place(kind: str, name: str, metres: int) -> dict[str, Any]:
        return {"kind": kind, "name": name, "location": {"type": "Point", "coordinates": [0, 0]}, "distance_m": metres}

    first = {
        "id": STRUCTURES,
        "reached": True,
        "fetched": "2026-07-18T02:00:00Z",
        "places": [place("hospital", "B", 20), place("hospital", "D", 40), place("station", "S", 5)],
    }
    second = {
        "id": "osm-facilities",
        "reached": True,
        "fetched": "2026-07-17T02:00:00Z",
        "places": [place("hospital", "A", 10), place("hospital", "C", 30), place("shelter", "H", 7)],
    }
    silent = {"id": SHELTERS, "reached": False, "places": [], "problem": "it failed"}
    found = nearest.facilities([first, second, silent])
    assert [(one["kind"], one["name"], one["source"]) for one in found] == [
        ("hospital", "A", "osm-facilities"),
        ("hospital", "B", STRUCTURES),
        ("hospital", "C", "osm-facilities"),
        ("shelter", "H", "osm-facilities"),
        ("station", "S", STRUCTURES),
    ]
    assert found[0]["fetched"] == "2026-07-17T02:00:00Z"
    assert nearest.for_policy(found)[0] == {
        "kind": "hospital",
        "distance_m": 10,
        "source": "osm-facilities",
        "fetched": "2026-07-17T02:00:00Z",
    }
    assert nearest.lists([first, silent], registry) == [
        {
            "id": SHELTERS,
            "name": "Open shelters",
            "link": "https://gis.fema.gov/arcgis/rest/services/NSS/OpenShelters/MapServer",
            "kinds": ["shelter"],
            "reached": False,
        },
        {
            "id": STRUCTURES,
            "name": "National structures",
            "link": "https://carto.nationalmap.gov/arcgis/rest/services/structures/MapServer",
            "kinds": ["hospital", "station"],
            "reached": True,
            "fetched": "2026-07-18T02:00:00Z",
        },
    ]


# A whole run


def to_end(
    given: Setting, plan: dict[str, Any] | None = None
) -> Callable[[Services], Coroutine[Any, Any, dict[str, Any]]]:
    async def work(built: Services) -> dict[str, Any]:
        return await run_to_end(built, plan or the_plan(given.repository))

    return work


def near(given: Setting, *offsets: tuple[str, str, float]) -> Listed:
    """A list of places, each so many degrees north of the destination."""
    longitude, latitude = the_plan(given.repository)["destination"][0]["geometry"]["coordinates"][:2]
    places = tuple(
        {"kind": kind, "name": name, "location": {"type": "Point", "coordinates": [longitude, latitude + north]}}
        for kind, name, north in offsets
    )
    return Listed(source=STRUCTURES, reached=True, fetched=NOW, places=places, problem=None)


def test_a_run_with_no_list_names_the_lists_that_did_not_answer(setting: Setting) -> None:  # noqa: F811
    asker = setting.watch()
    end = setting.run(setting.model(), to_end(setting), asker=asker)
    plan = end["briefing"]["emergency_plan"]
    assert sorted(asker.listed) == [SHELTERS, STRUCTURES], "the lists that cover the United States"
    assert plan["facilities"] == []
    assert [(line["id"], line["reached"]) for line in plan["lists"]] == [(SHELTERS, False), (STRUCTURES, False)]
    assert "hospital" in end["emergency"]["missing"]
    assert not set(asker.listed) & set(asker.asked), "a list is not asked about hazards"
    assert not set(asker.listed) & {line["id"] for line in end["briefing"]["sources"]}, "nor is it in the ledger"


def test_a_hospital_within_reach_fills_that_part_of_the_emergency_plan(setting: Setting) -> None:  # noqa: F811
    lists = {STRUCTURES: near(setting, ("hospital", "Estes Park Health", 0.1), ("station", "A ranger station", 0.01))}
    asker = FakeAsker(lists=lists)
    end = setting.run(setting.model(narrate=[_said()]), to_end(setting), asker=asker)
    plan = end["briefing"]["emergency_plan"]
    assert [(one["kind"], one["name"], one["source"]) for one in plan["facilities"]] == [
        ("hospital", "Estes Park Health", STRUCTURES),
        ("station", "A ranger station", STRUCTURES),
    ]
    assert plan["facilities"][0]["distance_m"] == pytest.approx(11_120, abs=5)
    assert plan["facilities"][0]["fetched"] == "2026-07-18T02:00:00Z"
    assert "hospital" not in end["emergency"]["missing"]
    assert end["emergency"]["absent"] == ["shelter"]
    short = [one.get("element") for one in end["briefing"]["verdict"]["shortfalls"]]
    assert "hospital" not in short
    assert [(line["id"], line["reached"]) for line in plan["lists"]] == [(SHELTERS, False), (STRUCTURES, True)]


def test_each_list_is_asked_as_far_as_the_profile_allows(setting: Setting) -> None:  # noqa: F811
    asker = FakeAsker()
    end = setting.run(setting.model(narrate=[_said()]), to_end(setting), asker=asker)
    rows = end["admitted"]["emergency_plan"]["facilities"]
    plan = the_plan(setting.repository)
    for areas in asker.listed.values():
        assert sorted(areas) == sorted(rows)
        for kind, area in areas.items():
            assert area == within(plan, rows[kind]["max_distance_km"] * 1000)


def test_a_hospital_beyond_reach_is_not_listed(setting: Setting) -> None:  # noqa: F811
    asker = FakeAsker(lists={STRUCTURES: near(setting, ("hospital", "A far hospital", 3.0))})
    end = setting.run(setting.model(narrate=[_said()]), to_end(setting), asker=asker)
    assert end["briefing"]["emergency_plan"]["facilities"] == []
    assert "hospital" in end["emergency"]["missing"]


def test_a_list_that_has_not_answered_by_the_deadline_is_not_reached(setting: Setting) -> None:  # noqa: F811
    clock = Clock(NOW)
    asker = FakeAsker(hang=[STRUCTURES])
    watched = _Deadline(asker, clock)
    end = setting.run(setting.model(narrate=[_said()]), to_end(setting), asker=watched, clock=clock)  # type: ignore[arg-type]
    lists = {line["id"]: line["reached"] for line in end["briefing"]["emergency_plan"]["lists"]}
    assert lists == {SHELTERS: False, STRUCTURES: False}
    report = next(one for one in end["listed"] if one["id"] == STRUCTURES)
    assert report["problem"] == "no answer before the run's deadline"


def test_a_plan_abroad_has_no_list(setting: Setting) -> None:  # noqa: F811
    path = setting.repository / "app" / "tests" / "scenarios" / "plans" / "tulum.json"
    asker = FakeAsker()
    end = setting.run(setting.model(narrate=[_said()]), to_end(setting, json.loads(path.read_text())), asker=asker)
    assert asker.listed == {}
    assert end["briefing"]["emergency_plan"]["lists"] == []
    assert end["briefing"]["emergency_plan"]["facilities"] == []


class _Deadline:
    """An asker whose clock passes the run's deadline as the lists are asked."""

    def __init__(self, asker: FakeAsker, clock: Any) -> None:
        self._asker, self._clock = asker, clock
        self.asked = asker.asked

    async def ask(self, *given: Any) -> Any:
        return await self._asker.ask(*given)

    async def past(self, *given: Any) -> Any:
        return await self._asker.past(*given)

    async def places(self, *given: Any) -> Listed:
        self._clock.now += datetime.timedelta(hours=1)
        return await self._asker.places(*given)


def _said() -> dict[str, Any]:
    """A summary of a run that found nothing. With nothing to cite, its
    sentence is background, or release finds it uncited (ADR 0028)."""
    said = copy.deepcopy(narration("insufficient-information", [], []))
    said["sentences"][0]["background"] = True
    return said
