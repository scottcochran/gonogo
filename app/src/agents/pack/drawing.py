"""drawing.py: the PDF's map, a drawing of the briefing's own layers (ADR
0037). A server cannot draw the basemap without a browser, so the drawing
holds no basemap: the area assessed, the routes, the areas of the findings,
the coverage gaps, the places and the emergency points, with a scale. The
zoomable map is the extract.

Each kind is drawn as the web app draws it (web/src/lib/drawing.ts), with
the light theme's colours: severity by line pattern as well as colour, so a
copy printed in grey still tells the kinds apart. The PDF lists every layer
in words beside the drawing.
"""

import math
from collections.abc import Iterator, Mapping, Sequence
from typing import Any
from xml.sax.saxutils import escape

from agents.pack.routes import LEGS, places, route_name

WIDTH, HEIGHT, PAD = 640.0, 440.0, 24.0

# The light theme's colours (web/src/lib/tokens.css).
ACCENT, DANGER, CAUTION, MUTED, PROCEED, TEXT = "#0b5cad", "#b3261e", "#8a4b00", "#4a5360", "#1d6b35", "#1b1f24"

# (colour, width, dash in line widths) as web/src/lib/drawing.ts.
EDGES: dict[str, tuple[str, float, tuple[float, ...]]] = {
    "envelope": (ACCENT, 2, (4, 3)),
    "gap": (MUTED, 3, (0.5, 2)),
    "Extreme": (DANGER, 4, ()),
    "Severe": (DANGER, 3, (5, 1.5)),
    "Moderate": (CAUTION, 3, (2.5, 1.5)),
    "Minor": (MUTED, 2.5, (1, 1.5)),
    "Unknown": (MUTED, 2.5, (5, 1.5, 1, 1.5)),
}
LINES: dict[str, tuple[str, tuple[float, ...]]] = {
    "primary": (ACCENT, ()),
    "alternate": (ACCENT, (3, 2)),
    "lost": (DANGER, (1, 1.5)),
}

type Point = tuple[float, float]


def positions(node: Any) -> Iterator[Point]:
    if isinstance(node, Sequence) and len(node) >= 2 and all(isinstance(value, int | float) for value in node[:2]):
        yield float(node[0]), float(node[1])
    elif isinstance(node, Sequence) and not isinstance(node, str):
        for each in node:
            yield from positions(each)


def rings_of(geometry: Mapping[str, Any]) -> list[list[Point]]:
    """The rings of a polygon or multipolygon."""
    if geometry.get("type") == "Polygon":
        return [list(positions(ring)) for ring in geometry["coordinates"]]
    if geometry.get("type") == "MultiPolygon":
        return [list(positions(ring)) for polygon in geometry["coordinates"] for ring in polygon]
    return []


class Projection:
    """Longitude and latitude to the drawing, equirectangular at the middle
    latitude: true enough over the few hundred kilometres of a plan."""

    def __init__(self, points: Sequence[Point]) -> None:
        west, east = min(p[0] for p in points), max(p[0] for p in points)
        south, north = min(p[1] for p in points), max(p[1] for p in points)
        # A single point, or a line along a meridian, still has some area.
        if east - west < 0.01:
            west, east = west - 0.005, east + 0.005
        if north - south < 0.01:
            south, north = south - 0.005, north + 0.005
        self.west, self.north = west, north
        self.squash = math.cos(math.radians((north + south) / 2))
        wide, tall = (east - west) * self.squash, north - south
        self.scale = min((WIDTH - 2 * PAD) / wide, (HEIGHT - 2 * PAD) / tall)
        self.left = PAD + ((WIDTH - 2 * PAD) - wide * self.scale) / 2
        self.top = PAD + ((HEIGHT - 2 * PAD) - tall * self.scale) / 2
        self.middle = (north + south) / 2

    def __call__(self, point: Point) -> Point:
        lon, lat = point
        return self.left + (lon - self.west) * self.squash * self.scale, self.top + (self.north - lat) * self.scale

    def metres_per_unit(self) -> float:
        return 111_320.0 / self.scale


def _dash(width: float, pattern: tuple[float, ...]) -> str:
    return f' stroke-dasharray="{" ".join(f"{part * width:g}" for part in pattern)}"' if pattern else ""


def _path(rings: Sequence[Sequence[Point]], project: Projection, closed: bool) -> str:
    parts = []
    for ring in rings:
        points = [project(point) for point in ring]
        if points:
            parts.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points) + (" Z" if closed else ""))
    return " ".join(parts)


def _scale(project: Projection) -> str:
    """A scale bar of a round distance, about a fifth of the width."""
    target = project.metres_per_unit() * WIDTH / 5
    step = 10 ** math.floor(math.log10(target))
    metres = max(multiple * step for multiple in (1, 2, 5) if multiple * step <= target)
    length = metres / project.metres_per_unit()
    words = f"{metres / 1000:g} km" if metres >= 1000 else f"{metres:g} m"
    x, y = PAD, HEIGHT - 10
    return (
        f'<g stroke="{TEXT}" stroke-width="2"><path d="M{x},{y - 6} V{y} H{x + length:.1f} V{y - 6}" fill="none"/></g>'
        f'<text x="{x + length + 6:.1f}" y="{y}" font-size="12" fill="{TEXT}">{words}</text>'
    )


def svg(briefing: Mapping[str, Any]) -> str | None:
    """The drawing as SVG, or None when the briefing has nothing to place."""
    envelope = [g for g in (briefing.get("envelope") or {}).values() if isinstance(g, Mapping) and rings_of(g)]
    findings = [f for f in briefing.get("findings", []) if (f.get("area") or {}).get("geometry")]
    plan = briefing.get("emergency_plan") or {}
    gaps = (plan.get("communications") or {}).get("gaps", [])
    held = briefing.get("routes") or {}
    routes = [(leg, route) for leg in LEGS for route in held.get(leg, [])]

    marks = list(places(briefing))
    framing = [p for g in envelope for ring in rings_of(g) for p in ring]
    if not framing:
        framing = [p for _, route in routes for p in positions(route["geometry"]["coordinates"])]
        framing += [(c[0], c[1]) for _, _, c in marks]
    if not framing:
        return None
    project = Projection(framing)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH:g} {HEIGHT:g}" '
        f'width="{WIDTH:g}" height="{HEIGHT:g}">',
        f'<rect width="{WIDTH:g}" height="{HEIGHT:g}" fill="#ffffff" stroke="{MUTED}"/>',
    ]
    colour, width, dash = EDGES["envelope"]
    for geometry in envelope:
        out.append(
            f'<path d="{_path(rings_of(geometry), project, True)}" fill="{colour}" fill-opacity="0.04" '
            f'stroke="{colour}" stroke-width="{width}"{_dash(width, dash)}/>'
        )
    for gap in gaps:
        colour, width, dash = EDGES["gap"]
        out.append(
            f'<path d="{_path(rings_of(gap["area"]), project, True)}" fill="none" stroke="{colour}" '
            f'stroke-width="{width}" stroke-linecap="round"{_dash(width, dash)}/>'
        )
    for finding in findings:
        geometry = finding["area"]["geometry"]
        colour, width, dash = EDGES.get(finding["severity"], EDGES["Unknown"])
        rings = rings_of(geometry)
        if rings:
            out.append(
                f'<path d="{_path(rings, project, True)}" fill="{colour}" fill-opacity="0.1" '
                f'stroke="{colour}" stroke-width="{width}"{_dash(width, dash)}/>'
            )
        else:
            for x, y in (project(p) for p in positions(geometry["coordinates"])):
                out.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="none" stroke="{colour}" stroke-width="{width}"/>'
                )
    for _, route in routes:
        kind = "lost" if route.get("lost") else route.get("role", "primary")
        colour, dash = LINES.get(kind, LINES["primary"])
        line = [list(positions(route["geometry"]["coordinates"]))]
        out.append(
            f'<path d="{_path(line, project, False)}" fill="none" stroke="{colour}" stroke-width="3"'
            f' stroke-linejoin="round"{_dash(3, dash)}/>'
        )
    number = 0
    for name, kind, coordinates in marks:
        x, y = project((coordinates[0], coordinates[1]))
        if kind in ("destination", "start", "end", "place"):
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="{ACCENT}" stroke="#ffffff" stroke-width="2"/>')
            label, beside, below = name, 9, 4
        else:
            number += 1
            out.append(
                f'<rect x="{x - 6:.1f}" y="{y - 6:.1f}" width="12" height="12" fill="{PROCEED}" '
                'stroke="#ffffff" stroke-width="2"/>'
            )
            # Under its mark: a place marked at the same point has its name beside it.
            label, beside, below = str(number), -4, 19
        # The white edge is a copy under the words: WeasyPrint does not know
        # paint-order, and would draw the edge over them.
        at = f'x="{x + beside:.1f}" y="{y + below:.1f}" font-size="12"'
        out.append(f'<text {at} fill="#ffffff" stroke="#ffffff" stroke-width="3">{escape(label)}</text>')
        out.append(f'<text {at} fill="{TEXT}">{escape(label)}</text>')
    out.append(_scale(project))
    out.append("</svg>")
    return "\n".join(out)


def described(briefing: Mapping[str, Any]) -> list[str]:
    """The drawing in words, one line per kind of layer."""
    lines = []
    if briefing.get("envelope"):
        lines.append("Dashed blue outline: the area assessed.")
    held = briefing.get("routes") or {}
    for leg in LEGS:
        for route in held.get(leg, []):
            style = (
                "dotted red"
                if route.get("lost")
                else ("dashed blue" if route.get("role") == "alternate" else "solid blue")
            )
            lines.append(f"{route_name(leg, route, held.get(leg, []))}: {style} line.")
    for finding in briefing.get("findings", []):
        if (finding.get("area") or {}).get("geometry"):
            lines.append(
                f"{finding['severity']} finding, {finding['area'].get('name', finding['headline'])}: outlined."
            )
    gaps = ((briefing.get("emergency_plan") or {}).get("communications") or {}).get("gaps", [])
    if gaps:
        lines.append(f"Dotted grey outline: {len(gaps)} place(s) with no phone coverage.")
    facilities = (briefing.get("emergency_plan") or {}).get("facilities", [])
    if facilities:
        lines.append("Green squares, numbered: the emergency points, in the order of the list in the emergency plan.")
    return lines
