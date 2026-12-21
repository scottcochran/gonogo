"""test_envelope.py: the geometry suite (ADR 0017, 0040).

The envelope is checked three ways. Against distances worked out here, by a
formula of the test's own: a radius is the radius, a corridor holds the
route and stops at its width. Against a stored shape, so a change to the
code that moves an envelope shows in the diff. And by placing fixed
findings, whose relation and parts are typed out.
"""

import copy
import datetime
import json
import math
from pathlib import Path
from typing import Any

import pytest
import shapely
from shapely.geometry import Point, shape

from agents.envelope import (
    RADIUS_M,
    Envelope,
    EnvelopeError,
    LegMargins,
    Margins,
    NotLocated,
    build,
    place,
)
from support import Checker

STORED = Path(__file__).parent / "envelopes"
EXAMPLES = Path(__file__).parents[1] / "schemas" / "finding" / "examples" / "v1" / "valid"

# Margins as admission returns them for the event profile, a car in and a
# bicycle out (policy/bundle/gonogo/profiles/event/margins).
EVENT = {
    "destination_radius_km": 5,
    "slack_before_hours": 3,
    "slack_after_hours": 6,
    "ingress": {"mode": "drive", "corridor_width_km": 5, "delay_hours": 2, "speed_kmh": 40},
    "egress": {"mode": "cycle", "corridor_width_km": 2, "delay_hours": 2, "speed_kmh": 10},
}

# A plan on a meridian, where lengths are easy: a degree of latitude is the
# radius times pi over 180. The party drives 0.36 degrees north to a point,
# and walks back the same way.
LON = -100.0
MERIDIAN: dict[str, Any] = {
    "profile": "travel",
    "destination": [{"name": "North", "geometry": {"type": "Point", "coordinates": [LON, 40.36]}}],
    "ingress": {
        "place": {"name": "South", "geometry": {"type": "Point", "coordinates": [LON, 40.0]}},
        "mode": "drive",
        "route": {"type": "LineString", "coordinates": [[LON, 40.0], [LON, 40.18], [LON, 40.36]]},
    },
    "egress": {
        "place": {"name": "South", "geometry": {"type": "Point", "coordinates": [LON, 40.0]}},
        "mode": "walk",
        "route": {"type": "LineString", "coordinates": [[LON, 40.36], [LON, 40.0]]},
    },
    "window": {"arrive": "2026-07-01T12:00:00Z", "depart": "2026-07-02T12:00:00Z", "time_zone": "America/Chicago"},
}
TRAVEL = Margins(
    destination_radius_km=25,
    slack_before_hours=6,
    slack_after_hours=12,
    ingress=LegMargins("drive", 10, 3, 40),
    egress=LegMargins("walk", 2, 4, 3),
)


def at(text: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(text)


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """The test's own great-circle distance: the spherical law of cosines."""
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    cosine = math.sin(lat1) * math.sin(lat2) + math.cos(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    return RADIUS_M * math.acos(max(-1.0, min(1.0, cosine)))


def east_of(origin: tuple[float, float], metres: float) -> tuple[float, float]:
    """The point a distance due east of another, along a great circle."""
    lon, lat = map(math.radians, origin)
    d = metres / RADIUS_M
    lat2 = math.asin(math.sin(lat) * math.cos(d))
    lon2 = lon + math.atan2(math.sin(d) * math.cos(lat), math.cos(d) - math.sin(lat) * math.sin(lat2))
    return math.degrees(lon2), math.degrees(lat2)


def meridian() -> Envelope:
    return build(MERIDIAN, TRAVEL)


def candidate(geometry: dict[str, Any], **times: str) -> dict[str, Any]:
    """A candidate finding with this area and these times, made from the
    finding schema's example of a mapped alert."""
    example = json.loads((EXAMPLES / "alert-mapped.json").read_text(encoding="utf-8"))
    for key in ("relation", "meets", "issued", "effective", "expires"):
        del example[key]
    made: dict[str, Any] = example | {"area": {"geometry": geometry}} | times
    return made


def point(lon: float, lat: float) -> dict[str, Any]:
    return {"type": "Point", "coordinates": [lon, lat]}


def test_the_margins_are_read_as_admission_gives_them() -> None:
    margins = Margins.from_policy(EVENT)
    assert margins.ingress == LegMargins("drive", 5, 2, 40)
    assert margins.document() == EVENT


def test_the_window_is_the_plan_widened_by_travel_delay_and_slack() -> None:
    envelope = meridian()
    going = math.radians(0.36) * RADIUS_M / 40_000  # hours, driving at 40 km/h
    coming = math.radians(0.36) * RADIUS_M / 3_000  # hours, walking at 3 km/h
    assert going == pytest.approx(1.0008, abs=1e-4)
    arrive, depart = at("2026-07-01T12:00:00Z"), at("2026-07-02T12:00:00Z")
    plan_start = arrive - datetime.timedelta(hours=going)
    plan_end = depart + datetime.timedelta(hours=coming)
    assert abs((envelope.plan_start - plan_start).total_seconds()) < 1
    assert abs((envelope.plan_end - plan_end).total_seconds()) < 1
    # Rounded outward, to whole seconds.
    assert envelope.plan_start <= plan_start
    assert envelope.plan_end >= plan_end
    assert envelope.start == envelope.plan_start - datetime.timedelta(hours=3 + 6)
    assert envelope.end == envelope.plan_end + datetime.timedelta(hours=4 + 12)
    assert envelope.duration_hours == pytest.approx(24 + going + coming + 25, abs=1e-3)


def test_the_destination_is_its_radius_all_round() -> None:
    envelope = meridian()
    centre = (LON, 40.36)
    ring = shapely.get_coordinates(shapely.get_exterior_ring(envelope.destination)).tolist()
    assert len(ring) > 64
    for position in ring:
        # Chords between the vertices cut inside the circle by a hair.
        assert 0.998 * 25_000 <= distance_m(centre, position) <= 1.001 * 25_000


def test_a_corridor_holds_its_route_and_stops_at_its_width() -> None:
    envelope = meridian()
    for lat in (40.0, 40.09, 40.18, 40.27, 40.36):
        on_route = (LON, lat)
        assert shapely.contains(envelope.ingress, Point(on_route))
        assert shapely.contains(envelope.ingress, Point(east_of(on_route, 9_900)))
        assert not shapely.contains(envelope.ingress, Point(east_of(on_route, 10_100)))
        assert shapely.contains(envelope.egress, Point(east_of(on_route, 1_950)))
        assert not shapely.contains(envelope.egress, Point(east_of(on_route, 2_050)))


def test_the_area_is_measured_on_the_sphere() -> None:
    only_a_point = copy.deepcopy(MERIDIAN)
    margins = Margins(25, 6, 12, LegMargins("drive", 1, 3, 40), LegMargins("walk", 1, 4, 3))
    envelope = build(only_a_point, margins)
    circle = math.pi * 25**2
    # The two corridors run inside the circle for 25 km of their 40.
    assert envelope.area_km2 == pytest.approx(circle + 2 * 15 + 2, rel=0.01)
    assert envelope.size() == {
        "area_km2": round(envelope.area_km2, 3),
        "duration_hours": round(envelope.duration_hours, 3),
    }


def test_the_briefing_records_the_envelope(checker: Checker) -> None:
    document = meridian().document()
    assert checker.problems("urn:gonogo:schema:briefing:v1#/$defs/envelope", document) == []
    # In: 40,030 m at 40 km/h is 1 h 0 m 2.9 s, so the party sets out at
    # 10:59:57, rounded down; less 3 h of delay and 6 h of slack.
    # Out: 40,030 m at 3 km/h is 13 h 20 m 36.4 s, so it is back at 01:20:37
    # on the 3rd, rounded up; plus 4 h of delay and 12 h of slack.
    assert document["window"] == {"start": "2026-07-01T01:59:57Z", "end": "2026-07-03T17:20:37Z"}
    for name in ("destination", "ingress", "egress"):
        outer = document[name]["coordinates"][0] if document[name]["type"] == "Polygon" else None
        if outer is not None:
            assert shapely.LinearRing(outer).is_ccw


def test_an_envelope_is_as_stored(repository: Path) -> None:
    """The event example of the plan schema, widened by the event margins.
    To store a new shape after a change meant to move it, write the
    document to tests/envelopes/event-area.json and read the diff."""
    plan = json.loads((repository / "app/schemas/plan/examples/v1/valid/event-area.json").read_text(encoding="utf-8"))
    made = build(plan, Margins.from_policy(EVENT)).document()
    stored = json.loads((STORED / "event-area.json").read_text(encoding="utf-8"))
    assert made["window"] == stored["window"]
    assert made["margins"] == stored["margins"]
    for name in ("destination", "ingress", "egress"):
        mine, theirs = shape(made[name]), shape(stored[name])
        assert mine.symmetric_difference(theirs).area <= 1e-9 * theirs.area, name


def test_a_place_or_route_not_yet_marked_is_named(repository: Path) -> None:
    plan = json.loads(
        (repository / "app/schemas/plan/examples/v1/valid/camping-not-located.json").read_text(encoding="utf-8")
    )
    with pytest.raises(NotLocated) as raised:
        build(plan, TRAVEL)
    assert raised.value.parts == ("destination/0", "destination/1", "ingress/route", "egress/route")


def test_a_plan_that_leaves_before_it_arrives_is_refused() -> None:
    plan = copy.deepcopy(MERIDIAN)
    plan["window"]["depart"] = plan["window"]["arrive"]
    with pytest.raises(EnvelopeError, match="before it arrives"):
        build(plan, TRAVEL)


def test_the_meridian_and_the_poles_are_refused() -> None:
    across = copy.deepcopy(MERIDIAN)
    across["destination"][0]["geometry"] = point(179.0, 52.0)
    across["ingress"]["route"]["coordinates"] = [[-179.5, 52.0], [179.0, 52.0]]
    with pytest.raises(EnvelopeError, match="180th meridian"):
        build(across, TRAVEL)
    edge = copy.deepcopy(MERIDIAN)
    edge["destination"][0]["geometry"] = point(179.9, 52.0)
    edge["ingress"]["route"]["coordinates"] = [[179.5, 52.0], [179.9, 52.0]]
    edge["egress"]["route"]["coordinates"] = [[179.9, 52.0], [179.5, 52.0]]
    with pytest.raises(EnvelopeError, match="180th meridian"):
        build(edge, TRAVEL)
    north = copy.deepcopy(MERIDIAN)
    north["destination"][0]["geometry"] = point(LON, 84.9)
    with pytest.raises(EnvelopeError, match="pole"):
        build(north, TRAVEL)


# ---- Placing findings ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "geometry", "times", "expected"),
    [
        ("over the destination", point(LON, 40.36), {}, ("on-plan", ["destination", "ingress", "egress"])),
        ("near the destination only", point(LON + 0.2, 40.36), {}, ("in-margin", ["destination"])),
        ("beside the way in only", point(LON + 0.1, 40.1), {}, ("in-margin", ["ingress"])),
        ("on the way in, a gap in the destination", point(LON, 40.05), {}, ("on-plan", ["ingress", "egress"])),
        ("far away", point(LON + 3, 40.2), {}, None),
        (
            "over the plan, during it",
            point(LON, 40.36),
            {"effective": "2026-07-01T18:00:00Z", "expires": "2026-07-01T20:00:00Z"},
            ("on-plan", ["destination", "ingress", "egress"]),
        ),
        (
            "over the plan, only in the slack before",
            point(LON, 40.36),
            {"effective": "2026-07-01T04:00:00Z", "expires": "2026-07-01T05:00:00Z"},
            ("in-margin", ["destination", "ingress", "egress"]),
        ),
        (
            "over the plan, over before the window opens",
            point(LON, 40.36),
            {"effective": "2026-06-30T00:00:00Z", "expires": "2026-07-01T01:00:00Z"},
            None,
        ),
        (
            "over the plan, starting after the window closes",
            point(LON, 40.36),
            {"effective": "2026-07-04T00:00:00Z"},
            None,
        ),
        (
            "issued during the plan, with no other time",
            point(LON, 40.36),
            {"issued": "2026-07-01T18:00:00Z"},
            ("on-plan", ["destination", "ingress", "egress"]),
        ),
        (
            "an area around the plan",
            {"type": "Polygon", "coordinates": [[[-101, 39], [-99, 39], [-99, 41], [-101, 41], [-101, 39]]]},
            {},
            ("on-plan", ["destination", "ingress", "egress"]),
        ),
    ],
)
def test_a_finding_is_placed(
    name: str, geometry: dict[str, Any], times: dict[str, str], expected: tuple[str, list[str]] | None, checker: Checker
) -> None:
    found = candidate(geometry, **times)
    assert checker.problems("urn:gonogo:schema:finding:v1#/$defs/candidate", found) == []
    placed = place(found, meridian())
    if expected is None:
        assert placed is None, name
        return
    assert placed is not None, name
    assert (placed["relation"], placed["meets"]) == expected, name
    assert checker.problems("urn:gonogo:schema:finding:v1", placed) == []
    assert {key: value for key, value in placed.items() if key not in ("relation", "meets")} == found


def side(*places: tuple[float, float]) -> dict[str, Any]:
    """A line through places given in metres east and north of a point on the
    way in."""
    return {
        "type": "LineString",
        "coordinates": [[LON + east / 85_200, 40.1 + north / 111_195] for east, north in places],
    }


@pytest.mark.parametrize(
    ("name", "geometry", "on"),
    [
        ("the other carriageway", side((20, 0), (20, 2_000)), True),
        ("a short closure beside the line", side((20, 0), (20, 60)), True),
        ("a point beside the line", point(LON + 20 / 85_200, 40.1), True),
        ("a point on another road", point(LON + 80 / 85_200, 40.1), False),
        ("a side street that ends at the way", side((10, 0), (800, 0)), False),
        ("a road that crosses it", side((-800, 0), (800, 0)), True),
        ("a road beside it", side((120, 0), (120, 2_000)), False),
    ],
)
def test_a_finding_about_roads_is_on_the_road_it_runs_along(name: str, geometry: dict[str, Any], on: bool) -> None:
    """ADR 0053. Anything else is where it is drawn: a river gauge beside a
    bridge says nothing of the bridge."""
    found = candidate(geometry)
    for more, expected in (
        ({"kind": "closure"}, on),
        ({"kind": "incident", "domain": "access-and-traffic"}, on),
        ({"kind": "observation"}, name == "a road that crosses it"),
    ):
        placed = place(found | more, meridian())
        assert placed is not None
        assert (placed["relation"] == "on-plan") is expected, (name, more)
