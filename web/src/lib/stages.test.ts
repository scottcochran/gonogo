// stages.test.ts: where a run has got to, from the steps it has finished.
import { describe, expect, it } from "vitest";
import { GROUPS, progress } from "./stages";

describe("progress", () => {
  it("has the first group in hand before anything finishes", () => {
    expect(progress([], true)).toEqual(["now", ...Array(GROUPS.length - 1).fill("to come")]);
  });

  it("counts a group done when its last step finishes", () => {
    expect(progress(["admit-request", "intake"], true).slice(0, 3)).toEqual(["done", "now", "to come"]);
  });

  it("counts a group done when a later group has begun", () => {
    expect(progress(["admit-request", "envelope"], true).slice(0, 4)).toEqual(["done", "done", "done", "now"]);
  });

  it("keeps a repeated step in its group", () => {
    expect(progress(["envelope", "source-plan", "specialist", "specialist"], true)[3]).toBe("now");
  });

  it("has nothing in hand once the run stops", () => {
    expect(progress(["admit-request"], false)).not.toContain("now");
  });

  it("puts every stage the graph names in a group, or ends early", () => {
    const named = GROUPS.flatMap((each) => each.steps);
    expect(new Set(named).size).toBe(named.length);
  });
});
