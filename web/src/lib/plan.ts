// plan.ts: the plan the user confirms (ADR 0017, 0044). The run asks for it
// at an interrupt, with the draft intake made, the parts it lacks, and what
// was wrong with the last answer. The user marks each place and the points a
// way passes through. The way between them is the router's when the user
// asked for it (ADR 0024), and otherwise a straight line from each to the next.
import type { Leg, Plan, Position } from "../generated/plan";
import { toLocal, toUtc } from "./time";

export type Profile = Plan["profile"];
export type Mode = Leg["mode"];

export const PROFILES: Record<Profile, string> = {
  travel: "Travel",
  camping: "Camping",
  event: "An event",
  mission: "A mission",
  "emergency-response": "Emergency response",
};

export const MODES: Record<Mode, string> = { drive: "Driving", cycle: "Cycling", walk: "Walking" };

// What the run asks (app/src/agents/graph/plan.py).
export interface Question {
  ask: "plan";
  draft: Partial<Plan>;
  missing: string[];
  problem?: string;
}

const PARTS: Record<string, string> = {
  profile: "what kind of plan this is",
  destination: "where you are going",
  "destination.location": "where the destination is on the map",
  "ingress.place": "where you start",
  "ingress.location": "where you start, on the map",
  "ingress.mode": "how you travel there",
  "ingress.route": "the way there",
  "egress.place": "where you go afterwards",
  "egress.location": "where you go afterwards, on the map",
  "egress.mode": "how you travel back",
  "egress.route": "the way back",
  "window.arrive": "when you arrive",
  "window.depart": "when you leave",
  "window.time_zone": "the destination's time zone",
};

export function described(missing: readonly string[]): string[] {
  return missing.map((part) => PARTS[part] ?? part);
}

export interface Mark {
  name: string;
  at?: Position;
}

// A way the router found, and what it was asked. It counts only while the
// form still asks the same: a place moved since then has no way found.
export interface Found {
  asked: string;
  line: Position[];
  distance_m: number;
  duration_minutes: number;
  gaps_m: number[];
}

export interface Form {
  profile?: Profile;
  destination: Mark;
  start: Mark;
  modeThere: Mode;
  pointsThere: Position[];
  foundThere?: Found | undefined;
  sameWayBack: boolean;
  end: Mark;
  modeBack: Mode;
  pointsBack: Position[];
  foundBack?: Found | undefined;
  arrive: string;
  depart: string;
  zone: string;
}

function point(place: { geometry?: { type: string; coordinates: unknown } } | undefined): Position | undefined {
  const geometry = place?.geometry;
  if (geometry?.type !== "Point" || !Array.isArray(geometry.coordinates)) return undefined;
  const [lon, lat] = geometry.coordinates as unknown[];
  return typeof lon === "number" && typeof lat === "number" ? [lon, lat] : undefined;
}

function mark(place: { name?: string; geometry?: { type: string; coordinates: unknown } } | undefined): Mark {
  const at = point(place);
  return at === undefined ? { name: place?.name ?? "" } : { name: place?.name ?? "", at };
}

// Whether the draft comes back the way it went: to the same place, by the
// same means. One that says otherwise must be shown, or the user would confirm
// a way out they did not ask for.
function returns(draft: Partial<Plan>): boolean {
  const there = draft.ingress;
  const back = draft.egress;
  if (back?.mode !== undefined && there?.mode !== undefined && back.mode !== there.mode) return false;
  if (back?.place === undefined) return true;
  const name = (place: { name?: string } | undefined): string => (place?.name ?? "").trim().toLowerCase();
  return (
    name(back.place) === name(there?.place) &&
    (point(back.place) ?? []).join() === (point(there?.place) ?? []).join()
  );
}

// The form as the draft fills it. The way back starts as the way in
// reversed, as the run's draft does, unless the request said otherwise.
export function fromDraft(draft: Partial<Plan>, zone: string): Form {
  const window = draft.window;
  const timeZone = window?.time_zone ?? zone;
  const form: Form = {
    destination: mark(draft.destination?.[0]),
    start: mark(draft.ingress?.place),
    modeThere: draft.ingress?.mode ?? "drive",
    pointsThere: [],
    sameWayBack: returns(draft),
    end: mark(draft.egress?.place ?? draft.ingress?.place),
    modeBack: draft.egress?.mode ?? draft.ingress?.mode ?? "drive",
    pointsBack: [],
    arrive: window?.arrive ? toLocal(window.arrive, timeZone) : "",
    depart: window?.depart ? toLocal(window.depart, timeZone) : "",
    zone: timeZone,
  };
  if (draft.profile !== undefined) form.profile = draft.profile;
  return form;
}

export type Direction = "there" | "back";

// The places a way runs through, in order, as far as they are marked.
export function stops(form: Form, leg: Direction): Position[] {
  const known = (all: (Position | undefined)[]): Position[] => all.filter((each) => each !== undefined);
  const there = [form.start.at, ...form.pointsThere, form.destination.at];
  if (leg === "there") return known(there);
  return known(form.sameWayBack ? there.reverse() : [form.destination.at, ...form.pointsBack, form.end.at]);
}

export function modeOf(form: Form, leg: Direction): Mode {
  return leg === "there" || form.sameWayBack ? form.modeThere : form.modeBack;
}

// What the router would be asked now, to compare with what it was asked.
export function asked(form: Form, leg: Direction): string {
  return JSON.stringify([modeOf(form, leg), stops(form, leg)]);
}

// The way found for the leg, while it still answers what the form asks.
export function found(form: Form, leg: Direction): Found | undefined {
  const way = leg === "there" ? form.foundThere : form.foundBack;
  return way !== undefined && way.asked === asked(form, leg) ? way : undefined;
}

// The line of a leg. A way back the same way with none of its own is the way
// there, reversed.
export function lineOf(form: Form, leg: Direction): Position[] {
  const way = found(form, leg);
  if (way !== undefined) return way.line;
  if (leg === "back" && form.sameWayBack) return [...lineOf(form, "there")].reverse();
  return stops(form, leg);
}

// A place this far from the way is told to the user, in metres. Nearer is a
// car park or a wide road.
const FAR_M = 200;

// Which places the way passes far from, in words.
export function gaps(way: Found, ends: readonly [string, string], said: (metres: number) => string): string[] {
  const last = way.gaps_m.length - 1;
  return way.gaps_m.flatMap((metres, index) => {
    if (metres <= FAR_M) return [];
    if (index === 0) return [`The nearest road is ${said(metres)} from ${ends[0]}. A straight line joins them.`];
    if (index === last) return [`The nearest road is ${said(metres)} from ${ends[1]}. A straight line joins them.`];
    return [`The way passes ${said(metres)} from point ${index}.`];
  });
}

function place(each: Mark, at: Position): Plan["destination"][number] {
  const name = each.name.trim();
  return name === "" ? { geometry: { type: "Point", coordinates: at } } : { name, geometry: { type: "Point", coordinates: at } };
}

// The confirmed plan, or what is still wrong with the form, in plain words.
export function toPlan(form: Form): { plan: Plan } | { problems: string[] } {
  const problems: string[] = [];
  const end = form.sameWayBack ? form.start : form.end;
  if (form.profile === undefined) problems.push("Choose what kind of plan this is.");
  if (form.destination.at === undefined) problems.push("Mark the destination on the map.");
  if (form.start.at === undefined) problems.push("Mark where you start on the map.");
  if (!form.sameWayBack && form.end.at === undefined) problems.push("Mark where you go afterwards on the map.");
  const arrive = toUtc(form.arrive, form.zone);
  const depart = toUtc(form.depart, form.zone);
  if (arrive === undefined) problems.push("Give the date and time you arrive.");
  if (depart === undefined) problems.push("Give the date and time you leave.");
  if (arrive !== undefined && depart !== undefined && depart <= arrive) {
    problems.push("The time you leave must be after the time you arrive.");
  }
  if (
    problems.length > 0 ||
    form.profile === undefined ||
    form.destination.at === undefined ||
    form.start.at === undefined ||
    end.at === undefined ||
    arrive === undefined ||
    depart === undefined
  ) {
    return { problems };
  }
  const [a, b, ...rest] = lineOf(form, "there");
  const [c, d, ...others] = lineOf(form, "back");
  if (a === undefined || b === undefined || c === undefined || d === undefined) return { problems: ["Mark the route."] };
  return {
    plan: {
      profile: form.profile,
      destination: [place(form.destination, form.destination.at)],
      ingress: { place: place(form.start, form.start.at), mode: form.modeThere, route: { type: "LineString", coordinates: [a, b, ...rest] } },
      egress: {
        place: place(end, end.at),
        mode: form.sameWayBack ? form.modeThere : form.modeBack,
        route: { type: "LineString", coordinates: [c, d, ...others] },
      },
      window: { arrive, depart, time_zone: form.zone },
    },
  };
}

// "39.2508, -106.2925" as typed, latitude first as people say it.
export function typed(text: string): Position | undefined {
  const match = /^\s*(-?\d+(?:\.\d+)?)\s*[,\s]\s*(-?\d+(?:\.\d+)?)\s*$/.exec(text);
  if (match === null) return undefined;
  const lat = Number(match[1]);
  const lon = Number(match[2]);
  if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return undefined;
  return [lon, lat];
}

export function written(at: Position): string {
  const [lon, lat] = at;
  return `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
}
