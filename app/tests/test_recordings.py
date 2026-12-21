"""test_recordings.py: every source that is read, end to end from what is committed.

The registry says which sources are read. Each must answer here twice, from
a recording or from a response written by hand: once with records, and once
saying there is nothing. Nothing calls a source (ADR 0022).

Three things are required of every such answer, whatever the adapter:

  - Every candidate passes the finding schema.
  - Every value has a row. A value with none would be Unknown in a briefing,
    and here it fails, naming the value (ADR 0022).
  - An answer with no record is "nothing", and one with records is not.
"""

import datetime
import json
from pathlib import Path
from typing import Any

import pytest

from agents.sources import recorder
from agents.sources.adapters.choose import ADAPTERS, adapter_for
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.registry import Registry
from support import WEEK, Checker, ask, box

CANDIDATE = "urn:gonogo:schema:finding:v1#/$defs/candidate"
FLORIDA = box(-83, 27, -80, 29)
# The days the forecasts recorded on 2026-12-16 are asked about.
THREE_DAYS = Window(
    start=datetime.datetime(2026, 12, 17, tzinfo=datetime.UTC), end=datetime.datetime(2026, 12, 20, tzinfo=datetime.UTC)
)
# Sources that may be recorded, and held no record when they were. The answer
# with records is written by hand, and the empty one is a recording.
NEVER_SEEN = {"us-nhc-outlooks"}

# The parameters that carry a key. No committed response holds one.
KEY_PARAMETERS = frozenset({"API_KEY"})

# What each committed case was asked: the envelope and the span of time. The
# first case of a source has records, and the second has none. A source
# with a page for every place it is asked about never has none.
QUESTIONS: dict[str, tuple[tuple[dict[str, Any], Window], tuple[dict[str, Any], Window] | None]] = {
    # One file holds every country. Portugal and Spain touch the first box,
    # and the second is in the middle of the Atlantic.
    "ca-travel-advice": ((box(-9.5, 36.5, -6.5, 40), WEEK), (box(-40, 30, -39, 31), WEEK)),
    # One list holds every event in the world, each with an outline of its own.
    # The first box touches an invented flood and drought, and the second, in
    # the middle of the Atlantic, nothing.
    "gdacs-alerts": ((box(-95.4, 16.9, -95, 18.5), WEEK), (box(-40, 30, -39, 31), WEEK)),
    # Two squares of the grid, with one monitor near both. The second box is
    # one square, where the air is good.
    "us-airnow": ((box(-105.3, 40.05, -105.2, 40.15), WEEK), (box(-100.9, 46.8, -100.8, 46.9), WEEK)),
    # Asked about the parks the box touches: Yellowstone and Grand Teton, and
    # then Arches, which had no alert.
    "us-nps-alerts": ((box(-111.2, 44.0, -110.4, 45.1), WEEK), (box(-109.6, 38.65, -109.5, 38.75), WEEK)),
    # One page for each country the box touches: Mexico City, in Mexico alone.
    "uk-fcdo-travel-advice": ((box(-99.3, 19.2, -99.0, 19.6), WEEK), None),
    # One file holds every advisory, and each is about the whole country.
    # The second box is in the middle of the Atlantic.
    "us-dhs-ntas": ((FLORIDA, WEEK), (box(-40, 30, -39, 31), WEEK)),
    # Two layers: where a storm may form, and the cones of those there are.
    "us-nhc-outlooks": ((box(-90, 25, -84, 31), WEEK), (FLORIDA, WEEK)),
    "us-nifc-wildfires": ((box(-108, 37, -104, 40), WEEK), (FLORIDA, WEEK)),
    # Asked about the areas of the zones the box touches: Cape Cod Bay is in
    # AN alone, and central Minnesota in MN.
    "us-nws-alerts": ((box(-70.4, 41.8, -70.2, 42.0), WEEK), (box(-94.5, 46, -94, 46.5), WEEK)),
    # Each box is inside one square, and so one point: snow at Duluth, and
    # nothing but clear sky at Tucson.
    "us-nws-forecast": (
        (box(-92.2, 46.8, -92.1, 46.9), THREE_DAYS),
        (box(-110.98, 32.05, -110.85, 32.2), THREE_DAYS),
    ),
    # Each state's feed is one list of every work zone in it, so the second
    # box is in the middle of the Atlantic. The first is the state's middle.
    "us-mn-work-zones": ((box(-95, 44.5, -93, 46), WEEK), (box(-40, 30, -39, 31), WEEK)),
    "us-wa-work-zones": ((box(-122.6, 47.2, -121.5, 48), WEEK), (box(-40, 30, -39, 31), WEEK)),
    "us-wi-work-zones": ((box(-89.8, 42.9, -88.9, 43.6), WEEK), (box(-40, 30, -39, 31), WEEK)),
    "us-nws-river-gauges": ((box(-93.5, 44.7, -92.8, 45.2), WEEK), (box(-40, 30, -39, 31), WEEK)),
    "us-usgs-earthquakes": (
        (box(-121, 32, -114, 37), Window(start=WEEK.start - (WEEK.end - WEEK.start), end=WEEK.end)),
        (FLORIDA, WEEK),
    ),
}


@pytest.fixture(scope="module")
def held(recordings: Path, fixtures: Path) -> tuple[recorder.Recording, ...]:
    return (*recorder.load_all(recordings), *recorder.load_all(fixtures))


def test_every_source_that_is_read_has_a_question_here(registry: Registry) -> None:
    assert sorted(QUESTIONS) == sorted(source.id for source in registry.read())


def test_every_committed_response_belongs_to_a_source_that_is_read(
    registry: Registry, held: tuple[recorder.Recording, ...]
) -> None:
    lists = {source.id for source in registry.listed()}
    past = {source.id for source in registry.counted()}
    assert {one.source for one in held} == set(QUESTIONS) | lists | past, (
        "test_facilities.py reads the lists, and test_history.py the records of the past"
    )


@pytest.mark.parametrize("source_id", sorted(QUESTIONS))
def test_an_answer_with_records_is_whole_and_valid_and_every_value_has_a_row(
    registry: Registry, held: tuple[recorder.Recording, ...], checker: Checker, outlines: Outlines, source_id: str
) -> None:
    envelope, window = QUESTIONS[source_id][0]
    answer = ask(registry[source_id], recorder.replay(held, KEY_PARAMETERS), envelope, window, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.findings
    assert not answer.nothing
    assert answer.unknown == ()
    assert len({finding["id"] for finding in answer.findings}) == len(answer.findings)
    for finding in answer.findings:
        assert checker.problems(CANDIDATE, finding) == [], finding["id"]
        assert finding["source"] == {"id": source_id, "tier": registry[source_id].tier}


@pytest.mark.parametrize("source_id", sorted(QUESTIONS))
def test_an_answer_with_no_record_is_the_source_saying_there_is_nothing(
    registry: Registry, held: tuple[recorder.Recording, ...], outlines: Outlines, source_id: str
) -> None:
    mapping = registry[source_id].mapping
    assert mapping is not None
    nothing = QUESTIONS[source_id][1]
    assert (nothing is None) == (mapping.nothing == "never"), "only a source that never says nothing has no such case"
    if nothing is None:
        return
    envelope, window = nothing
    answer = ask(registry[source_id], recorder.replay(held, KEY_PARAMETERS), envelope, window, outlines=outlines)
    assert answer.reached, answer.problem
    assert answer.nothing
    assert answer.findings == ()


def test_a_response_written_by_hand_is_for_a_source_that_may_not_be_recorded(
    registry: Registry, fixtures: Path, recordings: Path
) -> None:
    """A source is tested on one or the other, and its licence says which.
    One that has held no record yet is tested on both."""
    by_hand = {one.source for one in recorder.load_all(fixtures)}
    recorded = {one.source for one in recorder.load_all(recordings)}
    assert by_hand & recorded == NEVER_SEEN
    for source_id in by_hand - NEVER_SEEN:
        licence = registry[source_id].licence
        assert licence is not None
        assert licence.reading is not None
        assert not licence.reading.redistribute, f"{source_id} may be recorded, so it should be"


# The adapter is chosen by the pattern the entry names.


def test_every_source_that_is_read_has_an_adapter(registry: Registry) -> None:
    for source in registry.read():
        assert source.access is not None
        assert source.access.adapter in ADAPTERS, source.id


def test_every_pattern_the_schema_lists_has_an_adapter(source_schema: Path) -> None:
    schema = json.loads(source_schema.read_text(encoding="utf-8"))
    assert sorted(ADAPTERS) == sorted(schema["properties"]["access"]["properties"]["adapter"]["enum"])


def test_a_source_that_is_not_asked_is_refused(registry: Registry) -> None:
    with pytest.raises(ValueError, match="does not say how it is asked"):
        adapter_for(registry["us-cdc-health-alerts"], None)  # type: ignore[arg-type]
