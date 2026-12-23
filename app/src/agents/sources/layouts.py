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

type Layout = Callable[[str, Mapping[str, Any], Any], list[dict[str, Any]]]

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


# The hours each time zone AirNow writes is from UTC. Its areas are in the
# United States and the territories. An abbreviation that is not here gives a
# reading with no time, and its headline still says the time as AirNow does.
_HOURS = {
    "AST": -4,
    "ADT": -3,
    "EST": -5,
    "EDT": -4,
    "CST": -6,
    "CDT": -5,
    "MST": -7,
    "MDT": -6,
    "PST": -8,
    "PDT": -7,
    "AKST": -9,
    "AKDT": -8,
    "HST": -10,
    "HDT": -9,
    "SST": -11,
    "CHST": 10,
}


def airnow(point: str, about: Mapping[str, Any], body: Any) -> list[dict[str, Any]]:
    """The readings AirNow gives for one point: the nearest monitor's for each
    pollutant, from within 50 miles.

    The answer is a list of readings, or an object that holds an error. "There
    are no observations available" is sent as an error too, and is no
    failure: no monitor is near. It gives no reading. Any other error is not
    an answer.

    The fields were first read from what others recorded, since AirNow
    describes them on pages that need an account. Its answers of 2026-12-23
    had the same fields.

    The headline says that the reading is preliminary, as AirNow asks, and
    gives its own value and words unaltered. It names the agency that
    reported the reading, which AirNow's terms ask to be credited first.
    """
    if isinstance(body, Mapping) and isinstance(body.get("WebServiceError"), list):
        said = [one.get("Message") if isinstance(one, Mapping) else None for one in body["WebServiceError"]]
        if said and all(isinstance(one, str) and _NONE_NEAR.match(one) for one in said):
            return []
        raise NotUnderstood(f"AirNow answered with an error: {said!r}")
    if not isinstance(body, list) or not body:
        raise NotUnderstood("AirNow's answer is not a list of readings")
    return [_reading(one) for one in body]


_NONE_NEAR = re.compile(r"(Error - )?There (are|is) no ")


def _reading(record: Any) -> dict[str, Any]:
    if not isinstance(record, Mapping) or not isinstance(record.get("parameterName"), str):
        raise NotUnderstood("a reading does not say what it is of")
    index, category = record.get("nowcastAQI"), record.get("aqiCategoryName")
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        index = None
    words = f"{record['parameterName']} air quality index {index}" if index is not None else ""
    words = words or f"{record['parameterName']} air quality index not given"
    if isinstance(category, str) and category.strip():
        words += f", {category}"
    place = [one.strip() for one in (record.get("siteName"), record.get("reportingAreaName")) if isinstance(one, str)]
    place = [one for one in dict.fromkeys(place) if one]
    if place:
        words += f", at {', '.join(place)}"
    day, hour, zone = (record.get(name) for name in ("dateObserved", "hourObserved", "localTimeZone"))
    if all(isinstance(one, str) and one.strip() for one in (day, hour, zone)):
        words += f", {day} {hour} {zone}"
    agency = record.get("reportingAgency")
    if isinstance(agency, str) and agency.strip():
        words += f", reported by {agency.strip()}"
    return {
        "place": place[-1] if place else None,
        # A reading with no value says nothing, whatever word is beside it.
        "category": category if index is not None else None,
        "observed": _observed(day, hour, zone),
        "headline": f"{words} (preliminary)",
    }


def _observed(day: Any, hour: Any, zone: Any) -> str | None:
    hours = _HOURS.get(zone.strip().upper()) if isinstance(zone, str) else None
    if hours is None:
        return None
    try:
        local = datetime.datetime.strptime(f"{day} {hour}", "%Y-%m-%d %H:%M")  # noqa: DTZ007 - the zone is next
    except ValueError as error:
        raise NotUnderstood(f"a reading's time is not a time: {day!r} {hour!r}") from error
    return local.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=hours))).isoformat()


LAYOUTS: Mapping[str, Layout] = {"us-airnow": airnow, "us-nws-forecast": nws_forecast}
