"""test_fieldmap.py: a record becomes the parts of a finding, in the four
ways an entry can say (ADR 0022). A level with no row is Unknown and is
counted; a record that cannot be a finding fails the answer."""

import dataclasses
from types import MappingProxyType
from typing import Any

import pytest

from agents.sources.fieldmap import Mapped, map_record
from agents.sources.reached import NotUnderstood
from agents.sources.registry import Band, FieldMap, Level, TimeField


def fixed(value: str) -> Level:
    return Level(value=value, field=None, table=None, bands=None)


def table(field: str, **rows: str) -> Level:
    return Level(value=None, field=field, table=MappingProxyType(rows), bands=None)


def bands(field: str, *each: tuple[float | None, str]) -> Level:
    return Level(
        value=None, field=field, table=None, bands=tuple(Band(below=below, level=level) for below, level in each)
    )


MAPPING = FieldMap(
    nothing="no-features",
    area="geometry",
    name="place",
    kind=fixed("incident"),
    domain="hazards",
    category="Geo",
    severity=bands("mag", (5, "Minor"), (6, "Moderate"), (7, "Severe"), (None, "Extreme")),
    urgency=fixed("Past"),
    certainty=table("status", automatic="Likely", reviewed="Observed"),
    response=fixed("None"),
    headline="title",
    link="url",
    issued=TimeField(field="updated", format="epoch-ms"),
    effective=TimeField(field="time", format="epoch-ms"),
    expires=None,
    records=None,
    mapper=None,
    code=None,
    code_list=None,
    zones=None,
    root=None,
)

RECORD: dict[str, Any] = {
    "mag": 5.01,
    "place": "10 km N of Ridgecrest, CA",
    "time": 1796774400000,
    "updated": 1796778000123,
    "url": "https://quakes.example/event/ci1",
    "status": "reviewed",
    "title": "M 5.0 - 10 km N of Ridgecrest, CA",
}


def mapped(mapping: FieldMap = MAPPING, **changed: Any) -> Mapped:
    return map_record(mapping, {**RECORD, **changed})


def without(field: str) -> dict[str, Any]:
    return {name: value for name, value in RECORD.items() if name != field}


def test_a_record_is_mapped_whole() -> None:
    assert mapped() == Mapped(
        parts={
            "kind": "incident",
            "domain": "hazards",
            "category": "Geo",
            "response": "None",
            "severity": "Moderate",
            "urgency": "Past",
            "certainty": "Observed",
            "headline": "M 5.0 - 10 km N of Ridgecrest, CA",
            "link": "https://quakes.example/event/ci1",
            "issued": "2026-12-09T01:00:00Z",
            "effective": "2026-12-09T00:00:00Z",
        },
        name="10 km N of Ridgecrest, CA",
        unknown=(),
    )


# Bands.


@pytest.mark.parametrize(
    ("magnitude", "severity"),
    [
        (-0.5, "Minor"),
        (2.5, "Minor"),
        (4.99, "Minor"),
        (5, "Moderate"),
        (5.99, "Moderate"),
        (6, "Severe"),
        (6.99, "Severe"),
        (7, "Extreme"),
        (9.5, "Extreme"),
    ],
)
def test_a_number_takes_the_first_band_it_is_below(magnitude: float, severity: str) -> None:
    result = mapped(mag=magnitude)
    assert result.parts["severity"] == severity
    assert result.unknown == ()


@pytest.mark.parametrize("magnitude", [None, "5.0", True, float("nan"), float("inf"), [5.0]])
def test_what_is_not_a_number_is_in_no_band(magnitude: Any) -> None:
    result = mapped(mag=magnitude)
    assert result.parts["severity"] == "Unknown"
    assert result.unknown == (f"severity: mag={magnitude!r}",)


def test_a_number_past_the_last_bound_is_in_no_band() -> None:
    """Bands with no unbounded last band leave the top open. A number there
    is Unknown: it is not given the highest level by default."""
    capped = dataclasses.replace(MAPPING, severity=bands("mag", (5, "Minor"), (6, "Moderate")))
    result = mapped(capped, mag=6.0)
    assert result.parts["severity"] == "Unknown"
    assert result.unknown == ("severity: mag=6.0",)


def test_a_field_that_is_not_there_gives_unknown() -> None:
    result = map_record(MAPPING, without("mag"))
    assert result.parts["severity"] == "Unknown"
    assert result.unknown == ("severity: mag=None",)


# Tables.


def test_a_value_with_no_row_is_unknown_and_never_guessed() -> None:
    result = mapped(status="deleted")
    assert result.parts["certainty"] == "Unknown"
    assert result.unknown == ("certainty: status='deleted'",)


@pytest.mark.parametrize("status", ["Reviewed", "reviewed ", "", None, True, 1.0, ["reviewed"]])
def test_a_value_is_matched_exactly_as_text(status: Any) -> None:
    assert mapped(status=status).parts["certainty"] == "Unknown"


def test_a_whole_number_is_matched_by_its_digits() -> None:
    levels = dataclasses.replace(MAPPING, severity=table("level", **{"1": "Minor", "3": "Severe"}))
    assert mapped(levels, level=3).parts["severity"] == "Severe"
    assert mapped(levels, level="3").parts["severity"] == "Severe"
    assert mapped(levels, level=2).parts["severity"] == "Unknown"
    assert mapped(levels, level=True).parts["severity"] == "Unknown"
    assert mapped(levels, level=3.0).parts["severity"] == "Unknown"


def test_every_level_missed_is_reported() -> None:
    result = mapped(mag=None, status="deleted")
    assert result.unknown == ("severity: mag=None", "certainty: status='deleted'")


# What a finding cannot do without.


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        pytest.param({"title": None}, "a record has no title", id="no headline"),
        pytest.param({"title": "   "}, "a record has no title", id="a headline of spaces"),
        pytest.param({"title": 5}, "a record has no title", id="a headline that is a number"),
        pytest.param({"url": None}, "a record has no url", id="no link"),
        pytest.param(
            {"url": "http://quakes.example/event/ci1"},
            "a record's url is not an https address",
            id="a link without TLS",
        ),
        pytest.param(
            {"url": "https://quakes.example/event/ci 1"},
            "a record's url is not an https address",
            id="a link with a space",
        ),
        pytest.param({"time": "2026-12-06"}, "a record's time is not a time: '2026-12-06'", id="a time as text"),
        pytest.param({"time": True}, "a record's time is not a time: True", id="a time that is a boolean"),
        pytest.param({"time": 1e30}, "a record's time is not a time", id="a time on no calendar"),
    ],
)
def test_a_record_that_cannot_be_a_finding_is_not_understood(changed: dict[str, Any], problem: str) -> None:
    with pytest.raises(NotUnderstood, match=problem):
        mapped(**changed)


def test_a_missing_headline_is_not_understood() -> None:
    with pytest.raises(NotUnderstood, match="a record has no title"):
        map_record(MAPPING, without("title"))


# What a finding can do without.


def test_a_time_the_record_does_not_give_is_left_out() -> None:
    result = mapped(updated=None)
    assert "issued" not in result.parts
    assert result.parts["effective"] == "2026-12-09T00:00:00Z"
    assert "expires" not in result.parts


@pytest.mark.parametrize("place", [None, "", "  ", 7])
def test_an_area_with_no_name_has_none(place: Any) -> None:
    assert mapped(place=place).name is None


def test_a_mapping_that_names_no_field_for_the_name_gives_none() -> None:
    assert mapped(dataclasses.replace(MAPPING, name=None)).name is None


def test_a_time_is_cut_to_the_second() -> None:
    assert mapped(updated=1796778000999).parts["issued"] == "2026-12-09T01:00:00Z"


# A link the mapping does not name, and a time written as text.


def test_a_mapping_that_names_no_field_for_the_link_gives_none() -> None:
    """The adapter then links the finding to the source's own link."""
    parts = mapped(dataclasses.replace(MAPPING, link=None)).parts
    assert "link" not in parts
    assert parts["headline"] == RECORD["title"]


WRITTEN = dataclasses.replace(MAPPING, effective=TimeField(field="time", format="rfc3339"))


@pytest.mark.parametrize(
    ("written", "effective"),
    [
        ("2026-12-11T14:30:00Z", "2026-12-11T14:30:00Z"),
        ("2026-12-11T08:30:00-06:00", "2026-12-11T14:30:00Z"),
        ("2026-12-11T14:30:00.987+00:00", "2026-12-11T14:30:00Z"),
    ],
)
def test_a_time_written_with_its_offset_is_read_into_utc(written: str, effective: str) -> None:
    assert mapped(WRITTEN, time=written).parts["effective"] == effective


@pytest.mark.parametrize("written", ["2026-12-11T14:30:00", "2026-12-11", "this morning", "", 1796774400000, True])
def test_a_time_with_no_offset_or_not_in_that_form_is_not_understood(written: Any) -> None:
    with pytest.raises(NotUnderstood, match="a record's time is not a time"):
        mapped(WRITTEN, time=written)


def test_a_written_time_the_record_does_not_give_is_left_out() -> None:
    assert "effective" not in mapped(WRITTEN, time=None).parts


READ_RESPONSE = dataclasses.replace(
    MAPPING, response=Level(value=None, field="action", table={"Evacuate": "Evacuate", "go": "Avoid"}, bands=None)
)


def test_a_response_is_the_tables_row_for_its_field() -> None:
    assert mapped(READ_RESPONSE, action="Evacuate").parts["response"] == "Evacuate"
    assert mapped(READ_RESPONSE, action="go").parts["response"] == "Avoid"


@pytest.mark.parametrize("action", ["Flee", "evacuate", None, 1])
def test_a_response_with_no_row_is_not_understood_and_never_guessed(action: Any) -> None:
    """Responses have no Unknown. Guessing one could read an order to
    evacuate as something milder."""
    with pytest.raises(NotUnderstood, match="a record's action is a response the entry has no row for"):
        mapped(READ_RESPONSE, action=action)


SLASHES = dataclasses.replace(MAPPING, effective=TimeField(field="time", format="utc-slashes"))


@pytest.mark.parametrize(
    ("written", "effective"),
    [
        ("2026/12/11 14:30", "2026-12-11T14:30:00Z"),
        (" 2026/12/11 14:30\n", "2026-12-11T14:30:00Z"),
        ("2027/01/01 00:00", "2027-01-01T00:00:00Z"),
    ],
)
def test_a_time_written_with_slashes_is_already_in_utc(written: str, effective: str) -> None:
    """The source says so. Nothing in the text does."""
    assert mapped(SLASHES, time=written).parts["effective"] == effective


@pytest.mark.parametrize(
    "written",
    [
        "2026-12-11T14:30:00Z",
        "2026/12/11",
        "2026/13/01 00:00",
        "2026/12/11 24:00",
        "11/12/2026 14:30",
        "",
        20261211,
        True,
    ],
)
def test_a_time_not_written_with_slashes_is_not_understood(written: Any) -> None:
    with pytest.raises(NotUnderstood, match="a record's time is not a time"):
        mapped(SLASHES, time=written)


def test_a_time_with_slashes_the_record_does_not_give_is_left_out() -> None:
    assert "effective" not in mapped(SLASHES, time=None).parts


PLAIN = dataclasses.replace(MAPPING, effective=TimeField(field="time", format="utc-plain"))


@pytest.mark.parametrize(
    ("written", "effective"),
    [
        ("2026-12-11T14:30:05", "2026-12-11T14:30:05Z"),
        (" 2027-01-01T00:00:00\n", "2027-01-01T00:00:00Z"),
    ],
)
def test_a_time_written_with_no_offset_is_in_utc_where_the_entry_says_so(written: str, effective: str) -> None:
    assert mapped(PLAIN, time=written).parts["effective"] == effective


@pytest.mark.parametrize(
    "written",
    ["2026-12-11T14:30:05Z", "2026-12-11T14:30:05+01:00", "2026-12-11", "2026-13-01T00:00:00", "", 20261211, True],
)
def test_a_time_with_an_offset_is_refused_where_the_entry_says_there_is_none(written: Any) -> None:
    """An offset means the source has changed how it writes its times."""
    with pytest.raises(NotUnderstood, match="a record's time is not a time"):
        mapped(PLAIN, time=written)


ROADS = dataclasses.replace(MAPPING, kind=table("road", shut="closure", narrow="incident"))


def test_a_kind_may_be_the_tables_row_for_a_field() -> None:
    assert mapped(ROADS, road="shut").parts["kind"] == "closure"
    assert mapped(ROADS, road="narrow").parts["kind"] == "incident"


@pytest.mark.parametrize("road", ["open", "", None, 4])
def test_a_kind_with_no_row_is_not_understood_and_never_guessed(road: Any) -> None:
    with pytest.raises(NotUnderstood, match="a record's road is a kind the entry has no row for"):
        mapped(ROADS, road=road)
