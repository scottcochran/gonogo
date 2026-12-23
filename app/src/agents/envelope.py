"""envelope.py: the plan, widened by policy's margins (ADR 0017).

Every source is asked about the envelope, and every finding is placed in it.
This module builds it, and places a finding. It is trusted code in the same
sense as the policy: no model takes part, and the geometry suite tests it
against stored shapes and against distances worked out by hand (ADR 0040).

The envelope has four parts:

  destination   each place of the destination, with a radius around it
  ingress       the way in, with a width either side
  egress        the way out, the same
  window        the plan's own period, with each leg's delay allowance and
                the profile's slack before and after

A second way out, when code found one, is part of the egress: the corridor
runs along both, and the window stays open for the longer (ADR 0052). It is
not part of the plan itself. A finding on it is in the margin, and `lies_on`
says which of the two ways a finding is on.

The numbers are policy's: admission returns them at the plan stage, by the
plan's profile and the mode of each leg (ADR 0026). This module holds none.

The plan's own period runs from when the party sets out to when it is back.
It sets out before it arrives by the time the way in takes, and is back
after it leaves by the time the way out takes. A route drawn by hand gives
no travel time, so the time is the route's length at the speed policy
assumes for its mode. The speed is set low, so the window opens earlier
than it would at a real one: a wider window, never a narrower one.

Distances are measured on a sphere of the Earth's mean radius. A buffer is
drawn in an azimuthal equidistant projection centred on the shape being
buffered, where distance from the centre is true; an area is measured in a
Lambert azimuthal equal-area projection centred on the envelope. Both are
written out here, so the arithmetic is in plain view and needs no
projection library.
Over the few hundred kilometres an envelope spans, the sphere and the
projections are within a fraction of a percent of the truth, which is small
beside a margin of kilometres.

An envelope that crosses the 180th meridian, or comes near a pole, is
refused: the first catalogue's coverage reaches neither (ADR 0021), and the
code that asks sources about a box refuses the first already (question.py).

Placing a finding: it is outside, and dropped, unless both its area and its
period meet the envelope. It is on the plan when they also meet the plan
itself: the places, the routes and the plan's own period. Otherwise it is
in the margin.

A road is not a line. Two maps draw one a few metres apart, and a feed may
draw the other carriageway. So a finding about roads, drawn as a line or as
points, is on a way when it touches it or runs beside it within SAME_ROAD_M
(ADR 0053). A side street that only reaches the way does not. A finding about
anything else, such as a river gauge by a bridge, is where it is drawn.

A finding with no start is taken to have begun already, and
one with no end to last: a time a source left out never moves a finding out
of the envelope.
"""

import datetime
import itertools
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import LineString, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

# The Earth's mean radius, in metres (IUGG).
RADIUS_M = 6_371_008.8

# How close to a pole an envelope may come, in degrees of latitude.
FARTHEST_LATITUDE = 85.0

# The longest straight edge of a buffer before it goes back to longitude and
# latitude, in metres. A straight edge in the projection is not one on the
# map, so long edges are cut into short ones first.
LONGEST_EDGE_M = 1_000.0

# Segments in a quarter circle of a buffer.
QUARTER_SEGMENTS = 16

# How near two lines are to be the same road (ADR 0052, 0053).
SAME_ROAD_M = 50.0

# How far a line must run beside a way to be on it. A street that ends at the
# way is within SAME_ROAD_M of it for about 50 metres, and one that crosses it
# for about 100. A line shorter than twice this needs half its own length.
ALONG_M = 150.0

Projection = Callable[[NDArray[np.float64]], NDArray[np.float64]]

PARTS = ("destination", "ingress", "egress")


class EnvelopeError(Exception):
    """The plan cannot be widened into an envelope."""


class NotLocated(EnvelopeError):  # noqa: N818 - a state of the plan, as ADR 0018 names it
    """Some part of the plan has no geometry yet: a place with only a name,
    or a leg with no route. The graph asks the user to mark it (ADR 0018)."""

    def __init__(self, parts: Sequence[str]) -> None:
        super().__init__("not located: " + ", ".join(parts))
        self.parts = tuple(parts)


@dataclass(frozen=True, slots=True)
class LegMargins:
    """The margins of one leg, chosen by its mode."""

    mode: str
    corridor_width_km: int
    delay_hours: int
    speed_kmh: int


@dataclass(frozen=True, slots=True)
class Margins:
    """The margins admission returned for the plan (ADR 0017, 0026)."""

    destination_radius_km: int
    slack_before_hours: int
    slack_after_hours: int
    ingress: LegMargins
    egress: LegMargins

    @classmethod
    def from_policy(cls, margins: Mapping[str, Any]) -> "Margins":
        """Read the `margins` of admission's answer at the plan stage."""
        return cls(
            destination_radius_km=margins["destination_radius_km"],
            slack_before_hours=margins["slack_before_hours"],
            slack_after_hours=margins["slack_after_hours"],
            ingress=LegMargins(**margins["ingress"]),
            egress=LegMargins(**margins["egress"]),
        )

    def document(self) -> dict[str, Any]:
        """The margins as the briefing records them."""
        return {
            "destination_radius_km": self.destination_radius_km,
            "slack_before_hours": self.slack_before_hours,
            "slack_after_hours": self.slack_after_hours,
            "ingress": _leg_document(self.ingress),
            "egress": _leg_document(self.egress),
        }


@dataclass(frozen=True, slots=True)
class Way:
    """A way in or out: its line, and the ground within SAME_ROAD_M of it."""

    line: LineString
    road: BaseGeometry


@dataclass(frozen=True, slots=True)
class Envelope:
    """The envelope, and the plan it was widened from."""

    destination: BaseGeometry
    ingress: BaseGeometry
    egress: BaseGeometry
    start: datetime.datetime
    end: datetime.datetime
    plan_area: BaseGeometry
    plan_start: datetime.datetime
    plan_end: datetime.datetime
    margins: Margins
    # The ways in the plan, the second way out if there is one, and when the
    # party is back by the longer way out.
    way_in: Way
    way_out: Way
    second_way_out: Way | None
    back_by: datetime.datetime

    @property
    def whole(self) -> BaseGeometry:
        """The three areas as one."""
        return unary_union([self.destination, self.ingress, self.egress])

    @property
    def area_km2(self) -> float:
        """The area of the whole, in square kilometres, each place counted once."""
        return _area_m2(self.whole) / 1_000_000

    @property
    def duration_hours(self) -> float:
        """From the window's opening to its close."""
        return (self.end - self.start).total_seconds() / 3600

    def part(self, name: str) -> BaseGeometry:
        """One of the three areas, by its name in the briefing."""
        if name not in PARTS:
            raise KeyError(name)
        found: BaseGeometry = getattr(self, name)
        return found

    def size(self) -> dict[str, float]:
        """What admission is asked at the envelope stage."""
        return {"area_km2": round(self.area_km2, 3), "duration_hours": round(self.duration_hours, 3)}

    def geojson(self) -> dict[str, Any]:
        """The whole, as GeoJSON, for asking sources about (question.py)."""
        return _geojson(self.whole)

    def document(self) -> dict[str, Any]:
        """The envelope as the briefing records it (ADR 0020)."""
        return {
            "destination": _geojson(self.destination),
            "ingress": _geojson(self.ingress),
            "egress": _geojson(self.egress),
            "window": {"start": _time_text(self.start), "end": _time_text(self.end)},
            "margins": self.margins.document(),
        }


def build(plan: Mapping[str, Any], margins: Margins, second: Mapping[str, Any] | None = None) -> Envelope:
    """Widen a plan, valid against the plan schema, by its margins. `second`
    is a second way out, as a GeoJSON line.

    Raises NotLocated when a place has no geometry or a leg has no route,
    and EnvelopeError when the plan cannot be widened for another reason.
    """
    missing = [f"destination/{index}" for index, place in enumerate(plan["destination"]) if "geometry" not in place]
    missing += [f"{leg}/route" for leg in ("ingress", "egress") if "route" not in plan[leg]]
    if missing:
        raise NotLocated(missing)

    places = [shape(place["geometry"]) for place in plan["destination"]]
    routes = {leg: LineString(plan[leg]["route"]["coordinates"]) for leg in ("ingress", "egress")}
    other = LineString(second["coordinates"]) if second is not None else None
    ways_out = [routes["egress"], *([other] if other is not None else [])]
    _check_span([*places, routes["ingress"], *ways_out])

    arrive = _time(plan["window"]["arrive"])
    depart = _time(plan["window"]["depart"])
    if depart <= arrive:
        raise EnvelopeError("the plan leaves the destination before it arrives")

    hour = datetime.timedelta(hours=1)
    going = _travel(routes["ingress"], margins.ingress.speed_kmh)
    coming = _travel(routes["egress"], margins.egress.speed_kmh)
    # Whole seconds, as the schemas write times, rounded outward.
    plan_start = _down(arrive - going)
    plan_end = _up(depart + coming)
    back_by = max(_up(depart + _travel(way, margins.egress.speed_kmh)) for way in ways_out)

    radius = margins.destination_radius_km * 1000.0
    envelope = Envelope(
        destination=unary_union([_buffer(place, radius) for place in places]),
        ingress=_buffer(routes["ingress"], margins.ingress.corridor_width_km * 1000.0),
        egress=unary_union([_buffer(way, margins.egress.corridor_width_km * 1000.0) for way in ways_out]),
        start=plan_start - margins.ingress.delay_hours * hour - margins.slack_before_hours * hour,
        end=back_by + margins.egress.delay_hours * hour + margins.slack_after_hours * hour,
        plan_area=unary_union([*places, *routes.values()]),
        plan_start=plan_start,
        plan_end=plan_end,
        margins=margins,
        way_in=road_along(routes["ingress"]),
        way_out=road_along(routes["egress"]),
        second_way_out=road_along(other) if other is not None else None,
        back_by=back_by,
    )
    _check_reach(envelope.whole)
    return envelope


def place(candidate: Mapping[str, Any], envelope: Envelope) -> dict[str, Any] | None:
    """The candidate as a finding placed in the envelope, or None if it is
    outside (ADR 0017). The candidate is valid against the finding schema's
    candidate."""
    area = _valid(shape(candidate["area"]["geometry"]))
    start = _time(candidate["effective"]) if "effective" in candidate else None
    if start is None and "issued" in candidate:
        start = _time(candidate["issued"])
    end = _time(candidate["expires"]) if "expires" in candidate else None

    if not _overlaps(start, end, envelope.start, envelope.end):
        return None
    meets = [name for name in PARTS if shapely.intersects(area, envelope.part(name))]
    if not meets:
        return None
    on_plan = _overlaps(start, end, envelope.plan_start, envelope.plan_end) and (
        shapely.intersects(area, envelope.plan_area)
        or (_of_roads(candidate) and any(on_road(area, way) for way in (envelope.way_in, envelope.way_out)))
    )
    return {**candidate, "relation": "on-plan" if on_plan else "in-margin", "meets": meets}


def _of_roads(found: Mapping[str, Any]) -> bool:
    return found.get("kind") == "closure" or found.get("domain") == "access-and-traffic"


def road_along(line: LineString) -> Way:
    return Way(line=line, road=_buffer(line, SAME_ROAD_M))


def on_road(area: BaseGeometry, way: Way) -> bool:
    """Whether an area is on a way: it touches the line, or is a point on the
    road, or a line that runs along it (ADR 0053)."""
    if shapely.intersects(area, way.line):
        return True
    for part in shapely.get_parts(area):
        if part.geom_type == "Point" and shapely.intersects(part, way.road):
            return True
        if part.geom_type == "LineString":
            beside = sum(_length_m(each) for each in _lines(shapely.intersection(part, way.road)))
            if beside > 0 and beside >= min(ALONG_M, _length_m(part) / 2):
                return True
    return False


def _lines(area: BaseGeometry) -> list[LineString]:
    return [part for part in shapely.get_parts(area) if part.geom_type == "LineString"]


def lies_on(found: Mapping[str, Any], way: Way, envelope: Envelope) -> bool:
    """Whether a finding is on a way out while the party may be on it."""
    return current(found, envelope) and on_road(_valid(shape(found["area"]["geometry"])), way)


def current(found: Mapping[str, Any], envelope: Envelope) -> bool:
    """Whether a finding's period meets the time the party is out."""
    began = found.get("effective", found.get("issued"))
    start = _time(began) if began else None
    end = _time(found["expires"]) if "expires" in found else None
    return _overlaps(start, end, envelope.plan_start, envelope.back_by)


def near(found: Mapping[str, Any], way: Way, envelope: Envelope) -> bool:
    """Whether a finding's area meets the corridor along one way out."""
    corridor = _buffer(way.line, envelope.margins.egress.corridor_width_km * 1000.0)
    return bool(shapely.intersects(_valid(shape(found["area"]["geometry"])), corridor))


def projected(around: BaseGeometry) -> tuple[Projection, Projection]:
    """The projection a shape is measured in, in metres: to it, and back."""
    return _equidistant(_centre(around))


def within(plan: Mapping[str, Any], metres: float) -> dict[str, Any]:
    """Everywhere within a distance of the plan's destination, as GeoJSON.
    The plan is one an envelope was built from."""
    return _geojson(_buffer(_destination(plan), metres))


def distances_m(plan: Mapping[str, Any], positions: Sequence[Sequence[float]]) -> list[float]:
    """How far each position is from the plan's destination, in a straight
    line over the ground, in metres: from the nearest part of it, and nothing
    for a position inside it.

    Measured where distance from the middle of the destination is true. For
    a destination that is a point that is the great-circle distance. Across a
    larger one it is out by less than one part in a thousand at 300 km.
    """
    if not positions:
        return []
    destination = _destination(plan)
    forward, _ = _equidistant(_centre(destination))
    there = shapely.transform(destination, forward)
    points = shapely.points(forward(np.array([position[:2] for position in positions], dtype=np.float64)))
    return [float(value) for value in np.atleast_1d(shapely.distance(there, points))]


def _destination(plan: Mapping[str, Any]) -> BaseGeometry:
    return unary_union([shape(place["geometry"]) for place in plan["destination"]])


def _overlaps(
    start: datetime.datetime | None, end: datetime.datetime | None, low: datetime.datetime, high: datetime.datetime
) -> bool:
    """Whether a period, open at either end where a time is missing, shares
    an instant with [low, high]."""
    return (start is None or start <= high) and (end is None or end >= low)


def route_length_m(route: Mapping[str, Any]) -> float:
    """A GeoJSON route's length along great circles, for the briefing."""
    return _length_m(LineString(route["coordinates"]))


def route_minutes(route: Mapping[str, Any], speed_kmh: int) -> int:
    """How long a GeoJSON route takes at a speed, in whole minutes, rounded
    up as the window is."""
    return math.ceil(_travel(LineString(route["coordinates"]), speed_kmh).total_seconds() / 60)


def _travel(route: LineString, speed_kmh: int) -> datetime.timedelta:
    """The time a route takes at the speed assumed for its mode."""
    return datetime.timedelta(hours=_length_m(route) / 1000.0 / speed_kmh)


def _length_m(route: LineString) -> float:
    """A route's length along great circles."""
    points = list(route.coords)
    return sum(_distance_m(a, b) for a, b in itertools.pairwise(points))


def _distance_m(a: Sequence[float], b: Sequence[float]) -> float:
    """The great-circle distance between two positions, by the haversine."""
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def _equidistant(centre: tuple[float, float]) -> tuple[Projection, Projection]:
    """An azimuthal equidistant projection centred on (longitude, latitude),
    on the sphere, in metres: forward and back. Each takes and gives an
    array of positions, one to a row."""
    lon0, lat0 = np.radians(centre[0]), np.radians(centre[1])
    sin0, cos0 = np.sin(lat0), np.cos(lat0)

    def forward(positions: NDArray[np.float64]) -> NDArray[np.float64]:
        lon, lat = np.radians(positions[:, 0]), np.radians(positions[:, 1])
        cos_c = np.clip(sin0 * np.sin(lat) + cos0 * np.cos(lat) * np.cos(lon - lon0), -1.0, 1.0)
        c = np.arccos(cos_c)
        sin_c = np.sin(c)
        k = np.divide(c, sin_c, out=np.ones_like(c), where=sin_c > 0)
        x = RADIUS_M * k * np.cos(lat) * np.sin(lon - lon0)
        y = RADIUS_M * k * (cos0 * np.sin(lat) - sin0 * np.cos(lat) * np.cos(lon - lon0))
        return np.column_stack([x, y])

    def back(positions: NDArray[np.float64]) -> NDArray[np.float64]:
        x, y = positions[:, 0], positions[:, 1]
        rho = np.hypot(x, y)
        c = rho / RADIUS_M
        sin_c, cos_c = np.sin(c), np.cos(c)
        safe = np.where(rho > 0, rho, 1.0)
        lat = np.arcsin(np.clip(cos_c * sin0 + y * sin_c * cos0 / safe, -1.0, 1.0))
        lon = lon0 + np.arctan2(x * sin_c, rho * cos0 * cos_c - y * sin0 * sin_c)
        lat = np.where(rho > 0, lat, lat0)
        lon = np.where(rho > 0, lon, lon0)
        return np.column_stack([np.degrees(lon), np.degrees(lat)])

    return forward, back


def _equal_area(centre: tuple[float, float]) -> Projection:
    """A Lambert azimuthal equal-area projection centred on (longitude,
    latitude), on the sphere, in metres: forward only."""
    lon0, lat0 = np.radians(centre[0]), np.radians(centre[1])
    sin0, cos0 = np.sin(lat0), np.cos(lat0)

    def forward(positions: NDArray[np.float64]) -> NDArray[np.float64]:
        lon, lat = np.radians(positions[:, 0]), np.radians(positions[:, 1])
        k = np.sqrt(2 / (1 + sin0 * np.sin(lat) + cos0 * np.cos(lat) * np.cos(lon - lon0)))
        x = RADIUS_M * k * np.cos(lat) * np.sin(lon - lon0)
        y = RADIUS_M * k * (cos0 * np.sin(lat) - sin0 * np.cos(lat) * np.cos(lon - lon0))
        return np.column_stack([x, y])

    return forward


def _centre(geometry: BaseGeometry) -> tuple[float, float]:
    """The middle of a shape's bounds, in longitude and latitude."""
    west, south, east, north = geometry.bounds
    return (west + east) / 2, (south + north) / 2


def _buffer(geometry: BaseGeometry, metres: float) -> BaseGeometry:
    """Every point within a distance of a shape, drawn where that distance
    is true, and taken back to longitude and latitude."""
    forward, back = _equidistant(_centre(geometry))
    grown = shapely.transform(geometry, forward).buffer(metres, quad_segs=QUARTER_SEGMENTS)
    return _valid(shapely.transform(shapely.segmentize(grown, LONGEST_EDGE_M), back))


def _area_m2(geometry: BaseGeometry) -> float:
    """A shape's area on the sphere."""
    area: float = shapely.transform(geometry, _equal_area(_centre(geometry))).area
    return area


def _check_span(shapes: Sequence[BaseGeometry]) -> None:
    """Refuse a plan that spans the 180th meridian or comes near a pole."""
    bounds = [item.bounds for item in shapes]
    if max(b[2] for b in bounds) - min(b[0] for b in bounds) > 180:
        raise EnvelopeError("the plan crosses the 180th meridian")
    _check_reach(unary_union(list(shapes)))


def _check_reach(geometry: BaseGeometry) -> None:
    """Refuse an envelope that runs off the map or near a pole."""
    west, south, east, north = geometry.bounds
    if west < -180 or east > 180:
        raise EnvelopeError("the envelope crosses the 180th meridian")
    if south < -FARTHEST_LATITUDE or north > FARTHEST_LATITUDE:
        raise EnvelopeError("the envelope comes too near a pole")


def _valid(geometry: BaseGeometry) -> BaseGeometry:
    return geometry if geometry.is_valid else shapely.make_valid(geometry)


def _geojson(geometry: BaseGeometry) -> dict[str, Any]:
    """An area as GeoJSON, outer rings counter-clockwise (RFC 7946), with
    lists, not tuples, and positions to a tenth of a metre or so."""
    oriented = shapely.orient_polygons(geometry, exterior_cw=False)
    made: dict[str, Any] = _lists(mapping(oriented))
    return made


def _lists(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _lists(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        if value and all(isinstance(item, float | int) for item in value):
            return [round(float(item), 6) for item in value]
        return [_lists(item) for item in value]
    return value


def _down(moment: datetime.datetime) -> datetime.datetime:
    return moment.replace(microsecond=0)


def _up(moment: datetime.datetime) -> datetime.datetime:
    return _down(moment) + datetime.timedelta(seconds=1) if moment.microsecond else moment


def _time(text: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(text)


def _time_text(moment: datetime.datetime) -> str:
    """An instant as the schemas write one: UTC, to the second, with Z."""
    return moment.astimezone(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _leg_document(leg: LegMargins) -> dict[str, Any]:
    return {
        "mode": leg.mode,
        "corridor_width_km": leg.corridor_width_km,
        "delay_hours": leg.delay_hours,
        "speed_kmh": leg.speed_kmh,
    }
