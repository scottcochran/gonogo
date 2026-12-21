// api.test.ts: what the web app sends the api, and how it reads the answers.
import { describe, expect, it } from "vitest";
import { Api, forget, keep, Refused, tokenFor, Unexpected, Unreachable } from "./api";

const RUN = "local-019c1a2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b";

function answering(status: number, body: unknown, seen: Request[] = []): typeof fetch {
  return async (input, init) => {
    seen.push(new Request(new URL(String(input), "http://app.test"), init));
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  };
}

describe("api", () => {
  it("starts a run with the request and the session, and nothing else", async () => {
    const seen: Request[] = [];
    const api = new Api("", answering(202, { run: RUN, token: "t".repeat(32) }, seen));
    expect(await api.start("a plan", "s".repeat(32))).toEqual({ run: RUN, token: "t".repeat(32) });
    const [sent] = seen;
    expect(sent?.method).toBe("POST");
    expect(new URL(sent?.url ?? "").pathname).toBe("/runs");
    expect(await sent?.json()).toEqual({ request: "a plan", session: "s".repeat(32) });
    expect(sent?.headers.get("Authorization")).toBeNull();
  });

  it("reads a run's state with its token", async () => {
    const seen: Request[] = [];
    const api = new Api("", answering(200, { run: RUN, state: "running", events: 3 }, seen));
    expect((await api.status(RUN, "t".repeat(32))).state).toBe("running");
    expect(seen[0]?.headers.get("Authorization")).toBe(`Bearer ${"t".repeat(32)}`);
  });

  it("asks for a way with the places in the body, and never in the address", async () => {
    const seen: Request[] = [];
    const api = new Api("", answering(200, { found: false, why: "no road joins the places" }, seen));
    const places: [number, number][] = [
      [-90.675, 47.647],
      [-90.334, 47.75],
    ];
    expect(await api.way(RUN, "t".repeat(32), places, "drive")).toEqual({ found: false, why: "no road joins the places" });
    expect(new URL(seen[0]?.url ?? "").pathname + new URL(seen[0]?.url ?? "").search).toBe(`/runs/${RUN}/way`);
    expect(await seen[0]?.json()).toEqual({ places, mode: "drive" });
    expect(seen[0]?.headers.get("Authorization")).toBe(`Bearer ${"t".repeat(32)}`);
  });

  it("looks a place up with its name in the body, and never in the address", async () => {
    const seen: Request[] = [];
    const api = new Api("", answering(200, { places: [], total: 0 }, seen));
    expect(await api.places(RUN, "t".repeat(32), "Lutsen")).toEqual({ places: [], total: 0 });
    expect(seen[0]?.method).toBe("POST");
    expect(seen[0]?.url).toBe(`http://app.test/runs/${RUN}/places`);
    expect(await seen[0]?.json()).toEqual({ name: "Lutsen" });
    expect(seen[0]?.headers.get("Authorization")).toBe(`Bearer ${"t".repeat(32)}`);
  });

  it("deletes a run with its token", async () => {
    const seen: Request[] = [];
    const api = new Api("", async (input, init) => {
      seen.push(new Request(new URL(String(input), "http://app.test"), init));
      return new Response(null, { status: 204 });
    });
    await api.delete(RUN, "t".repeat(32));
    expect(seen[0]?.method).toBe("DELETE");
    expect(new URL(seen[0]?.url ?? "").pathname).toBe(`/runs/${RUN}`);
    expect(seen[0]?.headers.get("Authorization")).toBe(`Bearer ${"t".repeat(32)}`);
  });

  it("forgets the token of a deleted run and keeps the others", () => {
    const store = new Map<string, string>();
    const storage = { getItem: (key: string) => store.get(key) ?? null, setItem: (key: string, value: string) => void store.set(key, value) };
    keep(storage, { run: RUN, token: "t".repeat(32) });
    keep(storage, { run: "local-other", token: "u".repeat(32) });
    forget(storage, RUN);
    expect(tokenFor(storage, RUN)).toBeUndefined();
    expect(tokenFor(storage, "local-other")).toBe("u".repeat(32));
  });

  it("asks for a pack with the token, and the session to count it by", async () => {
    const seen: Request[] = [];
    const api = new Api("", answering(202, { run: RUN, state: "building" }, seen));
    expect((await api.askForPack(RUN, "t".repeat(32), "s".repeat(32))).state).toBe("building");
    expect(seen[0]?.method).toBe("POST");
    expect(new URL(seen[0]?.url ?? "").pathname).toBe(`/runs/${RUN}/pack`);
    expect(seen[0]?.headers.get("Authorization")).toBe(`Bearer ${"t".repeat(32)}`);
    expect(await seen[0]?.json()).toEqual({ session: "s".repeat(32) });
  });

  it("fetches a pack with its token, never in the address, and takes nothing but a zip", async () => {
    const seen: Request[] = [];
    const zip = (type: string) => new Api("", async (input, init) => {
      seen.push(new Request(new URL(String(input), "http://app.test"), init));
      return new Response("PK", { status: 200, headers: { "Content-Type": type } });
    });
    expect((await zip("application/zip").packFile(RUN, "t".repeat(32))).size).toBe(2);
    expect(seen[0]?.url).toBe(`http://app.test/runs/${RUN}/pack.zip`);
    expect(seen[0]?.headers.get("Authorization")).toBe(`Bearer ${"t".repeat(32)}`);
    await expect(zip("text/html").packFile(RUN, "t".repeat(32))).rejects.toBeInstanceOf(Unexpected);
  });

  it("answers what the run asks, with its token", async () => {
    const seen: Request[] = [];
    const api = new Api("", answering(202, { run: RUN }, seen));
    await api.answer(RUN, "t".repeat(32), { plan: { profile: "travel" } });
    expect(new URL(seen[0]?.url ?? "").pathname).toBe(`/threads/${RUN}/resume`);
    expect(await seen[0]?.json()).toEqual({ answer: { plan: { profile: "travel" } } });
    expect(seen[0]?.headers.get("Authorization")).toBe(`Bearer ${"t".repeat(32)}`);
  });

  it("says when the api refused", async () => {
    const api = new Api("", answering(404, { detail: "no such run" }));
    await expect(api.status(RUN, "t".repeat(32))).rejects.toBeInstanceOf(Refused);
  });

  it("says when the api could not be reached", async () => {
    const api = new Api("", async () => {
      throw new TypeError("network");
    });
    await expect(api.start("a plan", "s".repeat(32))).rejects.toBeInstanceOf(Unreachable);
  });

  it("keeps each run's token on the device", () => {
    const values = new Map<string, string>();
    const storage = { getItem: (k: string) => values.get(k) ?? null, setItem: (k: string, v: string) => void values.set(k, v) };
    keep(storage, { run: RUN, token: "t".repeat(32) });
    expect(tokenFor(storage, RUN)).toBe("t".repeat(32));
    expect(tokenFor(storage, "local-other")).toBeUndefined();
  });

  it("says when a page answers in place of the api", async () => {
    const api = new Api("", async () => new Response("<!doctype html>", { headers: { "Content-Type": "text/html" } }));
    await expect(api.thread(RUN, "t".repeat(32))).rejects.toBeInstanceOf(Unexpected);
  });

  it("treats a damaged store as empty", () => {
    expect(tokenFor({ getItem: () => "{not json" }, RUN)).toBeUndefined();
  });
});
