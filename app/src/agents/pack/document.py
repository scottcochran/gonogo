"""document.py: the pack's briefing as a tagged PDF, PDF/UA-1 (ADR 0037).

HTML and CSS rendered by WeasyPrint, in the light theme. The stamp, check
again before you go with the times and the policy digest, is the first thing
on the first page and in the margin of every page. What the pack leaves out
is named next. The emergency plan has a page of its own, to be printed and
carried. The map is a drawing of the briefing's layers, described in words
beside it.

Rendering never reaches the network: the only address the document may name
is the drawing's own data: address.
"""

import base64
import datetime
import os
import sys
import zoneinfo
from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path
from typing import Any

from agents.pack.drawing import described, svg
from agents.pack.routes import LEGS, route_name
from agents.pack.stamp import CHECK_AGAIN, OSM, OSM_LICENCE, Stamp
from agents.pack.withheld import Left
from agents.pack.words import (
    DOMAIN_WORDS,
    FACILITY_LIMITS,
    FACILITY_WORDS,
    FAILURE_NOTICE,
    FAILURE_SENTENCE,
    FAILURE_WORD,
    MODE_WORDS,
    NO_SECOND_WAY_WORDS,
    PROFILE_WORDS,
    VERDICT_WORDS,
    blocker,
    condition,
    distance,
    duration,
    left_out,
    none_listed,
    shortfall,
    status,
)

STYLE = """
@page {
  size: A4;
  margin: 22mm 16mm 18mm;
  @top-center { content: string(check) " " string(times); font-size: 8pt; color: #1b1f24; }
  @bottom-left { content: string(digest); font-size: 6.5pt; color: #1b1f24; }
  @bottom-right { content: "Page " counter(page) " of " counter(pages); font-size: 8pt; }
}
html { font-family: sans-serif; font-size: 10.5pt; line-height: 1.4; color: #1b1f24; }
h1 { font-size: 18pt; margin: 0 0 4mm; }
h2 { font-size: 13pt; margin: 7mm 0 2mm; break-after: avoid; }
h3 { font-size: 11pt; margin: 4mm 0 1mm; break-after: avoid; }
.stamp { border: 2pt solid #1b1f24; padding: 3mm 4mm; margin-bottom: 5mm; }
.stamp p { margin: 0 0 1mm; }
.stamp .first { font-size: 14pt; font-weight: bold; string-set: check content(); }
.stamp .times { string-set: times content(); }
.stamp .digest { string-set: digest content(); }
.left { border: 1.5pt solid #b3261e; padding: 3mm 4mm; margin-bottom: 5mm; }
.verdict { font-size: 15pt; font-weight: bold; margin: 0 0 1mm; }
.emergency { break-before: page; }
table { border-collapse: collapse; width: 100%; margin: 2mm 0; }
th, td { border: 0.5pt solid #4a5360; padding: 1.5mm 2mm; text-align: left; vertical-align: top; }
img { width: 100%; height: auto; }
.muted { color: #4a5360; }
a { color: #0b5cad; }
"""


def _when(utc: str | None, zone: str | None) -> str:
    """A time in the plan's zone, with UTC beside it."""
    if not utc:
        return "not given"
    instant = datetime.datetime.fromisoformat(utc.replace("Z", "+00:00"))
    plain = instant.strftime("%d %b %Y, %H:%M UTC")
    if not zone:
        return plain
    try:
        local = instant.astimezone(zoneinfo.ZoneInfo(zone))
    except zoneinfo.ZoneInfoNotFoundError:
        return plain
    return f"{local.strftime('%d %b %Y, %H:%M %Z')} ({instant.strftime('%H:%M UTC')})"


def _list(items: Sequence[str], kind: str = "ul") -> str:
    return f"<{kind}>" + "".join(f"<li>{item}</li>" for item in items) + f"</{kind}>" if items else ""


def _left(left: Sequence[Left]) -> str:
    if not left:
        return ""
    items = []
    for each in left:
        parts = []
        if each.findings:
            domains = ", ".join(DOMAIN_WORDS.get(d, d) for d in sorted(each.domains))
            parts.append(f"{each.findings} finding(s), {escape(domains)}")
        if each.facilities:
            parts.append(f"{each.facilities} emergency point(s)")
        if each.gaps:
            parts.append(f"{each.gaps} place(s) with no phone coverage")
        link = f' <a href="{escape(each.link)}">{escape(each.link)}</a>' if each.link else ""
        items.append(f"<strong>{escape(each.name)}</strong>: {'; '.join(parts)}.{link}")
    return (
        '<section class="left" aria-labelledby="left-heading"><h2 id="left-heading">Not in this pack</h2>'
        "<p>These sources do not allow their results to be passed on, so this pack leaves them out. "
        "The verdict below still counts them. Check each yourself before you go.</p>" + _list(items) + "</section>"
    )


class _Reader:
    """What the sections share: the briefing, its zone, and its findings by id."""

    def __init__(self, briefing: Mapping[str, Any], original: Mapping[str, Any]) -> None:
        self.briefing = briefing
        self.zone = ((briefing.get("plan") or {}).get("window") or {}).get("time_zone")
        self.findings = {f["id"]: f for f in briefing.get("findings", [])}
        # Findings left out are still named, by their source, where the
        # verdict rests on them.
        names = {line["id"]: line["name"] for line in original.get("sources", [])}
        self.sources = {f["id"]: names.get(f["source"]["id"], f["source"]["id"]) for f in original.get("findings", [])}

    def at(self, utc: str | None) -> str:
        return _when(utc, self.zone)

    def headline(self, finding: str) -> str:
        if finding in self.findings:
            return escape(self.findings[finding]["headline"])
        if finding in self.sources:
            return f"A finding from {escape(self.sources[finding])}, which is not in this pack"
        return escape(finding)


def _numbers(numbers: Sequence[Mapping[str, str]]) -> str:
    return _list([f"{escape(n['service'])}: <strong>{escape(n['number'])}</strong>" for n in numbers])


def _verdict(r: _Reader, numbers: Sequence[Mapping[str, str]]) -> str:
    b = r.briefing
    kind = b["outcome"]["kind"]
    out = []
    if kind == "emergency":
        out.append(
            '<p class="verdict">This looks like an emergency.</p>'
            "<p>There is no verdict on a plan. If anyone is in danger now, contact the emergency services:</p>"
            + _numbers(numbers)
        )
    elif kind == "not-assessed" or "verdict" not in b:
        out.append(f"<p><strong>{escape(FAILURE_NOTICE)}</strong></p>")
        out.append(f'<p class="verdict">{escape(FAILURE_WORD)}</p><p>{escape(FAILURE_SENTENCE)}</p>')
    else:
        verdict = b["verdict"]
        out.append(f'<p class="verdict">{escape(VERDICT_WORDS.get(verdict["class"], verdict["class"]))}</p>')
        out.append(f"<p>{escape(verdict['sentence'])}</p>")
        out.append(f"<p>Made {escape(r.at(b['generated']))}. Reliable until {escape(r.at(b.get('valid_until')))}.</p>")
        rests = []
        rests += [
            escape(blocker(e["rule"])) + (f" {r.headline(e['finding'])}" if "finding" in e else "")
            for e in verdict.get("blockers", [])
        ]
        rests += [
            escape(shortfall(e, r.findings[e["finding"]]["headline"] if e.get("finding") in r.findings else None))
            for e in verdict.get("shortfalls", [])
        ]
        rests += [
            (f"{r.headline(e['finding'])}. " if "finding" in e else "") + escape(condition(e["rule"]))
            for e in verdict.get("conditions", [])
        ]
        if rests:
            out.append('<h2 id="rests-heading">What the verdict rests on</h2>' + _list(rests))
    if "summary" in b:
        out.append(f"<h2>Summary</h2><p>{escape(b['summary']['text'])}</p>")
    return "".join(out)


def _plan(r: _Reader) -> str:
    plan = r.briefing.get("plan")
    if not plan:
        return ""
    rows = [("Kind of plan", PROFILE_WORDS.get(plan["profile"], plan["profile"]))]
    for place in plan.get("destination", []):
        rows.append(("Destination", place.get("name", "")))
    for leg, word in (("ingress", "Start"), ("egress", "End")):
        if leg in plan:
            rows.append(
                (word, f"{plan[leg]['place'].get('name', '')}, {MODE_WORDS.get(plan[leg]['mode'], plan[leg]['mode'])}")
            )
    window = plan.get("window") or {}
    if window:
        rows.append(("Arrive", r.at(window.get("arrive"))))
        rows.append(("Leave", r.at(window.get("depart"))))
    body = "".join(f"<tr><th scope='row'>{escape(k)}</th><td>{escape(v)}</td></tr>" for k, v in rows)
    return f"<h2>The plan</h2><table>{body}</table>"


def _map(r: _Reader, extract: bool) -> str:
    drawing = svg(r.briefing)
    if drawing is None:
        return ""
    data = base64.b64encode(drawing.encode("utf-8")).decode("ascii")
    alt = (
        "A drawing of the area assessed, the routes and the findings, with no base map. "
        "The list below says what it shows."
    )
    return (
        '<h2>Map</h2><p class="muted">A drawing of the briefing\'s layers, with no base map.'
        + (" The map extract in this pack can be zoomed." if extract else "")
        + "</p>"
        f'<img src="data:image/svg+xml;base64,{data}" alt="{escape(alt)}">'
        + _list([escape(x) for x in described(r.briefing)])
    )


def _findings(r: _Reader) -> str:
    findings = r.briefing.get("findings", [])
    if not findings:
        return "<h2>Findings</h2><p>No finding in this pack met the plan.</p>"
    out = ["<h2>Findings</h2>"]
    for domain, words in DOMAIN_WORDS.items():
        group = [f for f in findings if f["domain"] == domain]
        if not group:
            continue
        out.append(f"<h3>{escape(words)}</h3>")
        for f in group:
            period = f"From {r.at(f['effective'])}, " if "effective" in f else "In effect "
            period += f"until {r.at(f['expires'])}" if "expires" in f else "with no end given"
            out.append(
                f"<p><strong>{escape(f['headline'])}</strong><br>"
                f"{escape(f['severity'])}, {escape(f['urgency'])}, {escape(f['certainty'].lower())}. "
                f"{escape(f['area'].get('name', ''))}. {escape(period)}.<br>"
                f'<a href="{escape(f["link"])}">{escape(f["link"])}</a></p>'
            )
    return "".join(out)


def _routes(r: _Reader) -> str:
    held = r.briefing.get("routes") or {}
    headlines = {found["id"]: found["headline"] for found in r.briefing.get("findings", [])}
    rows = []
    for leg in LEGS:
        for route in held.get(leg, []):
            far = distance(route["distance_m"]) if "distance_m" in route else ""
            long = f"about {duration(route['duration_minutes'])}" if "duration_minutes" in route else ""
            state = ""
            if route.get("lost"):
                state = "Lost: a closure lies on it with no way round"
            elif route.get("avoids"):
                state = f"Goes round: {'; '.join(headlines.get(each, each) for each in route['avoids'])}"
            rows.append(
                f"<tr><td>{escape(route_name(leg, route, held.get(leg, [])))}</td>"
                f"<td>{far}</td><td>{long}</td><td>{escape(state)}</td></tr>"
            )
    if not rows:
        return ""
    head = "<tr>" + "".join(f"<th scope='col'>{each}</th>" for each in ("Route", "Distance", "Time", "Note")) + "</tr>"
    notes = []
    if any("independent" in route and route["independent"] for route in held.get("egress", [])):
        notes.append("The alternate way out uses other roads than the main one, except near each end.")
    if "no_second_way" in held:
        notes.append(NO_SECOND_WAY_WORDS[held["no_second_way"]])
    if "data_date" in held:
        notes.append(f"Routes from map data of {held['data_date']}.")
    said = "".join(f"<p>{escape(note)}</p>" for note in notes)
    return f"<h2>Ways in and out</h2><table>{head}{''.join(rows)}</table>{said}"


def _sources(r: _Reader) -> str:
    rows = []
    for line in r.briefing.get("sources", []):
        said = f"{status(line)}. {left_out(line)}" if left_out(line) else status(line)
        rows.append(
            f"<tr><td>{escape(line['name'])}</td><td>{escape(said)}</td>"
            f'<td><a href="{escape(line["link"])}">{escape(line["link"])}</a></td></tr>'
        )
    head = "<tr><th scope='col'>Source</th><th scope='col'>What it said</th><th scope='col'>Link</th></tr>"
    return f"<h2>Sources checked</h2><table>{head}{''.join(rows)}</table>"


def _emergency(r: _Reader, numbers: Sequence[Mapping[str, str]]) -> str:
    plan = r.briefing.get("emergency_plan") or {}
    out = [
        '<section class="emergency" aria-labelledby="emergency-heading">',
        '<h1 id="emergency-heading">Emergency plan</h1>',
    ]
    out.append(f"<p><strong>{escape(CHECK_AGAIN)}</strong> Print this page and carry it.</p>")
    out.append("<h2>Numbers</h2>" + _numbers(plan.get("numbers") or numbers))
    instructions = plan.get("instructions", [])
    if instructions:
        out.append("<h2>What to do</h2>" + _list([escape(i["text"]) for i in instructions]))
    facilities = plan.get("facilities", [])
    if facilities:
        items = []
        for f in facilities:
            lon, lat = f["location"]["coordinates"][:2]
            far = f", {distance(f['distance_m'])} away" if "distance_m" in f else ""
            items.append(
                f"{escape(FACILITY_WORDS.get(f['kind'], f['kind']))}: {escape(f['name'])}{far}, at {lat:.4f}, {lon:.4f}"
            )
        # Numbered, as their marks are on the map.
        out.append("<h2>Nearest help</h2>" + _list(items, "ol"))
        out.append(f"<p>{escape(FACILITY_LIMITS)}</p>")
    none = none_listed(plan)
    if none:
        heading = "" if facilities else "<h2>Nearest help</h2>"
        out.append(heading + "".join(f"<p>{escape(each)}</p>" for each in none))
    triggers = plan.get("triggers", [])
    if triggers:
        held = r.briefing.get("routes") or {}
        names = {route["id"]: route_name(leg, route, held.get(leg, [])) for leg in LEGS for route in held.get(leg, [])}
        out.append(
            "<h2>When to turn back</h2>"
            + _list(
                [
                    f"{r.headline(t['finding'])}. If it comes about, take the "
                    f"{escape(names.get(t['route'], t['route']).lower())}."
                    for t in triggers
                ]
            )
        )
    check_ins = plan.get("check_ins", [])
    if check_ins:
        out.append("<h2>Check in</h2>" + _list([escape(r.at(t)) for t in check_ins]))
    gaps = (plan.get("communications") or {}).get("gaps", [])
    if gaps:
        out.append(
            f"<h2>No phone coverage</h2><p>{len(gaps)} place(s) on this plan have no phone coverage. "
            "They are on the map.</p>"
        )
    out.append("</section>")
    return "".join(out)


def html(
    briefing: Mapping[str, Any],
    original: Mapping[str, Any],
    left: Sequence[Left],
    stamp: Stamp,
    numbers: Sequence[Mapping[str, str]],
    attributions: Sequence[str],
    extract: bool,
) -> str:
    """The document. `briefing` is the pack's copy, `original` the briefing
    as the service holds it, for naming what was left out. `extract` says
    whether the pack holds a map extract."""
    r = _Reader(briefing, original)
    notices = _list([escape(n["text"]) for n in briefing.get("notices", [])])
    credited = _list([escape(a) for a in [f"Routes and places: {OSM}, {OSM_LICENCE}", *attributions]])
    body = (
        '<div class="stamp">'
        + "".join(
            f'<p class="{("first", "times", "digest")[i]}">{escape(line)}</p>' for i, line in enumerate(stamp.lines())
        )
        + "</div>"
        "<h1>gonogo briefing</h1>"
        + _left(left)
        + _verdict(r, numbers)
        + (f"<h2>Notices</h2>{notices}" if notices else "")
        + _plan(r)
        + _map(r, extract)
        + _findings(r)
        + _routes(r)
        + _sources(r)
        + f"<h2>Credits</h2>{credited}"
        + _emergency(r, numbers)
    )
    return (
        '<!DOCTYPE html><html lang="en-US"><head><meta charset="utf-8">'
        f"<title>gonogo briefing, made {escape(stamp.generated)}</title>"
        f'<meta name="description" content="{escape(stamp.text())}">'
        f'<meta name="generator" content="gonogo"><style>{STYLE}</style></head>'
        f"<body>{body}</body></html>"
    )


# Where Homebrew keeps pango on a Mac. The Python uv installs looks for a
# library in the system's folders only, and macOS drops this variable when a
# system program such as bash starts another, so it is set here, in the
# process that needs it.
HOMEBREW = Path("/opt/homebrew/lib")


def _find_pango() -> None:
    if sys.platform == "darwin" and HOMEBREW.is_dir():
        os.environ.setdefault("DYLD_FALLBACK_LIBRARY_PATH", f"{HOMEBREW}:/usr/local/lib:/usr/lib")


def pdf(document: str) -> bytes:
    """The document as PDF/UA-1. The fetcher allows data: addresses only,
    and a failure to read one stops the rendering."""
    _find_pango()
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher

    fetcher = URLFetcher(allowed_protocols={"data"}, fail_on_errors=True)
    rendered = HTML(string=document, url_fetcher=fetcher).write_pdf(pdf_variant="pdf/ua-1")
    if rendered is None:
        raise RuntimeError("WeasyPrint wrote no PDF")
    return bytes(rendered)
