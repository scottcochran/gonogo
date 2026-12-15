// Download.test.ts: the download pack's section (ADR 0037): made when asked
// for, its size said before it is fetched, what it leaves out named, and each
// way it can fail said in words.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Api, keep, type PackStatus } from "../lib/api";
import Download from "./Download.svelte";

const RUN = "local-019c1a2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b";
const READY: Partial<PackStatus> = { state: "ready", bytes: 3_240_000, name: "gonogo-x.zip", map: true, left: [] };

// The api, giving these answers about the pack in turn. A number is a status.
function service(...answers: (Partial<PackStatus> | number)[]): { api: Api; calls: string[] } {
  const calls: string[] = [];
  let call = 0;
  const api = new Api("", async (input, init) => {
    calls.push(`${init?.method ?? "GET"} ${String(input).replace(RUN, "R")}`);
    if (String(input).endsWith(".zip")) return new Response("PK", { headers: { "Content-Type": "application/zip" } });
    const answer = answers[Math.min(call, answers.length - 1)];
    call += 1;
    if (typeof answer === "number") return new Response("{}", { status: answer });
    return Response.json({ run: RUN, ...answer });
  });
  return { api, calls };
}

function shown(api: Api, save = vi.fn()): void {
  render(Download, { run: RUN, api, every: 1, save });
}

describe("Download", () => {
  beforeEach(() => keep(localStorage, { run: RUN, token: "t".repeat(32) }));
  afterEach(() => {
    cleanup();
    localStorage.clear();
  });

  it("makes the pack, says its size, and only then fetches it", async () => {
    const save = vi.fn();
    const { api, calls } = service({ state: "none" }, { state: "building" }, { state: "building" }, READY);
    shown(api, save);
    await fireEvent.click(screen.getByRole("button", { name: "Make the download pack" }));
    const button = await screen.findByRole("button", { name: "Download the pack (3.2 MB)" });
    expect(calls).not.toContain("GET /runs/R/pack.zip");
    await fireEvent.click(button);
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0]?.[1]).toBe("gonogo-x.zip");
  });

  it("asks once however often the button is pressed while it is busy", async () => {
    const { api, calls } = service({ state: "none" }, { state: "building" });
    shown(api);
    await fireEvent.click(screen.getByRole("button", { name: "Make the download pack" }));
    const busy = screen.getByRole("button", { name: "Making the pack" });
    expect(busy.getAttribute("aria-disabled")).toBe("true");
    await fireEvent.click(busy);
    expect(calls.filter((each) => each.startsWith("POST"))).toHaveLength(1);
  });

  it("offers at once a pack that was made before", async () => {
    const { api, calls } = service(READY);
    shown(api);
    expect(await screen.findByRole("button", { name: "Download the pack (3.2 MB)" })).toBeTruthy();
    expect(calls).toEqual(["GET /runs/R/pack"]);
  });

  it("names the sources it leaves out, and says when it has no map", async () => {
    const left = [{ name: "Wildfire history", link: "https://fires.example/" }];
    shown(service({ ...READY, map: false, left }).api);
    expect((await screen.findByRole("link", { name: "Wildfire history" })).getAttribute("href")).toBe("https://fires.example/");
    expect(screen.getByText(/has no map to zoom/)).toBeTruthy();
  });

  it("gives a refusal's reason and when to try again", async () => {
    const refusals = [{ rule: "admission.refuse.session-exports-day", text: "Too many today.", retry_at: "2026-12-16T09:00:00Z" }];
    shown(service({ state: "none" }, { state: "refused", refusals }).api);
    await fireEvent.click(screen.getByRole("button", { name: "Make the download pack" }));
    expect(await screen.findByText(/Too many today\. You can try again after/)).toBeTruthy();
  });

  it("says a pack that failed, and offers to make it again", async () => {
    shown(service({ state: "none" }, { state: "building" }, { state: "failed" }).api);
    await fireEvent.click(screen.getByRole("button", { name: "Make the download pack" }));
    expect((await screen.findByRole("alert")).textContent).toContain("could not be made");
    expect(screen.getByRole("button", { name: "Make the download pack" })).toBeTruthy();
  });

  it("says when the service no longer has the briefing", async () => {
    shown(service({ state: "none" }, 404).api);
    await fireEvent.click(screen.getByRole("button", { name: "Make the download pack" }));
    expect((await screen.findByRole("alert")).textContent).toContain("no longer has this briefing");
  });

  it("is not offered on a device that does not hold the run's token", () => {
    localStorage.clear();
    shown(service(READY).api);
    expect(screen.queryByRole("button")).toBeNull();
  });
});
