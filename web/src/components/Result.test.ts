// Result.test.ts: how a run ended, in words: each refusal with its reason
// and when to try again, and the service's own guidance when it sent some.
import { cleanup, render, screen } from "@testing-library/svelte";
import { afterEach, describe, expect, it } from "vitest";
import { sentence } from "../lib/policy";
import Result from "./Result.svelte";

const GUIDANCE = {
  instructions: [{ key: "act-now", text: "Act now." }],
  numbers: [{ service: "Emergency services", number: "911" }],
};

describe("Result", () => {
  afterEach(cleanup);

  it("gives each refusal and when to try again", () => {
    render(Result, {
      ended: {
        kind: "refused",
        refusals: [{ rule: "session-runs-day", text: "Too many today.", retry_at: "2026-12-14T09:00:00Z" }],
        guidance: GUIDANCE,
      },
    });
    expect(screen.getByText("The request was not taken.")).toBeTruthy();
    expect(screen.getByText(/Too many today\. You can try again after/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "911" }).getAttribute("href")).toBe("tel:911");
  });

  it("tells someone in an emergency to act now when the service sent no guidance", () => {
    render(Result, { ended: { kind: "emergency", reason: "distress", guidance: {} } });
    expect(screen.getByText("This looks like an emergency.")).toBeTruthy();
    expect(screen.getByText(sentence("act-now"))).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "What to do now" })).toBeNull();
  });

  it("never says a plan that was not assessed is safe", () => {
    render(Result, { ended: { kind: "not-assessed" } });
    expect(screen.getByText(/Nothing in this run says it is safe to go/)).toBeTruthy();
  });
});
