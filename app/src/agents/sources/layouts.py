"""layouts.py: the named layouts, one function for one source (ADR 0047).

A feature collection or a list says where its records are. A forecast does
not: it is one document about one point, with a list of periods inside, and
one period can hold two kinds of weather. A layout takes the records out of
such an answer, and lays each out as plain fields. The entry's mapping is
then applied to those fields like any other.

Like a mapper (mappers.py), a layout decides no level and leaves no record
out. Which values are quiet, and so are not findings, is in the entry, where
it is reviewed like policy. A document it cannot read raises NotUnderstood,
and the source is not reached.
"""

import datetime
import re
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlsplit

from agents.sources.reached import NotUnderstood

type Layout = Callable[[str, Mapping[str, Any], Mapping[str, Any]], list[dict[str, Any]]]

# One condition of an icon: its code, and the chance of it where there is one.
_CONDITION = re.compile(r"([a-z_]+)(?:,(\d{1,3}))?")


# The codes of what falls, or comes with what falls. The service states one
# chance of precipitation for a period, and it is about these.
_FALLS = frozenset(
    {
        "snow",
        "rain_snow",
        "rain_sleet",
        "snow_sleet",
        "fzra",
        "rain_fzra",
        "snow_fzra",
        "sleet",
        "rain",
        "rain_showers",
        "rain_showers_hi",
        "tsra",
        "tsra_sct",
        "tsra_hi",
    }
)


def _conditions(icon: Any, precipitation: Any) -> dict[str, int]:
    """The conditions an icon's address names, each with its chance.

    The address ends in one condition, or two when the weather changes part
    way through the period: .../icons/land/day/bkn/snow,20?size=medium. The
    number is the chance of it, in percent. One named twice keeps the higher
    chance.

    A condition with no number is not a certain one. The service leaves the
    number off when the chance is small: on 2026-12-16 an icon of "snow" alone
    was a chance of 14. So the chance of what falls is then the period's own.
    The service states no chance of fog, heat or a tornado, and one of those
    with no number is taken as forecast outright, which is the cautious way
    round, and so is what falls when the period gives no chance either.

    An icon that cannot be read gives itself as its condition. It then has
    no row in the entry's table, and its level is Unknown: not quiet, and
    not lost.
    """
    if not isinstance(icon, str) or not icon:
        return {"no icon": 100}
    value = precipitation.get("value") if isinstance(precipitation, Mapping) else None
    stated = round(value) if isinstance(value, int | float) and 0 <= value <= 100 else None
    parts = urlsplit(icon).path.split("/")
    when = next((index for index, part in enumerate(parts) if part in ("day", "night")), None)
    read = [_CONDITION.fullmatch(part) for part in parts[when + 1 :]] if when is not None else []
    found: dict[str, int] = {}
    for one in read:
        if one is None:
            return {icon: 100}
        code, number = one[1], one[2]
        if number is not None:
            chance = int(number)
        elif code in _FALLS and stated is not None:
            chance = stated
        else:
            chance = 100
        found[code] = max(found.get(code, 0), chance)
    return found or {icon: 100}


def nws_forecast(point: str, about: Mapping[str, Any], forecast: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The National Weather Service's forecast for one point.

    `about` is what the service says of the point: the nearest town is in
    it. `forecast` holds about fourteen periods, a day and a night for each
    of seven days. A period gives its weather in words, with no end to what
    they may be, and as an icon, from a list the service publishes at
    https://api.weather.gov/icons. The icon's code is what can be given a
    level. A period with two codes is two records.

    A period is named in the source's words from the day it was issued:
    "Today", "Tonight", "Thursday". Read the next morning, "Today" is wrong.
    So the day is written from the period's own start.
    """
    periods = forecast.get("periods")
    if not isinstance(periods, list) or not periods:
        raise NotUnderstood("the forecast has no list of periods")
    near = about.get("relativeLocation")
    near = near.get("properties") if isinstance(near, Mapping) else None
    near = near if isinstance(near, Mapping) else {}
    town = ", ".join(part for part in (near.get("city"), near.get("state")) if isinstance(part, str) and part.strip())
    records = []
    for number, period in enumerate(periods, 1):
        words = period.get("shortForecast") if isinstance(period, Mapping) else None
        if not isinstance(words, str) or not words.strip():
            raise NotUnderstood(f"period {number} of the forecast has no words")
        try:
            begins = datetime.datetime.fromisoformat(period["startTime"])
        except (KeyError, TypeError, ValueError) as error:
            raise NotUnderstood(f"period {number} of the forecast has no start") from error
        half = "day" if period.get("isDaytime") is True else "night"
        day = f"{begins:%A} {begins.day} {begins:%B}, {half}"
        latitude, _, longitude = point.partition(",")
        for condition, chance in _conditions(period.get("icon"), period.get("probabilityOfPrecipitation")).items():
            records.append(
                {
                    "place": town or None,
                    "condition": condition,
                    "chance": chance,
                    "start": period["startTime"],
                    "end": period.get("endTime"),
                    "updated": forecast.get("updateTime"),
                    "headline": f"{town}, {day}: {words.strip()}" if town else f"{day}: {words.strip()}",
                    "link": f"https://forecast.weather.gov/MapClick.php?lat={latitude}&lon={longitude}",
                }
            )
    return records


LAYOUTS: Mapping[str, Layout] = {"us-nws-forecast": nws_forecast}
