// Progress.test.ts: each stage says in words where it is, and the stages a
// run that ended early did not reach say they were not needed.
import { cleanup, render, screen, within } from "@testing-library/svelte";
import { afterEach, describe, expect, it } from "vitest";
import Progress from "./Progress.svelte";

function said(): string[] {
  return screen.getAllByRole("listitem").map((item) => item.textContent?.replace(/\s+/g, " ").trim() ?? "");
}

describe("Progress", () => {
  afterEach(cleanup);

  it("says which stages are done, which is in hand and which are to come", () => {
    render(Progress, { finished: ["admit-request", "intake"], going: true });
    expect(said().slice(0, 3)).toEqual([
      "✓ Checking the request Done",
      "… Confirming the plan with you In progress",
      "Working out the area to check To come",
    ]);
    const now = screen.getAllByRole("listitem").find((item) => item.getAttribute("aria-current") === "step");
    expect(now && within(now).getByText("Confirming the plan with you")).toBeTruthy();
  });

  it("announces the last stage done", () => {
    render(Progress, { finished: ["admit-request", "intake", "complete-plan", "admit-plan"], going: true });
    expect(screen.getByRole("status").textContent).toBe("Confirming the plan with you: done.");
  });

  it("folds to the step in hand while the run waits for the user", () => {
    render(Progress, { finished: ["admit-request", "intake"], going: false, folded: true });
    expect(screen.getByText("Step 2 of 7: Confirming the plan with you")).toBeTruthy();
    expect(document.querySelector("details")?.open).toBe(false);
  });

  it("folds to how many steps were done once the run has finished", () => {
    render(Progress, { finished: ["admit-request", "intake", "emergency-briefing"], going: false, over: true, folded: true });
    expect(screen.getByText("The run has finished: 1 of 7 steps done")).toBeTruthy();
  });

  it("says the stages an early ending did not reach were not needed", () => {
    render(Progress, { finished: ["admit-request", "intake", "emergency-briefing"], going: false, over: true });
    expect(said().at(-1)).toBe("Writing the briefing Not needed");
    expect(screen.queryByText("To come")).toBeNull();
  });
});
