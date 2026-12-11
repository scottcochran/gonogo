"""mappers.py: the named mappers, one function for one source (ADR 0022).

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


MAPPERS: Mapping[str, Mapper] = {
    "us-nifc-wildfires": wildfires,
    "us-nws-river-gauges": river_gauges,
}
