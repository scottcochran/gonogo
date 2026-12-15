// routes.test.ts: which screen each address names.
import { describe, expect, it } from "vitest";
import { href, route } from "./routes";

const RUN = "local-019c1a2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b";

describe("routes", () => {
  it.each([
    ["", { screen: "ask" }],
    ["#", { screen: "ask" }],
    ["#/", { screen: "ask" }],
    ["#/accessibility", { screen: "accessibility" }],
    ["#/open", { screen: "open" }],
    [`#/runs/${RUN}`, { screen: "run", run: RUN }],
    ["#/runs/not-a-run", { screen: "missing" }],
    [`#/runs/mars-${RUN.slice(6)}`, { screen: "missing" }],
    ["#/elsewhere", { screen: "missing" }],
  ])("%s", (hash, expected) => {
    expect(route(hash)).toEqual(expected);
  });

  it("writes the address of each screen it reads", () => {
    for (const target of [{ screen: "ask" }, { screen: "open" }, { screen: "accessibility" }, { screen: "run", run: RUN }] as const) {
      expect(route(href(target))).toEqual(target);
    }
  });
});
