"""client.py: ask the router for a route (ADR 0024).

The router is Valhalla, inside the cluster, or on the loopback address of one
machine (local.py). Nothing is sent to a maps vendor.

A question is a way to travel and two or more places, with roads to rule out
if there are any. The answer is one line, its length and its time. The time
is an estimate from speed limits and kinds of road, without traffic.

Three things can come back, and they are kept apart:

  a Route         the way
  NoRoute         the router answered, and there is no way: no road joins the
                  places, no road is near one of them, or it is too far to
                  walk or cycle
  RouterFailure   the router did not answer, or not in a way that was
                  understood. Whether there is a way is not known

**The router moves a place to the nearest road, and does not say so.** Asked
from the middle of Lake Superior on 2026-12-21, it answered from a street 22
km away. So each Route gives how far the way is from each place asked about,
and its line in a plan starts and ends at the places themselves (`joined`), so
the ground between is assessed too.

A question is always sent as a POST. The router writes the first line of each
request to its log, and that line would otherwise hold the places. No message
here names a place either (ADR 0039).
"""

import datetime
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Self

import httpx

from agents.envelope import RADIUS_M

# The plan's modes, by the router's names for them (vocabulary.modes).
COSTING: Mapping[str, str] = {"drive": "auto", "cycle": "bicycle", "walk": "pedestrian"}

# The most roads one question may rule out: the router's own limit.
MOST_AVOIDED = 50

TIMEOUT_SECONDS = 10.0

# The router's own numbers for an answer that is "there is no way":
# 154 farther than it goes by this mode; 170 no road joins the places;
# 171 no road near a place; 442 no path found.
_NO_WAY: Mapping[int, str] = {
    154: "it is too far for this way of travelling",
    170: "no road joins the places",
    171: "no road the router knows is near one of the places",
    442: "there is no way between the places",
}

type Position = tuple[float, float]


class NoRoute(Exception):  # noqa: N818 - an answer, not a fault
    """The router answered: there is no way."""


class RouterFailure(Exception):  # noqa: N818 - named as the other failures are
    """The router gave no answer that was understood."""


@dataclass(frozen=True, slots=True)
class Route:
    """One way between places, as longitude and latitude."""

    line: tuple[Position, ...]
    distance_m: int
    duration_minutes: int
    # How far each place asked about is from where the way passes it, in
    # metres, in the order asked.
    gaps_m: tuple[int, ...]
    # The day of the map data the router was built from.
    data_date: datetime.date

    def geojson(self) -> dict[str, Any]:
        return {"type": "LineString", "coordinates": [list(position) for position in self.line]}

    def joined(self, places: Sequence[Position]) -> dict[str, Any]:
        """The way as a plan holds it: from the first place to the last, with
        a straight line from each to the road it is nearest."""
        line = list(self.line)
        if line[0] != places[0]:
            line.insert(0, places[0])
        if line[-1] != places[-1]:
            line.append(places[-1])
        return {"type": "LineString", "coordinates": [list(position) for position in line]}


class Router:
    """Asks one router. Use it as `async with Router(...) as router`."""

    def __init__(
        self,
        address: str,
        data_date: datetime.date,
        *,
        covers: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """`covers` names what the roads cover, for the user to read."""
        self.data_date = data_date
        self.covers = covers
        self._http = httpx.AsyncClient(base_url=address, transport=transport, timeout=httpx.Timeout(TIMEOUT_SECONDS))

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        await self._http.aclose()

    async def route(self, places: Sequence[Position], mode: str, *, avoid: Sequence[Position] = ()) -> Route:
        """The way through the places, in order. `avoid` rules out the road
        at each of its points, and not the roads that cross it (ADR 0052).
        Raises NoRoute or RouterFailure."""
        if len(places) < 2:
            raise ValueError("a route has two ends")
        if len(avoid) > MOST_AVOIDED:
            raise ValueError(f"the router rules out no more than {MOST_AVOIDED} roads at once")
        question: dict[str, Any] = {
            "locations": [_place(place) for place in places],
            "costing": COSTING[mode],
            "directions_type": "none",
            "units": "kilometers",
        }
        if avoid:
            question["exclude_locations"] = [_place(point) for point in avoid]
        return self._read(await self._ask(question), places)

    async def _ask(self, question: Mapping[str, Any]) -> Any:
        try:
            response = await self._http.post("/route", json=question)
        except httpx.HTTPError as error:
            raise RouterFailure(f"the router did not answer: {type(error).__name__}") from error
        try:
            body = response.json()
        except ValueError as error:
            raise RouterFailure(f"the router answered {response.status_code}, and not in JSON") from error
        if response.status_code == 200:
            return body
        code = body.get("error_code") if isinstance(body, dict) else None
        if isinstance(code, int) and code in _NO_WAY:
            raise NoRoute(_NO_WAY[code])
        raise RouterFailure(f"the router answered {response.status_code}, with its error {code}")

    def _read(self, body: Any, places: Sequence[Position]) -> Route:
        """The answer as a Route. The legs between the places are joined."""
        try:
            trip = body["trip"]
            line: list[Position] = []
            # Where the way passes each place: the start of each leg, and
            # the end of the last.
            passed: list[Position] = []
            for leg in trip["legs"]:
                part = decoded(leg["shape"])
                passed.append(part[0])
                # A leg starts where the one before it ended.
                line.extend(part[1:] if line and part[:1] == line[-1:] else part)
            passed.append(line[-1])
            length, seconds = float(trip["summary"]["length"]), float(trip["summary"]["time"])
            if trip["status"] != 0 or trip["units"] != "kilometers" or len(line) < 2:
                raise ValueError
            if len(passed) != len(places):
                raise ValueError
            if not (math.isfinite(length) and math.isfinite(seconds) and length >= 0 and seconds >= 0):
                raise ValueError
        except (KeyError, TypeError, ValueError, IndexError) as error:
            raise RouterFailure("the router's answer is not a route as it describes one") from error
        return Route(
            line=tuple(line),
            distance_m=round(length * 1000),
            duration_minutes=math.ceil(seconds / 60),
            gaps_m=tuple(round(apart_m(place, at)) for place, at in zip(places, passed, strict=True)),
            data_date=self.data_date,
        )


def decoded(shape: str) -> list[Position]:
    """The points of the router's encoded line: each number is the change
    from the one before, in millionths of a degree, latitude first, five bits
    to a character. Raises ValueError for text that is not one."""
    points: list[Position] = []
    latitude = longitude = 0
    values: list[int] = []
    value = shift = 0
    for character in shape:
        bits = ord(character) - 63
        if not 0 <= bits < 64:
            raise ValueError("a character no encoded line has")
        value |= (bits & 0x1F) << shift
        shift += 5
        if bits < 0x20:
            values.append(~(value >> 1) if value & 1 else value >> 1)
            value = shift = 0
    if shift or len(values) % 2:
        raise ValueError("the encoded line is cut short")
    for down, along in zip(values[::2], values[1::2], strict=True):
        latitude += down
        longitude += along
        if abs(latitude) > 90_000_000 or abs(longitude) > 180_000_000:
            raise ValueError("a point that is not on the Earth")
        points.append((longitude / 1e6, latitude / 1e6))
    return points


def apart_m(a: Position, b: Position) -> float:
    """The distance between two points over the sphere of the envelope."""
    (lon_a, lat_a), (lon_b, lat_b) = ((math.radians(x), math.radians(y)) for x, y in (a, b))
    half = math.sin((lat_b - lat_a) / 2) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin((lon_b - lon_a) / 2) ** 2
    return 2 * RADIUS_M * math.asin(min(1.0, math.sqrt(half)))


def _place(position: Position) -> dict[str, float]:
    return {"lon": position[0], "lat": position[1]}
