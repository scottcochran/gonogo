"""test_history.py: the records of past years, and how they are counted
(ADR 0025, 0051).

The earthquake catalogue is read from recordings: its licence allows them.
The fires and the declared disasters are read from responses written by
hand, in the shape of real ones.

Counts are checked a second way. Each expected number was worked out by hand
from the response, or is worked out here by other code than the app's.

No test calls a source.
"""

import datetime
import json
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

from agents.sources import history, recorder
from agents.sources.answer import Answer
from agents.sources.client import Client
from agents.sources.fetch import Fetcher
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.registry import Registry, RegistryError, Source, load_registry
from agents.sources.stores import MemoryCache, MemoryEvidence
from support import Checker, FakeTime, box, run

QUAKES, FIRES, DISASTERS = "us-usgs-earthquake-history", "us-nifc-fire-history", "us-fema-disaster-declarations"
CANDIDATE = "urn:gonogo:schema:finding:v1#/$defs/candidate"
LEADVILLE = box(-106.7, 38.9, -106.0, 39.5)
LOS_ANGELES = box(-118.6, 33.8, -117.9, 34.4)


def day(year: int, month: int, number: int) -> datetime.datetime:
    return datetime.datetime(year, month, number, tzinfo=datetime.UTC)


NOW = day(2026, 12, 11)
# The dates every committed response was asked for.
SEPTEMBER = Window(start=day(2027, 9, 10), end=day(2027, 9, 14))


@pytest.fixture(scope="module")
def numbers(repository: Path) -> dict[str, Any]:
    """Policy's table, as the source plan returns it."""
    path = repository / "policy" / "bundle" / "gonogo" / "baselines" / "data.yaml"
    found: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return found


Asking = Callable[..., Answer]


@pytest.fixture(scope="module")
def ask(registry: Registry, outlines: Outlines, numbers: dict[str, Any]) -> Asking:
    def asking(
        source: str,
        answers: httpx.AsyncBaseTransport,
        envelope: dict[str, Any] = LEADVILLE,
        window: Window = SEPTEMBER,
        table: Mapping[str, Any] | None = None,
    ) -> Answer:
        time = FakeTime()

        async def work() -> Answer:
            async with Client("ops@gonogo.example", transport=answers, clock=time.clock, sleep=time.sleep) as client:
                fetcher = Fetcher(
                    client, MemoryCache(), MemoryEvidence("s3://test"), clock=time.clock, sleep=time.sleep
                )
                return await history.ask(fetcher, registry[source], envelope, window, table or numbers, outlines)

        return run(work())

    return asking


@pytest.fixture(scope="module")
def held(recordings: Path, fixtures: Path) -> httpx.MockTransport:
    """Every committed response, each to the exact request it was kept for."""
    return recorder.replay([*recorder.load_all(recordings), *recorder.load_all(fixtures)])


def answering(body: Any) -> httpx.MockTransport:
    return httpx.MockTransport(lambda _: httpx.Response(200, json=body))


def disaster(began: str, ended: str | None, kind: str = "Flood", **more: Any) -> dict[str, Any]:
    return {
        "state": "CO",
        "fipsCountyCode": "065",
        "designatedArea": "Lake (County)",
        "incidentType": kind,
        "incidentBeginDate": f"{began}T00:00:00.000Z",
        "incidentEndDate": f"{ended}T00:00:00.000Z" if ended else None,
        **more,
    }


def disasters(*records: Any, count: Any = None) -> httpx.MockTransport:
    listed = list(records)
    return answering(
        {"metadata": {"count": len(listed) if count is None else count}, "DisasterDeclarationsSummaries": listed}
    )


def fire(year: Any, acres: Any = 1000, kind: Any = "Wildfire", at: tuple[float, float] = (-106.3, 39.2)) -> Any:
    x, y = at
    ring = [[x, y], [x + 0.01, y], [x + 0.01, y + 0.01], [x, y]]
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "properties": {"FIRE_YEAR_INT": year, "GIS_ACRES": acres, "FEATURE_CA": kind},
    }


def collection(*features: Any) -> httpx.MockTransport:
    return answering({"type": "FeatureCollection", "features": list(features)})


def heads(answer: Answer) -> dict[str, str]:
    assert answer.reached, answer.problem
    return {found["category"]: found["headline"] for found in answer.findings}


# ---- The registry ------------------------------------------------------------------


def test_three_sources_are_records_of_the_past(registry: Registry) -> None:
    assert [source.id for source in registry.counted()] == [DISASTERS, FIRES, QUAKES]
    asked = {source.id for source in registry.asked() if "seasonal-and-historical" in source.domains}
    assert asked == {DISASTERS, FIRES, QUAKES}, "a source of that domain that is asked is counted"
    for source in registry.counted():
        assert source.mapping is None
        assert source.listing is None


def test_the_categories_an_entry_may_count_are_the_ones_policy_has_numbers_for(
    registry: Registry, numbers: dict[str, Any], repository: Path
) -> None:
    schema = json.loads((repository / "schema" / "source.schema.json").read_text(encoding="utf-8"))
    assert set(schema["$defs"]["counted"]["enum"]) == set(numbers)
    assert {one for source in registry.counted() for one in history.categories(source)} == set(numbers)
    for source in registry.counted():
        size = source.history.size if source.history else None
        if size is not None:
            assert size.number in numbers[history.categories(source)[0]]


@pytest.mark.parametrize(
    ("source", "change"),
    [
        (QUAKES, ("  since: {parameter: starttime}\n", "")),
        (QUAKES, ("domains: [seasonal-and-historical]", "domains: [hazards]")),
        (QUAKES, ("category: {value: Geo}", "category: {value: Health}")),
        (FIRES, ("time: year}", "time: epoch-ms}")),
        (DISASTERS, ("  records: DisasterDeclarationsSummaries\n", "")),
        (DISASTERS, ("  area: states", "  area: none")),
    ],
)
def test_an_entry_that_could_not_be_counted_is_refused(
    tmp_path: Path, repository: Path, source_schema: Path, source: str, change: tuple[str, str]
) -> None:
    text = (repository / "sources" / f"{source}.yaml").read_text(encoding="utf-8")
    assert text.count(change[0]) == 1
    (tmp_path / f"{source}.yaml").write_text(text.replace(*change), encoding="utf-8")
    with pytest.raises(RegistryError):
        load_registry(tmp_path, source_schema)


# ---- The committed responses ----------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "envelope", "levels"),
    [
        (QUAKES, LOS_ANGELES, {"Geo": ("Minor", "Unlikely")}),
        (FIRES, LEADVILLE, {"Fire": ("Minor", "Possible")}),
        (DISASTERS, LEADVILLE, {"Fire": ("Minor", "Unlikely"), "Met": ("Minor", "Possible")}),
    ],
)
def test_a_record_with_events_gives_one_valid_finding_for_each_category(
    ask: Asking,
    held: httpx.MockTransport,
    checker: Checker,
    registry: Registry,
    source: str,
    envelope: dict[str, Any],
    levels: dict[str, tuple[str, str]],
) -> None:
    answer = ask(source, held, envelope)
    assert answer.reached, answer.problem
    assert not answer.nothing
    assert {one["category"]: (one["severity"], one["certainty"]) for one in answer.findings} == levels
    for one in answer.findings:
        assert checker.problems(CANDIDATE, one) == []
        assert one["id"] == f"{source}-{one['category'].lower()}"
        assert (one["kind"], one["domain"]) == ("baseline", "seasonal-and-historical")
        assert (one["urgency"], one["response"]) == ("Future", "None")
        assert one["link"] == registry[source].link
        assert "expires" not in one


@pytest.mark.parametrize(
    ("source", "envelope"),
    [
        (QUAKES, LEADVILLE),
        (FIRES, box(-82.9, 35.4, -82.3, 35.8)),
        (DISASTERS, box(-98.0, 40.4, -97.9, 40.5)),
    ],
)
def test_a_record_with_no_event_here_is_the_source_saying_so(
    ask: Asking, held: httpx.MockTransport, source: str, envelope: dict[str, Any]
) -> None:
    answer = ask(source, held, envelope)
    assert answer.reached, answer.problem
    assert answer.nothing
    assert answer.findings == ()


def test_the_words_say_how_many_years_and_which(ask: Asking, held: httpx.MockTransport) -> None:
    assert heads(ask(QUAKES, held, LOS_ANGELES)) == {
        "Geo": "An earthquake of magnitude 5 or more happened here in 6 of the last 50 years"
    }
    assert heads(ask(FIRES, held)) == {
        "Fire": "A wildfire of 300 acres or more burned here in 4 of the 20 years to 2019, at any time of year"
    }
    assert heads(ask(DISASTERS, held)) == {
        "Fire": "A disaster was declared for a fire, in a county this plan touches, "
        "in 1 of the last 20 years, within 4 weeks of these dates",
        "Met": "A disaster was declared for a storm or a flood, in a county this plan touches, "
        "in 4 of the last 20 years, within 4 weeks of these dates",
    }


def test_the_earthquakes_counted_are_those_counted_another_way(
    ask: Asking, held: httpx.MockTransport, recordings: Path
) -> None:
    """The years between now and each earthquake, as whole birthdays passed."""
    body = json.loads(recorder.load(recordings, QUAKES, "los-angeles").body)
    ages = set()
    for one in body["features"]:
        properties, (x, y, *_) = one["properties"], one["geometry"]["coordinates"]
        when = datetime.datetime.fromtimestamp(properties["time"] / 1000, tz=datetime.UTC)
        age = NOW.year - when.year - ((NOW.month, NOW.day) < (when.month, when.day))
        if properties["mag"] >= 5 and -118.6 <= x <= -117.9 and 33.8 <= y <= 34.4 and age < 50:
            ages.add(age)
    said = re.search(r"in (\d+) of", heads(ask(QUAKES, held, LOS_ANGELES))["Geo"])
    assert said is not None
    assert int(said[1]) == len(ages) == 6


# ---- Which years --------------------------------------------------------------------------


def of(registry: Registry, source: str) -> Any:
    found: Source = registry[source]
    return history.history_of(found)


def test_a_season_is_the_plan_s_dates_widened_and_moved_back(registry: Registry, numbers: dict[str, Any]) -> None:
    years = history.years(of(registry, DISASTERS), numbers["Met"], SEPTEMBER, NOW)
    assert len(years.stretches) == 20
    assert years.stretches[0] == (day(2026, 8, 13), day(2026, 10, 12))
    assert years.stretches[-1] == (day(2007, 8, 13), day(2007, 10, 12))


def test_a_season_that_is_not_over_is_not_a_past_one(registry: Registry, numbers: dict[str, Any]) -> None:
    """A plan two weeks off: this year's dates, widened, have not all passed."""
    soon = Window(start=day(2026, 12, 25), end=day(2026, 12, 27))
    years = history.years(of(registry, DISASTERS), numbers["Met"], soon, NOW)
    assert years.stretches[0] == (day(2025, 11, 27), day(2026, 1, 24))


def test_a_plan_more_than_a_year_off_starts_from_the_last_season_that_has_passed(
    registry: Registry, numbers: dict[str, Any]
) -> None:
    far = Window(start=day(2028, 7, 1), end=day(2028, 7, 3))
    years = history.years(of(registry, DISASTERS), numbers["Met"], far, NOW)
    assert years.stretches[0] == (day(2026, 6, 3), day(2026, 7, 31))
    assert len(years.stretches) == 20


def test_the_29th_of_february_is_the_28th_in_other_years(registry: Registry, numbers: dict[str, Any]) -> None:
    leap = Window(start=day(2028, 3, 28), end=day(2028, 3, 28))
    years = history.years(of(registry, DISASTERS), numbers["Met"], leap, NOW)
    assert years.stretches[0][0] == day(2026, 2, 28)


def test_a_hazard_with_no_season_is_counted_over_whole_years(registry: Registry, numbers: dict[str, Any]) -> None:
    years = history.years(of(registry, QUAKES), numbers["Geo"], SEPTEMBER, NOW)
    assert years.stretches[0] == (day(2025, 12, 11), NOW)
    assert years.stretches[-1] == (day(1976, 12, 11), day(1977, 12, 11))
    assert len(years.stretches) == 50


def test_a_source_with_no_dates_is_counted_over_the_years_its_record_is_whole_for(
    registry: Registry, numbers: dict[str, Any]
) -> None:
    years = history.years(of(registry, FIRES), numbers["Fire"], SEPTEMBER, NOW)
    assert years.stretches[0] == (day(2019, 1, 1), day(2020, 1, 1))
    assert years.stretches[-1] == (day(2000, 1, 1), day(2001, 1, 1))
    assert len(years.stretches) == 20


# ---- What counts ---------------------------------------------------------------------------


def met(ask: Asking, *records: Any) -> str | None:
    said = heads(ask(DISASTERS, disasters(*records))).get("Met")
    return said and said.split("touches, ")[1].split(" years")[0]


def test_two_events_in_one_year_are_one_year(ask: Asking) -> None:
    assert met(ask, disaster("2020-09-01", "2020-09-02"), disaster("2020-09-20", "2020-09-21")) == "in 1 of the last 20"


@pytest.mark.parametrize(
    ("began", "ended", "counts"),
    [
        ("2020-08-12", "2020-08-13", True),  # Ends on the first day.
        ("2020-08-11", "2020-08-12", False),
        ("2020-10-11", "2020-10-20", True),
        ("2020-10-12", "2020-10-20", False),  # Begins as the stretch ends.
        ("2020-06-01", "2020-12-01", True),  # Lasts right through it.
        ("2006-09-01", "2006-09-02", False),  # Twenty-one years back.
        ("2007-09-01", "2007-09-02", True),
        ("2020-08-20", None, True),
        ("2020-08-01", None, False),  # No end: it lasted its first instant.
    ],
)
def test_an_event_counts_when_it_meets_the_season(ask: Asking, began: str, ended: str | None, counts: bool) -> None:
    assert (met(ask, disaster(began, ended)) is not None) == counts


@pytest.mark.parametrize(
    ("place", "counts"),
    [
        ({}, True),
        ({"fipsCountyCode": "000", "designatedArea": "Statewide"}, True),
        ({"fipsCountyCode": "013", "designatedArea": "Boulder (County)"}, False),
        ({"fipsCountyCode": "000", "designatedArea": "Southern Ute Indian Reservation"}, False),
    ],
)
def test_a_declaration_counts_in_its_county_or_its_whole_state(
    ask: Asking, place: dict[str, Any], counts: bool
) -> None:
    assert (met(ask, disaster("2020-09-01", "2020-09-02", **place)) is not None) == counts


def test_what_has_no_season_is_not_counted(ask: Asking) -> None:
    answer = ask(DISASTERS, disasters(disaster("2020-09-01", "2023-05-11", "Biological")))
    assert answer.nothing


@pytest.mark.parametrize(
    ("feature", "counts"),
    [
        (fire(2010), True),
        (fire(2010, acres=299.9), False),
        (fire(2010, acres=300), True),
        (fire(2010, acres=None, kind=None), True),  # Nobody said it was small.
        (fire(2010, kind="Prescribed Fire"), False),
        (fire(2010, at=(-100.0, 39.2)), False),
        (fire(1999), False),
        (fire(2020), False),
    ],
)
def test_a_fire_counts_by_its_year_its_size_its_kind_and_its_place(ask: Asking, feature: Any, counts: bool) -> None:
    assert bool(heads(ask(FIRES, collection(feature)))) == counts


@pytest.mark.parametrize(
    ("count", "severity", "certainty"),
    [
        (1, "Minor", "Unlikely"),
        (3, "Minor", "Unlikely"),
        (4, "Minor", "Possible"),
        (9, "Minor", "Possible"),
        (10, "Moderate", "Possible"),
        (20, "Moderate", "Possible"),
    ],
)
def test_the_first_band_a_count_reaches_gives_the_levels(
    ask: Asking, count: int, severity: str, certainty: str
) -> None:
    (found,) = ask(FIRES, collection(*[fire(2000 + number) for number in range(count)])).findings
    assert (found["severity"], found["certainty"]) == (severity, certainty)
    assert f"in {count} of the 20 years to 2019" in found["headline"]


def test_the_numbers_are_the_ones_given(ask: Asking, numbers: dict[str, Any]) -> None:
    """Nothing here is held in code: other numbers give another count, and
    another question."""
    asked: list[httpx.QueryParams] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params)
        return httpx.Response(200, json={"type": "FeatureCollection", "features": [fire(2012, 60), fire(2008, 60)]})

    row = {**numbers["Fire"], "years": 10, "min_acres": 50}
    found = heads(ask(FIRES, httpx.MockTransport(answer), table={**numbers, "Fire": row}))
    assert found["Fire"].startswith("A wildfire of 50 acres or more burned here in 1 of the 10 years to 2019")
    assert asked[0]["where"] == (
        "FIRE_YEAR_INT >= 2010 AND FIRE_YEAR_INT <= 2019 AND (GIS_ACRES >= 50 OR GIS_ACRES IS NULL)"
    )


# ---- What is asked --------------------------------------------------------------------------


def test_each_state_is_asked_once_and_the_counties_are_the_plan_s(ask: Asking) -> None:
    """A box over the border of Colorado and New Mexico."""
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["$filter"])
        return httpx.Response(200, json={"metadata": {"count": 0}, "DisasterDeclarationsSummaries": []})

    assert ask(DISASTERS, httpx.MockTransport(answer), box(-105.5, 36.9, -105.3, 37.1)).nothing
    since = "incidentBeginDate ge '2006-01-01T00:00:00.000Z'"
    assert sorted(asked) == [f"state eq 'CO' and {since}", f"state eq 'NM' and {since}"]


def test_a_layer_is_read_to_its_last_page(ask: Asking) -> None:
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["resultOffset"])
        first = len(asked) == 1
        body = {"type": "FeatureCollection", "features": [fire(2010 if first else 2011)]}
        return httpx.Response(200, json={**body, "properties": {"exceededTransferLimit": True}} if first else body)

    assert "in 2 of" in heads(ask(FIRES, httpx.MockTransport(answer)))["Fire"]
    assert asked == ["0", "1"]


# ---- What is not an answer --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "answers", "why"),
    [
        (DISASTERS, disasters(disaster("2020-09-01", None, "Meteor")), "no row for: 'Meteor'"),
        (DISASTERS, disasters(disaster("2020-09-01", "2020-08-01")), "ends before it began"),
        (DISASTERS, disasters({**disaster("2020-09-01", None), "incidentBeginDate": "2020"}), "is not a time"),
        (DISASTERS, disasters(disaster("2020-09-01", None), count=2), "1 records of 2"),
        (DISASTERS, disasters(disaster("2020-09-01", None, state="TX")), "is not about CO"),
        (DISASTERS, disasters("a word"), "is not a record"),
        (DISASTERS, answering([]), "does not say how many"),
        (FIRES, collection(fire("2010")), "is not a time"),
        (FIRES, collection(fire(2010, acres="large")), "is not a size"),
        (FIRES, collection({**fire(2010), "geometry": None}), "has no place"),
        (FIRES, answering({"error": {"code": 400, "message": "no"}}), "400 no"),
        (QUAKES, httpx.MockTransport(lambda _: httpx.Response(400)), ""),
    ],
)
def test_a_record_that_cannot_be_read_is_never_a_quiet_past(
    ask: Asking, source: str, answers: httpx.MockTransport, why: str
) -> None:
    answer = ask(source, answers)
    assert not answer.reached
    assert not answer.nothing
    assert answer.findings == ()
    assert why in (answer.problem or "")


def test_a_plan_that_touches_no_county_is_not_a_quiet_past(ask: Asking) -> None:
    answer = ask(DISASTERS, disasters(), box(-40, 30, -39, 31))
    assert not answer.reached
    assert "no county" in (answer.problem or "")


def test_the_two_that_may_not_be_passed_on_are_not_recorded(registry: Registry, recordings: Path) -> None:
    recorded = {one.source for one in recorder.load_all(recordings)}
    for source in (FIRES, DISASTERS):
        licence = registry[source].licence
        assert licence is not None
        assert licence.reading is not None
        assert not licence.reading.redistribute
        assert source not in recorded
