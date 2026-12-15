"""routes.py: the routes and points of a briefing as GPX and GeoJSON (ADR
0037). GPX for devices made for the outdoors; GeoJSON for mapping software.
Both hold the ways in and out, with their alternates, the places of the
plan, and the emergency plan's points. Each carries the stamp and
OpenStreetMap's attribution, for the routes are worked out on its data.
"""

import json
from collections.abc import Iterator, Mapping, Sequence
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from agents.pack.stamp import OSM, OSM_LICENCE, Stamp
from agents.pack.words import FACILITY_WORDS, distance, duration

GPX = "http://www.topografix.com/GPX/1/1"
LEGS = {"ingress": "Way in", "egress": "Way out"}


def route_name(leg: str, route: Mapping[str, Any], routes: Sequence[Mapping[str, Any]]) -> str:
    """ "Way in", "Way out, alternate 2" and so on, as the web app names them."""
    alternates = [each for each in routes if each.get("role") == "alternate"]
    name = LEGS[leg]
    if route.get("role") == "alternate":
        name += ", alternate"
        if len(alternates) > 1:
            name += f" {alternates.index(route) + 1}"
    return name


def _routes(briefing: Mapping[str, Any]) -> Iterator[tuple[str, Mapping[str, Any]]]:
    held = briefing.get("routes") or {}
    for leg in LEGS:
        for route in held.get(leg, []):
            yield route_name(leg, route, held.get(leg, [])), route


def places(briefing: Mapping[str, Any]) -> Iterator[tuple[str, str, list[float]]]:
    """Named points: the destinations, the start and the end, and the
    emergency points. (name, kind, [lon, lat])"""
    plan = briefing.get("plan") or {}
    for destination in plan.get("destination", []):
        geometry = destination.get("geometry") or {}
        if geometry.get("type") == "Point":
            yield destination.get("name", "Destination"), "destination", geometry["coordinates"]
    for leg, kind in (("ingress", "start"), ("egress", "end")):
        place = (plan.get(leg) or {}).get("place") or {}
        geometry = place.get("geometry") or {}
        if geometry.get("type") == "Point":
            yield place.get("name", kind.capitalize()), kind, geometry["coordinates"]
    if "plan" not in briefing and "place" in briefing:
        geometry = briefing["place"].get("geometry") or {}
        if geometry.get("type") == "Point":
            yield briefing["place"].get("name", "The place"), "place", geometry["coordinates"]
    for facility in (briefing.get("emergency_plan") or {}).get("facilities", []):
        words = FACILITY_WORDS.get(facility["kind"], facility["kind"])
        yield f"{words}: {facility['name']}", facility["kind"], facility["location"]["coordinates"]


def gpx(briefing: Mapping[str, Any], stamp: Stamp) -> str:
    """GPX 1.1: a waypoint for each place, a route for each way in or out."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<gpx version="1.1" creator="gonogo" xmlns="{GPX}">',
        "  <metadata>",
        "    <name>gonogo briefing</name>",
        f"    <desc>{escape(stamp.text())}</desc>",
        f"    <copyright author={quoteattr(OSM)}><license>{escape(OSM_LICENCE)}</license></copyright>",
        f"    <time>{escape(stamp.generated)}</time>",
        "  </metadata>",
    ]
    for name, kind, (lon, lat) in places(briefing):
        lines += [
            f'  <wpt lat="{lat}" lon="{lon}">',
            f"    <name>{escape(name)}</name>",
            f"    <type>{escape(kind)}</type>",
            "  </wpt>",
        ]
    for name, route in _routes(briefing):
        lines += ["  <rte>", f"    <name>{escape(name)}</name>", f"    <desc>{escape(_about(route))}</desc>"]
        lines += [f'    <rtept lat="{lat}" lon="{lon}"/>' for lon, lat in route["geometry"]["coordinates"]]
        lines.append("  </rte>")
    lines.append("</gpx>")
    return "\n".join(lines) + "\n"


def _about(route: Mapping[str, Any]) -> str:
    parts = []
    if "distance_m" in route:
        parts.append(distance(route["distance_m"]))
    if "duration_minutes" in route:
        parts.append(f"about {duration(route['duration_minutes'])}")
    if route.get("lost"):
        parts.append("a finding may close it")
    return ", ".join(parts)


def geojson(briefing: Mapping[str, Any], stamp: Stamp) -> str:
    """One FeatureCollection: the area assessed, the routes, the places, the
    areas of the findings and the coverage gaps kept in the pack."""
    features: list[dict[str, Any]] = []

    def add(geometry: Mapping[str, Any], **properties: Any) -> None:
        features.append({"type": "Feature", "geometry": geometry, "properties": properties})

    for part, geometry in (briefing.get("envelope") or {}).items():
        if isinstance(geometry, Mapping) and geometry.get("type") in ("Polygon", "MultiPolygon"):
            add(geometry, layer="area-assessed", part=part)
    for name, route in _routes(briefing):
        add(
            route["geometry"],
            layer="route",
            name=name,
            id=route["id"],
            role=route.get("role"),
            lost=route.get("lost", False),
        )
    for name, kind, coordinates in places(briefing):
        add({"type": "Point", "coordinates": coordinates}, layer="place", name=name, kind=kind)
    for finding in briefing.get("findings", []):
        geometry = (finding.get("area") or {}).get("geometry")
        if geometry:
            add(
                geometry,
                layer="finding",
                id=finding["id"],
                headline=finding["headline"],
                severity=finding["severity"],
                domain=finding["domain"],
                source=finding["source"]["id"],
            )
    for gap in ((briefing.get("emergency_plan") or {}).get("communications") or {}).get("gaps", []):
        add(gap["area"], layer="coverage-gap", source=gap["source"])
    collection = {
        "type": "FeatureCollection",
        "gonogo": stamp.fields() | {"attribution": f"Routes and places: {OSM}, {OSM_LICENCE}"},
        "features": features,
    }
    return json.dumps(collection, ensure_ascii=False, indent=1) + "\n"
