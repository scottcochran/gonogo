// events.test.ts: the stream of a run's events, parsed as the api frames it.
import { describe, expect, it } from "vitest";
import { Refused, Unexpected } from "./api";
import { follow, Parser, STEP, type RunEvent } from "./events";

function event(id: string, step: string): RunEvent {
  return { id, type: STEP, time: "2026-12-13T12:00:00Z", data: { step } };
}

function framed(each: RunEvent): string {
  return `event: ${each.type}\r\nid: ${each.id}\r\ndata: ${JSON.stringify(each)}\r\n\r\n`;
}

describe("Parser", () => {
  it("reads events split anywhere across chunks", () => {
    const text = framed(event("a", "intake")) + framed(event("b", "envelope"));
    for (let cut = 0; cut < text.length; cut += 7) {
      const parser = new Parser();
      const found = [...parser.push(text.slice(0, cut)), ...parser.push(text.slice(cut))];
      expect(found.map((each) => each.data.step)).toEqual(["intake", "envelope"]);
    }
  });

  it("ignores comments and events with no data", () => {
    expect(new Parser().push(": ping\n\nevent: x\n\n")).toEqual([]);
  });

  it("drops data that is not an event", () => {
    expect(new Parser().push('data: {"hello": 1}\n\n')).toEqual([]);
  });
});

describe("follow", () => {
  it("sends the token and the last event seen, and returns the newest id", async () => {
    let sent: Request | undefined;
    const body = framed(event("a", "intake")) + framed(event("b", "envelope"));
    const seen: string[] = [];
    const last = await follow("http://app.test/runs/r/events", "t".repeat(32), "z", (each) => seen.push(each.id), {
      send: async (input, init) => {
        sent = new Request(String(input), init);
        return new Response(body, { headers: { "Content-Type": "text/event-stream" } });
      },
    });
    expect(seen).toEqual(["a", "b"]);
    expect(last).toBe("b");
    expect(sent?.headers.get("Authorization")).toBe(`Bearer ${"t".repeat(32)}`);
    expect(sent?.headers.get("Last-Event-ID")).toBe("z");
  });

  it("keeps the id it was given when no event arrives", async () => {
    const last = await follow("http://app.test/e", "t".repeat(32), "z", () => undefined, {
      send: async () => new Response("", { headers: { "Content-Type": "text/event-stream" } }),
    });
    expect(last).toBe("z");
  });

  it("fails on a refused stream with the status, so a deleted run is not followed forever", async () => {
    const refused = await follow("http://app.test/e", "t".repeat(32), undefined, () => undefined, {
      send: async () => new Response("", { status: 404 }),
    }).catch((error: unknown) => error);
    expect(refused).toBeInstanceOf(Refused);
    expect((refused as Refused).status).toBe(404);
  });

  it("stops when a page answers in place of the event stream", async () => {
    await expect(
      follow("/runs/x/events", "t".repeat(32), undefined, () => undefined, {
        send: async () => new Response("<!doctype html>", { headers: { "Content-Type": "text/html" } }),
      }),
    ).rejects.toBeInstanceOf(Unexpected);
  });
});
