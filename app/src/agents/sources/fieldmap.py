"""fieldmap.py: turn one record of a source into the parts of a finding.

The entry says which field fills which part, in one of four ways (ADR 0022):

  a fixed value              every record is of kind "incident"
  a field                    the headline is the record's "title"
  a field with a table       a status of "reviewed" is certainty Observed
  a field with bands         a magnitude from 6 to 7 is severity Severe

This module applies them, and nothing else. There are no paths, patterns or
conditions: a field is the name of one property of the record. A source
whose records need more gets a named mapper, one function, when one first
does.

Two kinds of thing can be wrong with a record, and they are kept apart.

  A level the table cannot give. The value has no row, the number is in no
  band, or the field is not there. The level is Unknown, and the miss is
  reported, so it can be counted. It is never guessed (ADR 0019): Unknown is
  not low, and policy treats the finding as unsettled.

  A record that cannot be a finding. It has no headline, no link, or a time
  that is not a time. NotUnderstood is raised. Part of an answer is not an
  answer, so the adapter reports the source as not reached (ADR 0022).

The area is not a part this module fills: see resolvers.py.
"""

import datetime
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from agents.sources.clock import stamp
from agents.sources.reached import NotUnderstood
from agents.sources.registry import FieldMap, Level, TimeField

UNKNOWN = "Unknown"


@dataclass(frozen=True, slots=True)
class Mapped:
    """The parts of a finding one record gives, and each level it could not.

    `parts` holds the kind, domain, category, response, the three levels and
    the headline, the link where the mapping names a field for it, and
    whichever of the times the record has. `name`
    is the name of the area, if the record gives one.
    """

    parts: Mapping[str, str]
    name: str | None
    unknown: tuple[str, ...]


def _level(level: Level, record: Mapping[str, Any]) -> tuple[str, str | None]:
    """The level, and what was missed if it is Unknown for want of a row."""
    if level.value is not None:
        return level.value, None
    if level.field is None:
        raise ValueError("a level is a value, a table or bands; the registry loader sees to that")
    value = record.get(level.field)
    missed = f"{level.field}={value!r}"
    if level.table is not None:
        # A value is matched as text. A whole number is matched by its digits.
        key = value if isinstance(value, str) else str(value) if isinstance(value, int) else None
        if isinstance(value, bool) or key is None or key not in level.table:
            return UNKNOWN, missed
        return level.table[key], None
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return UNKNOWN, missed
    for band in level.bands or ():
        if band.below is None or value < band.below:
            return band.level, None
    return UNKNOWN, missed


def _named(part: str, level: Level, record: Mapping[str, Any]) -> str:
    """The kind or the response: fixed, or the table's row for a field. A
    value with no row is not understood. Neither list has an Unknown, and
    guessing one could read an order to evacuate, or a closed road, as
    something milder."""
    if level.value is not None:
        return level.value
    if level.field is None or level.table is None:
        raise ValueError(f"a {part} is a value or a table; the registry loader sees to that")
    value = record.get(level.field)
    if not isinstance(value, str) or value not in level.table:
        raise NotUnderstood(f"a record's {level.field} is a {part} the entry has no row for: {value!r}")
    return level.table[value]


def _text(field: str, record: Mapping[str, Any]) -> str:
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise NotUnderstood(f"a record has no {field}")
    return value


def _time(time: TimeField, record: Mapping[str, Any]) -> str | None:
    value = record.get(time.field)
    if value is None:
        return None
    if time.format == "rfc3339":
        return _written(time.field, value)
    if time.format == "utc-slashes":
        return _slashes(time.field, value)
    if time.format == "utc-plain":
        return _plain(time.field, value)
    if time.format != "epoch-ms":
        raise ValueError(f"no time format is named {time.format}")
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise NotUnderstood(f"a record's {time.field} is not a time: {value!r}")
    try:
        moment = datetime.datetime.fromtimestamp(value / 1000, tz=datetime.UTC)
    except (OverflowError, OSError, ValueError) as error:
        raise NotUnderstood(f"a record's {time.field} is not a time: {value!r}") from error
    return stamp(moment)


def _written(field: str, value: Any) -> str:
    """A time written as text with its offset, such as 2026-12-11T14:30:00Z,
    as the time in UTC. Text with no offset is not a time: it could be any."""
    try:
        if not isinstance(value, str) or "T" not in value:
            raise ValueError
        moment = datetime.datetime.fromisoformat(value)
        if moment.tzinfo is None:
            raise ValueError
        return stamp(moment)
    except (ValueError, OverflowError) as error:
        raise NotUnderstood(f"a record's {field} is not a time: {value!r}") from error


def _slashes(field: str, value: Any) -> str:
    """A time written as 2026/12/11 14:30, which its source says is in UTC."""
    try:
        if not isinstance(value, str):
            raise ValueError
        moment = datetime.datetime.strptime(value.strip(), "%Y/%m/%d %H:%M").replace(tzinfo=datetime.UTC)
    except ValueError as error:
        raise NotUnderstood(f"a record's {field} is not a time: {value!r}") from error
    return stamp(moment)


def _plain(field: str, value: Any) -> str:
    """A time written as 2026-12-11T14:30:00, from a source whose times are
    in UTC. One with an offset is refused: the source has changed."""
    try:
        if not isinstance(value, str):
            raise ValueError
        moment = datetime.datetime.strptime(value.strip(), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.UTC)
    except ValueError as error:
        raise NotUnderstood(f"a record's {field} is not a time: {value!r}") from error
    return stamp(moment)


def times(mapping: FieldMap, record: Mapping[str, Any]) -> dict[str, str]:
    """Whichever of the three times the record gives. Raises NotUnderstood
    for one that is not a time."""
    found = {}
    for part in ("issued", "effective", "expires"):
        time: TimeField | None = getattr(mapping, part)
        moment = _time(time, record) if time is not None else None
        if moment is not None:
            found[part] = moment
    return found


def map_record(mapping: FieldMap, record: Mapping[str, Any]) -> Mapped:
    """The parts of a finding that one record gives.

    Raises NotUnderstood if the record cannot be a finding.
    """
    parts: dict[str, str] = {
        "kind": _named("kind", mapping.kind, record),
        "domain": mapping.domain,
        "category": mapping.category,
    }
    parts["response"] = _named("response", mapping.response, record)
    unknown: list[str] = []
    for part in ("severity", "urgency", "certainty"):
        parts[part], missed = _level(getattr(mapping, part), record)
        if missed is not None:
            unknown.append(f"{part}: {missed}")

    parts["headline"] = _text(mapping.headline, record)
    if mapping.link is not None:
        link = _text(mapping.link, record)
        if not link.startswith("https://") or any(character.isspace() for character in link):
            raise NotUnderstood(f"a record's {mapping.link} is not an https address: {link!r}")
        parts["link"] = link

    parts.update(times(mapping, record))
    name = record.get(mapping.name) if mapping.name is not None else None
    return Mapped(
        parts=parts,
        name=name if isinstance(name, str) and name.strip() else None,
        unknown=tuple(unknown),
    )
