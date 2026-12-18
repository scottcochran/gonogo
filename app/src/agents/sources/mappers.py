"""mappers.py: the named mappers, one function for one source, or for one
published format that several sources use (ADR 0022).

An entry fills a part of a finding from one field of a record, as it stands.
Some sources' records need more than that: the field is inside another, or
two layers call the same thing by two names, or the record holds a position
as two numbers and no geometry. Such a source names a mapper here.

A mapper prepares a record. It is given the record and its geometry, and
gives back plain fields and a geometry. The entry's mapping is then applied
to those fields like any other. So a mapper decides no level: the tables and
the bands stay in the entry, where they are reviewed like policy.

A mapper keeps every record. It has no way to set one aside. A record it
cannot read at all raises NotUnderstood, and the source is not reached.

Each mapper is tested on a recording of its source, or on a response written
by hand in the same shape where the licence does not allow a recording.
"""

import math
from collections.abc import Callable, Mapping
from typing import Any

from agents.sources.reached import NotUnderstood

type Prepared = tuple[Mapping[str, Any], Any]
type Mapper = Callable[[Mapping[str, Any], Any], Prepared]


def _first(record: Mapping[str, Any], *names: str) -> Any:
    """The first of these fields that holds anything."""
    for name in names:
        value = record.get(name)
        if value is not None:
            return value
    return None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return value


_FIRE_WORDS = {"WF": "wildfire", "RX": "prescribed fire", "CX": "complex of fires"}


def wildfires(record: Mapping[str, Any], geometry: Any) -> Prepared:
    """One wildfire, from either layer of the Fire Center's service.

    The layer of incidents and the layer of perimeters hold the same facts
    under different names: IncidentName in one, poly_IncidentName and
    attr_IncidentName in the other. This gives both the same fields.

    The size is the one the incident reports. Where it reports none, a
    perimeter's drawn area stands in. The size at discovery never does: a
    fire may have grown since, and Unknown says so where a small number
    would not.

    Neither layer gives a fire a page of its own or words of its own, so the
    headline is put together here from the name, the type, the size and the
    containment.
    """
    name = _first(record, "IncidentName", "attr_IncidentName", "poly_IncidentName")
    if not isinstance(name, str) or not name.strip():
        raise NotUnderstood("a wildfire record has no name")
    acres = _number(_first(record, "IncidentSize", "attr_IncidentSize", "poly_GISAcres"))
    contained = _number(_first(record, "PercentContained", "attr_PercentContained"))
    kind = _first(record, "IncidentTypeCategory", "attr_IncidentTypeCategory")
    headline = f"{name.strip()}: {_FIRE_WORDS.get(kind, 'fire')}"
    if acres is not None:
        headline += f", {acres:,.0f} acres"
    if contained is not None:
        headline += f", {contained:g}% contained"
    fields = {
        "headline": headline,
        "place": _first(record, "IncidentShortDescription", "attr_IncidentShortDescription"),
        "acres": acres,
        "discovered": _first(record, "FireDiscoveryDateTime", "attr_FireDiscoveryDateTime"),
        "modified": _first(record, "ModifiedOnDateTime_dt", "attr_ModifiedOnDateTime_dt"),
    }
    return fields, geometry


# The service's flood categories, in words a person reads. A category that is
# not here is shown as the service writes it.
_GAUGE_WORDS = {
    "no_flooding": "no flooding",
    "action": "near flood stage",
    "minor": "minor flooding",
    "moderate": "moderate flooding",
    "major": "major flooding",
    "not_defined": "no flood stage is defined",
    "obs_not_current": "no current reading",
    "out_of_service": "out of service",
}


def river_gauges(record: Mapping[str, Any], geometry: Any) -> Prepared:
    """One river gauge of the National Water Prediction Service.

    What a finding needs is inside other fields: the flood category and its
    time are in status.observed. The position is two numbers, and the gauge's
    page is made from its identifier.

    Only what is observed is read. The forecast category is not, yet.
    """
    identifier, name = record.get("lid"), record.get("name")
    if not isinstance(identifier, str) or not identifier.isascii() or not identifier.isalnum():
        raise NotUnderstood("a gauge has no identifier")
    if not isinstance(name, str) or not name.strip():
        raise NotUnderstood(f"gauge {identifier} has no name")
    status = record.get("status")
    observed = status.get("observed") if isinstance(status, Mapping) else None
    category = observed.get("floodCategory") if isinstance(observed, Mapping) else None
    time = observed.get("validTime") if isinstance(observed, Mapping) else None
    # The service writes the first day of the year 1 where it has no time.
    if isinstance(time, str) and time.startswith("0001-"):
        time = None
    words = _GAUGE_WORDS.get(category) if isinstance(category, str) else None
    if words is None:
        words = category.replace("_", " ") if isinstance(category, str) and category else "no reading"
    fields = {
        "name": name,
        "category": category,
        "observed": time,
        "headline": f"{name.strip()}: {words}",
        "link": f"https://water.noaa.gov/gauges/{identifier}",
    }
    longitude, latitude = record.get("longitude"), record.get("latitude")
    if longitude is None or latitude is None:
        return fields, None
    return fields, {"type": "Point", "coordinates": [longitude, latitude]}


def ca_travel_advice(record: Mapping[str, Any], geometry: Any) -> Prepared:
    """One country's advice from Global Affairs Canada.

    The words, the page and the time are inside other fields. The level is a
    number from 0 to 3, and a flag says that some region of the country has
    advice of its own. The file gives neither that region nor its level, so
    the two are written as one value, such as "1" or "1-regional", and the
    entry's table decides what each means.
    """
    code = record.get("country-iso")
    english = record.get("eng")
    english = english if isinstance(english, Mapping) else {}
    name = _first(english, "name") or record.get("country-eng")
    if not isinstance(name, str) or not name.strip():
        raise NotUnderstood(f"the advice for {code!r} names no country")
    slug = english.get("url-slug")
    if not isinstance(slug, str) or not slug or not all(part.isalnum() for part in slug.split("-")):
        raise NotUnderstood(f"the advice for {name} has no page")
    words = english.get("advisory-text")
    state = record.get("advisory-state")
    level = None
    if isinstance(state, int) and not isinstance(state, bool):
        level = f"{state}-regional" if record.get("has-regional-advisory") == 1 else str(state)
    published = record.get("date-published")
    seconds = _number(published.get("timestamp")) if isinstance(published, Mapping) else None
    fields = {
        "code": code,
        "name": name,
        "level": level,
        "headline": f"{name.strip()}: {words.strip()}" if isinstance(words, str) and words.strip() else None,
        "link": f"https://travel.gc.ca/destinations/{slug}",
        "published": seconds * 1000 if seconds is not None else None,
    }
    return fields, geometry


def uk_travel_advice(record: Mapping[str, Any], geometry: Any) -> Prepared:
    """One place's advice from the United Kingdom's Foreign, Commonwealth
    and Development Office.

    The place's name is inside two other fields, and the page is given as a
    path. The level is a list: no warning, or one or more of four, against
    all travel or all but essential travel, to the whole country or to parts
    of it. The list is written as one value, its warnings in the order of
    the alphabet with a plus sign between them, or "none". The entry's table
    decides what each means.
    """
    details = record.get("details")
    details = details if isinstance(details, Mapping) else {}
    country = details.get("country")
    country = country if isinstance(country, Mapping) else {}
    name = country.get("name")
    if not isinstance(name, str) or not name.strip():
        raise NotUnderstood("the advice names no country")
    path = record.get("base_path")
    start = "/foreign-travel-advice/"
    if (
        not isinstance(path, str)
        or not path.startswith(start)
        or not all(part.isascii() and part.isalnum() for part in path.removeprefix(start).split("-"))
    ):
        raise NotUnderstood(f"the advice for {name} has no page")
    warnings = details.get("alert_status")
    level = None
    if isinstance(warnings, list) and all(isinstance(one, str) and one.strip() for one in warnings):
        level = "+".join(sorted(set(warnings))) or "none"
    fields = {
        "slug": country.get("slug"),
        "name": name,
        "level": level,
        "headline": record.get("title"),
        "link": f"https://www.gov.uk{path}",
        "updated": record.get("public_updated_at"),
    }
    return fields, geometry


# Where the Weather Service's alerts name a zone, before its kind and code.
_ZONES = "https://api.weather.gov/zones/"


def nws_alerts(record: Mapping[str, Any], geometry: Any) -> Prepared:
    """One alert from the National Weather Service.

    An alert draws its own area, or names the zones it is about, as the
    addresses of their outlines. The zones are written as their kind and
    code, such as forecast/MNZ060, which is how the outlines kept in the
    repository are named (ADR 0043). The levels are the alert's own, in the
    vocabulary findings use; the entry's tables still decide what each is.

    The headline is the alert's, or its event and the area it names when it
    gives none. The end is when the hazard ends, or when the alert expires
    if it does not say.
    """
    event = record.get("event")
    if not isinstance(event, str) or not event.strip():
        raise NotUnderstood("an alert names no event")
    named = record.get("affectedZones")
    if not isinstance(named, list):
        raise NotUnderstood(f"the {event} names no list of zones")
    zones = []
    for address in named:
        if not isinstance(address, str) or not address.startswith(_ZONES):
            raise NotUnderstood(f"the {event} names a zone that is not the Weather Service's: {address!r}")
        kind, _, code = address.removeprefix(_ZONES).partition("/")
        if kind not in ("forecast", "fire", "county") or len(code) != 6 or not code.isascii() or not code.isalnum():
            raise NotUnderstood(f"the {event} names a zone this client does not know: {address!r}")
        zones.append(f"{kind}/{code}")
    place = record.get("areaDesc")
    headline = record.get("headline")
    if not isinstance(headline, str) or not headline.strip():
        headline = f"{event}: {place}" if isinstance(place, str) and place.strip() else event
    fields = {
        "zones": zones,
        "area": place,
        "event": event,
        "severity": record.get("severity"),
        "urgency": record.get("urgency"),
        "certainty": record.get("certainty"),
        "response": record.get("response"),
        "headline": headline,
        "link": record.get("@id"),
        "sent": record.get("sent"),
        "effective": record.get("effective"),
        "ends": _first(record, "ends", "expires"),
    }
    return fields, geometry


def gdacs(record: Mapping[str, Any], geometry: Any) -> Prepared:
    """One event from the Global Disaster Alert and Coordination System.

    The event's page and the address of its outline are inside another
    field. The kind of event and the colour of its alert are written as one
    value, such as "TC-Orange", and the entry's table decides what each
    means: an orange drought and an orange cyclone are not the same news to
    somebody setting out this week.

    The colour is the event's, not its latest episode's, which may be lower.
    """
    kind, colour, name = record.get("eventtype"), record.get("alertlevel"), record.get("name")
    if not isinstance(name, str) or not name.strip():
        raise NotUnderstood("an event has no name")
    addresses = record.get("url")
    addresses = addresses if isinstance(addresses, Mapping) else {}
    both = isinstance(kind, str) and isinstance(colour, str)
    fields = {
        "alert": f"{kind}-{colour}" if both else None,
        "headline": f"{name.strip()}: {colour} alert" if isinstance(colour, str) else name.strip(),
        "country": record.get("country"),
        "current": record.get("iscurrent"),
        "page": addresses.get("report"),
        "outline": addresses.get("geometry"),
        "from": record.get("fromdate"),
        "modified": record.get("datemodified"),
    }
    return fields, geometry


# The Hurricane Center's types of storm, in words a person reads. A type that
# is not here is shown as the service writes it, and has no row in the table.
_STORM_WORDS = {
    "TD": "Tropical Depression",
    "TS": "Tropical Storm",
    "HU": "Hurricane",
    "MH": "Major Hurricane",
    "SD": "Subtropical Depression",
    "SS": "Subtropical Storm",
    "STD": "Subtropical Depression",
    "STS": "Subtropical Storm",
    "PC": "Potential Tropical Cyclone",
    "PTC": "Post-Tropical Cyclone",
}


def nhc_outlooks(record: Mapping[str, Any], geometry: Any) -> Prepared:
    """One area from the National Hurricane Center's map service.

    Two layers are read, and name different things. The outlook gives an
    area where a storm may form in seven days, with the chance of it. The
    forecast gives the cone a storm's centre is expected to stay in. Both
    are written with the same fields: the storm's type, or "forming", and
    the chance, or "cone". The entry's tables decide what each means.

    Neither layer has words of its own, so the headline is made here.
    """
    basin = record.get("basin")
    if "stormname" in record or "stormtype" in record:
        name, kind = record.get("stormname"), record.get("stormtype")
        if not isinstance(name, str) or not name.strip():
            raise NotUnderstood("a storm has no name")
        storm = kind.strip() if isinstance(kind, str) else None
        words = _STORM_WORDS.get(storm or "", storm or "Storm")
        hours = _number(record.get("fcstprd"))
        chance: Any = "cone"
        headline = f"{words} {name.strip()}: the area its centre may cross"
        if hours is not None:
            headline += f" in the next {hours:g} hours"
    elif "prob7day" in record:
        storm, chance = "forming", record.get("prob7day")
        headline = "A tropical storm may form here in the next seven days"
        if isinstance(chance, str) and chance.strip():
            headline += f": {chance.strip()} chance"
    else:
        raise NotUnderstood("a record is neither a storm nor an area where one may form")
    fields = {
        "storm": storm,
        "chance": chance.strip() if isinstance(chance, str) else chance,
        "basin": basin,
        "headline": headline,
        "filed": record.get("idp_filedate"),
    }
    return fields, geometry


# Statuses of a work zone that is not, or is no longer, there.
_OVER = ("cancelled", "completed")


def wzdx(record: Mapping[str, Any], geometry: Any) -> Prepared:
    """One road event in the Work Zone Data Exchange format, version 4, which
    several states publish.

    The words, the road and the kind of event are inside another field. What
    the event does to traffic is written as one value, "impact", and the
    entry's tables decide what it means. Most are the format's own words.
    Four are not, or are used for more than the format's "unknown":

      unknown      the feed gives the impact as unknown, or gives none
      ramp-closed  all lanes are closed, and they are a ramp's. The format
                   does not tell a ramp from the road itself. Wisconsin's
                   words do, at their start
      detour       a way round. It is drawn along roads that are open
      cancelled, completed   the work is not there, whatever its impact was

    Where the impact is unknown the headline says so: a reader must not take
    "Road Maintenance Operations" to mean that the road is open.

    An event given as its two ends only is placed on the line between them,
    and one given as a single point on that point.
    """
    core = record.get("core_details")
    core = core if isinstance(core, Mapping) else {}
    event, status = core.get("event_type"), record.get("event_status")
    if event not in ("work-zone", "detour"):
        raise NotUnderstood(f"a road event is neither a work zone nor a detour: {event!r}")
    words = core.get("description")
    words = " ".join(words.split()) if isinstance(words, str) else ""
    impact = record.get("vehicle_impact") or "unknown"
    if event == "detour":
        impact = "detour"
    elif status in _OVER:
        impact = status
    elif impact == "all-lanes-closed" and words.startswith("Ramp "):
        impact = "ramp-closed"

    named = core.get("road_names")
    roads = [one.strip() for one in named if isinstance(one, str)] if isinstance(named, list) else []
    roads = [f"Route {one.lstrip('0')}" if one.isdecimal() else one for one in roads if one and one != "Unknown"]
    road, way = ", ".join(roads), core.get("direction")
    headline = words or "Road work"
    if road and road not in words:
        headline = f"{road} {way}: {headline}" if way in _WAYS else f"{road}: {headline}"
    if impact == "unknown":
        headline += " (impact on traffic not stated)"

    if isinstance(geometry, Mapping) and geometry.get("type") == "MultiPoint":
        points = geometry.get("coordinates")
        if isinstance(points, list) and len(points) == 1:
            geometry = {"type": "Point", "coordinates": points[0]}
        else:
            geometry = {"type": "LineString", "coordinates": points}
    fields = {
        "impact": impact,
        "headline": headline,
        "road": road or None,
        "updated": core.get("update_date"),
        "start": record.get("start_date"),
        "end": record.get("end_date"),
    }
    return fields, geometry


_WAYS = ("northbound", "southbound", "eastbound", "westbound")


def nps_alerts(record: Mapping[str, Any], geometry: Any) -> Prepared:
    """One alert from the National Park Service.

    Its title is written for a page of the park's own, such as "Holiday
    Closures", and names no park. The park's name, which the adapter takes
    from its outline, goes in front. The link is the park's page of current
    conditions: six in ten alerts have no link, and the others go to any
    site. The category is read as it stands by the entry's tables.

    The date beside an alert is when it was last indexed. It is neither when
    the alert was issued nor when it applies, so it is not read.
    """
    title, code, park = (record.get(name) for name in ("title", "parkCode", "site"))
    if not isinstance(title, str) or not title.strip():
        raise NotUnderstood("a park alert has no title")
    if not isinstance(code, str) or not code.isalnum() or not code.isascii():
        raise NotUnderstood(f"a park alert does not name its park: {code!r}")
    fields = {
        "park": park,
        "category": record.get("category"),
        "headline": f"{park}: {' '.join(title.split())}" if park else " ".join(title.split()),
        "link": f"https://www.nps.gov/{code}/planyourvisit/conditions.htm",
    }
    return fields, geometry


MAPPERS: Mapping[str, Mapper] = {
    "ca-travel-advice": ca_travel_advice,
    "gdacs-alerts": gdacs,
    "uk-fcdo-travel-advice": uk_travel_advice,
    "us-nhc-outlooks": nhc_outlooks,
    "us-nifc-wildfires": wildfires,
    "us-nps-alerts": nps_alerts,
    "us-nws-alerts": nws_alerts,
    "us-nws-river-gauges": river_gauges,
    "wzdx": wzdx,
}
