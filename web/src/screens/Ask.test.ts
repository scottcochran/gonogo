// Ask.test.ts: the Ask screen checks the description before it sends, and
// shows the emergency guidance when the service cannot be reached.
import { cleanup, fireEvent, render, screen } from "@testing-library/svelte";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { Api } from "../lib/api";
import type { Cloud } from "../lib/clouds";
import { sentence } from "../lib/policy";
import Ask from "./Ask.svelte";

const RUN = "local-019c1a2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b";

describe("Ask", () => {
  beforeEach(() => {
    localStorage.clear();
    location.hash = "";
  });

  afterEach(cleanup);

  it("asks for a description before sending", async () => {
    let sent = 0;
    render(Ask, { connect: () => new Api("", async () => (sent++, new Response("{}"))) });
    await fireEvent.click(screen.getByRole("button", { name: "Get a briefing" }));
    expect(screen.getByText("Describe your plan first.")).toBeTruthy();
    expect(screen.getByLabelText("Your plan").getAttribute("aria-invalid")).toBe("true");
    expect(document.activeElement).toBe(screen.getByLabelText("Your plan"));
    expect(sent).toBe(0);
  });

  it("starts a run, keeps its token and opens it", async () => {
    const api = new Api("", async () => new Response(JSON.stringify({ run: RUN, token: "t".repeat(32) }), { status: 202 }));
    let opened = "";
    render(Ask, { connect: () => api, onstarted: (started) => (opened = started.run) });
    await fireEvent.input(screen.getByLabelText("Your plan"), { target: { value: "Camping near Leadville" } });
    await fireEvent.click(screen.getByRole("button", { name: "Get a briefing" }));
    await screen.findByText("Get a briefing");
    expect(opened).toBe(RUN);
    expect(location.hash).toBe(`#/runs/${RUN}`);
    expect(JSON.parse(localStorage.getItem("gonogo.runs") ?? "{}")).toEqual({ [RUN]: "t".repeat(32) });
  });

  it("gives the emergency guidance when the service cannot be reached", async () => {
    const api = new Api("", async () => {
      throw new TypeError("network");
    });
    render(Ask, { connect: () => api });
    await fireEvent.input(screen.getByLabelText("Your plan"), { target: { value: "Camping near Leadville" } });
    await fireEvent.click(screen.getByRole("button", { name: "Get a briefing" }));
    expect(await screen.findByText(/could not be reached/)).toBeTruthy();
    expect(screen.getByText(sentence("call-first"))).toBeTruthy();
    // With one cloud there is no other to offer.
    expect(screen.queryByRole("button", { name: /instead/ })).toBeNull();
  });

  it("offers the next cloud when the current one does not answer, and starts the run there", async () => {
    const asked: string[] = [];
    const clouds: Cloud[] = [
      { alias: "aws", base: "" },
      { alias: "gcp", base: "https://gcp.example" },
    ];
    const connect = (cloud: Cloud) =>
      new Api(cloud.base, async (input) => {
        asked.push(String(input));
        if (cloud.alias === "aws") throw new TypeError("network");
        return new Response(JSON.stringify({ run: RUN.replace("local", "gcp"), token: "t".repeat(32) }), {
          status: 202,
        });
      });
    render(Ask, { clouds, connect });
    await fireEvent.input(screen.getByLabelText("Your plan"), { target: { value: "Camping near Leadville" } });
    await fireEvent.click(screen.getByRole("button", { name: "Get a briefing" }));
    await fireEvent.click(await screen.findByRole("button", { name: "Send it to the service in Google Cloud instead" }));
    await screen.findByText("Get a briefing");
    expect(asked).toEqual(["/runs", "https://gcp.example/runs"]);
    expect(location.hash).toBe(`#/runs/${RUN.replace("local", "gcp")}`);
  });
});
