// plan.test.ts: the plan the Confirm screen builds is a confirmed plan by the
// schema itself (app/schemas/plan), not only by its type.
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import Ajv2020 from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import { describe, expect, it } from "vitest";
import { asked, described, found, fromDraft, gaps, lineOf, stops, toPlan, typed, written, type Direction, type Form, type Found } from "./plan";

const SCHEMAS = process.env.GONOGO_SCHEMAS ?? join(import.meta.dirname, "../../../app/schemas");

function validator(): (value: unknown) => boolean {
  const ajv = new Ajv2020({ strict: false, allErrors: true });
  addFormats.default(ajv);
  for (const name of readdirSync(SCHEMAS, { withFileTypes: true }).filter((each) => each.isDirectory()).map((each) => each.name)) {
    for (const file of readdirSync(join(SCHEMAS, name)).filter((each) => each.endsWith(".schema.json"))) {
      ajv.addSchema(JSON.parse(readFileSync(join(SCHEMAS, name, file), "utf8")));
    }
  }
  const check = ajv.getSchema("urn:gonogo:schema:plan:v1#/$defs/confirmed");
  if (check === undefined) throw new Error("no confirmed plan schema");
  return (value) => check(value) as boolean;
}

const confirmed = validator();

const LEADVILLE: [number, number] = [-106.2925, 39.2508];
const DENVER: [number, number] = [-104.9903, 39.7392];

function whole(): Form {
  const form = fromDraft(
    { profile: "camping", destination: [{ name: "Turquoise Lake" }], ingress: { place: { name: "Denver" }, mode: "drive" } },
    "America/Denver",
  );
  form.destination.at = LEADVILLE;
  form.start.at = DENVER;
  form.arrive = "2026-08-14T15:00";
  form.depart = "2026-08-16T11:00";
  return form;
}

describe("fromDraft", () => {
  const denver = { place: { name: "Denver" }, mode: "drive" as const };

  it("comes back the same way when the request says nothing else", () => {
    expect(fromDraft({ ingress: denver }, "UTC").sameWayBack).toBe(true);
    expect(fromDraft({ ingress: denver, egress: denver }, "UTC").sameWayBack).toBe(true);
    expect(fromDraft({}, "UTC").sameWayBack).toBe(true);
  });

  it("shows the way back when the request goes on to another place, or comes back by other means", () => {
    const onward = fromDraft({ ingress: denver, egress: { place: { name: "Aspen" }, mode: "drive" } }, "UTC");
    expect([onward.sameWayBack, onward.end.name]).toEqual([false, "Aspen"]);
    const train = fromDraft({ ingress: denver, egress: { place: { name: "Denver" }, mode: "walk" } }, "UTC");
    expect([train.sameWayBack, train.modeBack]).toEqual([false, "walk"]);
  });
});

describe("toPlan", () => {
  it("makes a confirmed plan the schema accepts", () => {
    const made = toPlan(whole());
    expect("plan" in made && confirmed(made.plan)).toBe(true);
  });

  it("runs the way in from the start through each point to the destination, and back the same way", () => {
    const form = whole();
    form.pointsThere = [[-105.5, 39.6]];
    const made = toPlan(form);
    if (!("plan" in made)) throw new Error(made.problems.join());
    expect(made.plan.ingress.route?.coordinates).toEqual([DENVER, [-105.5, 39.6], LEADVILLE]);
    expect(made.plan.egress.route?.coordinates).toEqual([LEADVILLE, [-105.5, 39.6], DENVER]);
    expect(made.plan.egress.place).toEqual(made.plan.ingress.place);
    expect(made.plan.window).toEqual({ arrive: "2026-08-14T21:00:00Z", depart: "2026-08-16T17:00:00Z", time_zone: "America/Denver" });
  });

  it("takes another way back when asked", () => {
    const form = whole();
    form.sameWayBack = false;
    form.end = { name: "Aspen", at: [-106.8175, 39.1911] };
    form.modeBack = "cycle";
    const made = toPlan(form);
    if (!("plan" in made)) throw new Error(made.problems.join());
    expect(confirmed(made.plan)).toBe(true);
    expect(made.plan.egress.mode).toBe("cycle");
    expect(made.plan.egress.route?.coordinates.at(-1)).toEqual([-106.8175, 39.1911]);
  });

  it("names every part still missing, in plain words", () => {
    const made = toPlan(fromDraft({}, "UTC"));
    expect("problems" in made && made.problems).toEqual([
      "Choose what kind of plan this is.",
      "Mark the destination on the map.",
      "Mark where you start on the map.",
      "Give the date and time you arrive.",
      "Give the date and time you leave.",
    ]);
  });

  it("refuses a plan that leaves before it arrives", () => {
    const form = whole();
    form.depart = "2026-08-14T14:00";
    expect(toPlan(form)).toEqual({ problems: ["The time you leave must be after the time you arrive."] });
  });

  it("keeps a place the user marked but did not name", () => {
    const form = whole();
    form.destination.name = "  ";
    const made = toPlan(form);
    expect("plan" in made && confirmed(made.plan) && made.plan.destination[0]).toEqual({
      geometry: { type: "Point", coordinates: LEADVILLE },
    });
  });
});

describe("a way the router found", () => {
  const BEND: [number, number] = [-105.7, 39.5];
  const RETURN: [number, number] = [-105.8, 39.4];

  function way(form: Form, leg: Direction, line: [number, number][]): Found {
    return { asked: asked(form, leg), line, distance_m: 160_000, duration_minutes: 130, gaps_m: [0, 0] };
  }

  it("is the plan's route, and the way back is the same one reversed when it has none of its own", () => {
    const form = whole();
    form.foundThere = way(form, "there", [DENVER, BEND, LEADVILLE]);
    const made = toPlan(form);
    if (!("plan" in made)) throw new Error(made.problems.join());
    expect(confirmed(made.plan)).toBe(true);
    expect(made.plan.ingress.route?.coordinates).toEqual([DENVER, BEND, LEADVILLE]);
    expect(made.plan.egress.route?.coordinates).toEqual([LEADVILLE, BEND, DENVER]);
  });

  it("keeps its own line back, which one-way roads can part from the way there", () => {
    const form = whole();
    form.foundThere = way(form, "there", [DENVER, BEND, LEADVILLE]);
    form.foundBack = way(form, "back", [LEADVILLE, RETURN, DENVER]);
    expect(lineOf(form, "back")).toEqual([LEADVILLE, RETURN, DENVER]);
  });

  it("no longer counts once a place, a point or the way of travelling changes", () => {
    const changes: ((form: Form) => void)[] = [
      (form) => (form.start.at = [-105, 39.7]),
      (form) => form.pointsThere.push(BEND),
      (form) => (form.modeThere = "walk"),
    ];
    for (const change of changes) {
      const form = whole();
      form.foundThere = way(form, "there", [DENVER, BEND, LEADVILLE]);
      change(form);
      expect(found(form, "there")).toBeUndefined();
      expect(lineOf(form, "there")).toEqual(stops(form, "there"));
    }
    // A name is not part of what was asked.
    const form = whole();
    form.foundThere = way(form, "there", [DENVER, BEND, LEADVILLE]);
    form.start.name = "Home";
    expect(found(form, "there")).toBeDefined();
  });

  it("says which places it passes far from", () => {
    const form = whole();
    const far = { ...way(form, "there", []), gaps_m: [22_000, 3_000, 150] };
    const said = gaps(far, ["the start", "the destination"], (metres) => `${metres} m`);
    expect(said).toEqual([
      "The nearest road is 22000 m from the start. A straight line joins them.",
      "The way passes 3000 m from point 1.",
    ]);
  });
});

describe("fromDraft", () => {
  it("shows the draft's times in the destination's zone", () => {
    const form = fromDraft({ window: { arrive: "2026-08-14T21:00:00Z", depart: "2026-08-16T17:00:00Z", time_zone: "America/Denver" } }, "UTC");
    expect([form.arrive, form.depart, form.zone]).toEqual(["2026-08-14T15:00", "2026-08-16T11:00", "America/Denver"]);
  });

  it("keeps a place the draft already located", () => {
    const form = fromDraft({ destination: [{ name: "Leadville", geometry: { type: "Point", coordinates: LEADVILLE } }] }, "UTC");
    expect(form.destination).toEqual({ name: "Leadville", at: LEADVILLE });
  });
});

describe("words", () => {
  it("says what the run lacks in plain words", () => {
    expect(described(["destination.location", "ingress.route", "window.time_zone"])).toEqual([
      "where the destination is on the map",
      "the way there",
      "the destination's time zone",
    ]);
  });

  it("reads typed coordinates, latitude first", () => {
    expect(typed("39.2508, -106.2925")).toEqual(LEADVILLE);
    expect(typed("39.2508 -106.2925")).toEqual(LEADVILLE);
    expect(typed("95, 10")).toBeUndefined();
    expect(typed("Leadville")).toBeUndefined();
    expect(written(LEADVILLE)).toBe("39.2508, -106.2925");
  });
});
