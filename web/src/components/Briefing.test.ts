// Briefing.test.ts: the briefing screen, on the schema's own examples (ADR
// 0020, 0030, 0031). Every class of verdict shows the same sections; an
// emergency puts the fixed text first; a briefing policy could not assess
// says so first; one past its time is marked before anything else. The map
// needs a browser, so it is left out here and checked by the interface tests.
import { cleanup, render, screen, within } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FAILURE } from "../lib/briefing";
import { sentence } from "../lib/policy";
import { example } from "../testing/examples";
import Briefing from "./Briefing.svelte";

vi.mock("./BriefingMap.svelte", () => ({ default: () => undefined }));

const BEFORE = new Date("2026-07-18T03:00:00Z");
const AFTER = new Date("2026-07-19T00:00:00Z");

function first(): Element | null {
  return document.querySelector(".text")?.firstElementChild ?? null;
}

describe("Briefing", () => {
  afterEach(cleanup);

  it("states a negative verdict by word, with policy's sentence, its reasons and its sources", () => {
    const briefing = example("assessed-do-not-proceed");
    render(Briefing, { briefing, now: BEFORE });
    expect(screen.getByRole("heading", { level: 2, name: "Not recommended" })).toBeTruthy();
    expect(screen.getByText("Not recommended. The reasons are listed below, each with its source.")).toBeTruthy();
    expect(screen.getByText(/An official closure covers the plan/)).toBeTruthy();
    expect(screen.getByText(/Every way out is lost/)).toBeTruthy();
    expect(screen.getByText(/Short of: USGS earthquakes/)).toBeTruthy();
    expect(screen.queryByText("Out of date.")).toBeNull();
  });

  it("shows every class with the same sections", () => {
    for (const name of ["assessed-proceed", "assessed-do-not-proceed"] as const) {
      render(Briefing, { briefing: example(name), now: BEFORE });
      for (const heading of [
        "What the verdict rests on",
        "What the sources reported",
        "If it goes wrong",
        "Ways in and out",
        "Sources checked",
        "What was assessed",
      ]) {
        expect(screen.getByRole("heading", { level: 2, name: heading })).toBeTruthy();
      }
      cleanup();
    }
  });

  it("gives each condition its turn-back trigger", () => {
    render(Briefing, { briefing: example("assessed-proceed"), now: BEFORE });
    expect(screen.getByRole("heading", { level: 2, name: "No reason found not to go" })).toBeTruthy();
    expect(screen.getAllByText("If it comes about, leave by the way out.")).toHaveLength(2);
  });

  it("names the closure a way out goes round", () => {
    const briefing = example("assessed-proceed");
    const way = briefing.routes?.egress[0];
    const finding = briefing.findings?.[0];
    if (way === undefined || finding === undefined) throw new Error("no way out, or no finding");
    Object.assign(way, { avoids: [finding.id], lost: false });
    render(Briefing, { briefing, now: BEFORE });
    const said = screen.getByText(/It goes round a closure, and is not the way in your plan/);
    expect(said.textContent).toContain(finding.headline);
  });

  it("says why there is no second way out, and never calls a way open that no source spoke for", () => {
    const briefing = example("assessed-proceed");
    if (briefing.routes === undefined) throw new Error("the example has no routes");
    briefing.routes.egress = briefing.routes.egress.filter((route) => route.role === "primary");
    briefing.routes.no_second_way = "none-found";
    render(Briefing, { briefing, now: BEFORE });
    expect(screen.getByText("No second way out was found that stands apart from the first.")).toBeTruthy();
    expect(screen.getByText(/No source reported a closure on it/)).toBeTruthy();
    const ways = screen.getByRole("region", { name: "Ways in and out" });
    expect(ways.textContent).not.toMatch(/\bopen\b/i);
  });

  it("counts the records that cannot tell of a risk, beside their source", () => {
    render(Briefing, { briefing: example("assessed-do-not-proceed"), now: BEFORE });
    expect(screen.getByText("2 records here cannot tell of a risk, and are not listed.")).toBeTruthy();
  });

  it("lists the findings by domain, each with its severity and place", () => {
    render(Briefing, { briefing: example("assessed-do-not-proceed"), now: BEFORE });
    const traffic = screen.getByRole("table", { name: "Access and traffic" });
    expect(within(traffic).getByRole("link", { name: "Bear Lake Road closed beyond Moraine Park" })).toBeTruthy();
    expect(within(traffic).getByText("Severe")).toBeTruthy();
    expect(within(traffic).getByText("Bear Lake Road beyond Moraine Park")).toBeTruthy();
  });

  it("marks a briefing past its time before anything else", () => {
    render(Briefing, { briefing: example("assessed-proceed"), now: AFTER });
    expect(first()?.textContent).toMatch(/^Out of date\./);
  });

  it("says first that a briefing was not assessed, in the app's own words", () => {
    render(Briefing, { briefing: example("not-assessed"), now: AFTER });
    expect(first()?.textContent).toBe(FAILURE.notice);
    expect(screen.getByRole("heading", { level: 2, name: "Not recommended" })).toBeTruthy();
    expect(screen.getByText(FAILURE.sentence)).toBeTruthy();
    expect(screen.queryByText("Out of date.")).toBeNull();
    expect(screen.getByRole("heading", { level: 2, name: "Sources checked" })).toBeTruthy();
  });

  it("puts the emergency text first, once, with no verdict", () => {
    const guidance = {
      instructions: [
        { key: "act-now", text: sentence("act-now") },
        { key: "tell-someone", text: sentence("tell-someone") },
      ],
    };
    render(Briefing, { briefing: example("emergency"), ended: { kind: "emergency", guidance }, now: AFTER });
    expect(screen.getAllByText(sentence("act-now"))).toHaveLength(1);
    expect(screen.getByText(sentence("tell-someone"))).toBeTruthy();
    const opening = first();
    expect(opening?.querySelector("h2")?.textContent).toBe("If anyone is in danger now");
    expect(opening?.textContent).toContain(sentence("act-now"));
    expect(screen.queryByRole("heading", { name: "What the verdict rests on" })).toBeNull();
    expect(screen.getByText(/The place as understood: Bear Lake, Rocky Mountain National Park/)).toBeTruthy();
  });
});
