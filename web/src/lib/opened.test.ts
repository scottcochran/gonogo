// @vitest-environment node
// opened.test.ts: opening a download pack (ADR 0037): a real one, made by the
// service's own code, and ones that are damaged, changed or not packs.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { briefing as meets } from "../generated/checker";
import { example, SCHEMAS, type Example } from "../testing/examples";
import { zip, type Packed } from "../testing/zip";
import { leftOut, NotOpened, open, type Opened, type Problem } from "./opened";

const REAL = new Uint8Array(readFileSync(join(import.meta.dirname, "../../tests/fixtures/pack.zip")));
const FOLDER = "gonogo-2026-07-18-0201";
const README = "CHECK AGAIN BEFORE YOU GO.\n\nFiles\n-----\n";

function packed(briefing: unknown, more: Packed[] = [], readme = README): Blob {
  return new Blob([
    zip([
      { name: `${FOLDER}/READ-ME.txt`, content: readme },
      { name: `${FOLDER}/briefing.json`, content: JSON.stringify(briefing) },
      ...more,
    ]),
  ]);
}

async function refused(file: Blob): Promise<Problem | Opened> {
  try {
    return await open(file);
  } catch (error) {
    if (error instanceof NotOpened) return error.problem;
    throw error;
  }
}

describe("a pack the service made", () => {
  it("opens, with its map and what it leaves out", async () => {
    const opened = await open(new Blob([REAL]));
    expect(opened.briefing.schema).toBe("briefing.v1");
    expect(opened.briefing.verdict).toEqual(example("assessed-proceed").verdict);
    expect(opened.left).toEqual([
      { name: "Wildfire perimeter history", what: "1 finding", link: "https://nifc-fire-history.example/" },
    ]);
    expect(opened.unnamed).toBe(false);
    expect(opened.map?.size).toBeGreaterThan(100_000);
    expect(await opened.map?.slice(0, 7).text()).toBe("PMTiles");
  });

  it("is refused when it is cut short, wherever it is cut", async () => {
    for (const part of [0.1, 0.5, 0.9, 0.999]) {
      const file = new Blob([REAL.slice(0, Math.floor(REAL.length * part))]);
      expect(["not-a-pack", "damaged"]).toContain(await refused(file));
    }
  });

  it("is refused when one byte of the briefing changed", async () => {
    const changed = REAL.slice();
    const at = Buffer.from(REAL).indexOf("briefing.json") + 400;
    changed[at] = (changed[at] ?? 0) ^ 1;
    expect(await refused(new Blob([changed]))).toBe("damaged");
  });
});

describe("what a pack may hold", () => {
  it.each<Example>(["assessed-proceed", "assessed-do-not-proceed", "emergency", "not-assessed"])(
    "opens a whole briefing: %s",
    async (name) => {
      const opened = await open(packed(example(name)));
      expect(opened.briefing).toEqual(example(name));
      expect(opened.left).toEqual([]);
      expect(opened.unnamed).toBe(false);
      expect(opened.map).toBeUndefined();
    },
  );

  it("opens one packed again by other software, which adds files and packs the map", async () => {
    const map = `PMTiles${"x".repeat(5000)}`;
    const opened = await open(
      packed(example("assessed-proceed"), [
        { name: `${FOLDER}/map.pmtiles`, content: map },
        { name: `__MACOSX/${FOLDER}/._briefing.json`, content: "not this one" },
        { name: `${FOLDER}/.DS_Store`, content: "nor this" },
      ]),
    );
    expect(await opened.map?.text()).toBe(map);
  });

  it("opens without its map when the map is not one", async () => {
    const opened = await open(
      packed(example("assessed-proceed"), [{ name: `${FOLDER}/map.pmtiles`, content: "<html>", stored: true }]),
    );
    expect(opened.map).toBeUndefined();
  });

  it("says results were left out when the verdict cites one that is not there, whatever the read-me says", async () => {
    const briefing = structuredClone(example("assessed-proceed"));
    const cited = (briefing.verdict as unknown as { conditions: { finding: string }[] }).conditions[0]?.finding;
    briefing.findings = briefing.findings.filter((each) => each.id !== cited);
    expect((await open(packed(briefing))).unnamed).toBe(true);
  });
});

describe("what is refused", () => {
  it.each<[string, Blob, Problem]>([
    ["an empty file", new Blob([]), "not-a-pack"],
    ["a file that is not a zip", new Blob(["a letter home ".repeat(50)]), "not-a-pack"],
    ["another zip", new Blob([zip([{ name: "photo.jpg", content: "a" }])]), "not-a-pack"],
    ["no read-me", new Blob([zip([{ name: "briefing.json", content: JSON.stringify(example("emergency")) }])]), "damaged"],
    ["two briefings", packed(example("emergency"), [{ name: "briefing.json", content: "{}" }]), "damaged"],
    ["not JSON", new Blob([zip([{ name: "READ-ME.txt", content: README }, { name: "briefing.json", content: "{" }])]), "damaged"],
    ["a later version", packed({ ...example("emergency"), schema: "briefing.v2" }), "another-version"],
    ["null", packed(null), "not-a-briefing"],
    ["a list", packed([]), "not-a-briefing"],
    ["a key the contract does not have", packed({ ...example("emergency"), extra: 1 }), "not-a-briefing"],
  ])("%s", async (_, file, problem) => {
    expect(await refused(file)).toBe(problem);
  });

  it("a file that unpacks to more than it says", async () => {
    const files = [
      { name: "READ-ME.txt", content: README },
      { name: "briefing.json", content: " ".repeat(5_000_000), size: 100 },
    ];
    expect(await refused(new Blob([zip(files)]))).toBe("damaged");
  });

  it("a file that says it unpacks to more than a briefing could be", async () => {
    const files = [
      { name: "READ-ME.txt", content: README },
      { name: "briefing.json", content: "{}", size: 0xf0000000 },
    ];
    expect(await refused(new Blob([zip(files)]))).toBe("damaged");
  });

  it("an encrypted zip", async () => {
    expect(await refused(new Blob([zip([{ name: "briefing.json", content: "{}", flags: 1 }])]))).toBe("not-a-pack");
  });

  it("a finding with a level left out, a link that is not one, and a day that does not exist", async () => {
    const change = (make: (briefing: ReturnType<typeof example>) => void): Blob => {
      const briefing = structuredClone(example("assessed-proceed"));
      make(briefing);
      return packed(briefing);
    };
    const first = (briefing: ReturnType<typeof example>) => briefing.findings[0] as unknown as Record<string, unknown>;
    expect(await refused(change((each) => delete first(each).severity))).toBe("not-a-briefing");
    expect(await refused(change((each) => (first(each).link = "javascript:alert(1)")))).toBe("not-a-briefing");
    expect(await refused(change((each) => (each.generated = "2026-02-31T00:00:00Z")))).toBe("not-a-briefing");
    expect(await refused(change((each) => each.findings.push(structuredClone(each.findings[0]!))))).toBe("not-a-briefing");
    expect(
      await refused(change((each) => ((each.plan as { window: { time_zone: string } }).window.time_zone = "Mars/Base"))),
    ).toBe("not-a-briefing");
  });
});

// Each invalid case is a valid example with one change (app/schemas/README.md).
describe("the checker holds the whole contract", () => {
  type Case = { name: string; base: string; remove?: string[]; set?: Record<string, unknown>; rejects: string[] };
  const folder = join(SCHEMAS, "briefing/examples/v1");
  const cases = JSON.parse(readFileSync(join(folder, "invalid.json"), "utf8")) as Case[];

  function changed(each: Case): unknown {
    const document = JSON.parse(readFileSync(join(folder, "valid", each.base), "utf8")) as unknown;
    const at = (pointer: string): [Record<string, unknown>, string] => {
      const keys = pointer.slice(1).split("/").map((key) => key.replaceAll("~1", "/").replaceAll("~0", "~"));
      const last = keys.pop() ?? "";
      return [keys.reduce<unknown>((node, key) => (node as Record<string, unknown>)[key], document) as Record<string, unknown>, last];
    };
    for (const pointer of each.remove ?? []) {
      const [node, key] = at(pointer);
      if (Array.isArray(node)) node.splice(Number(key), 1);
      else delete node[key];
    }
    for (const [pointer, value] of Object.entries(each.set ?? {})) {
      const [node, key] = at(pointer);
      if (key === "-") (node as unknown as unknown[]).push(value);
      else node[key] = value;
    }
    return document;
  }

  it("passes every valid example", () => {
    for (const name of readdirSync(join(folder, "valid"))) {
      expect(meets(JSON.parse(readFileSync(join(folder, "valid", name), "utf8"))), name).toBe(true);
    }
  });

  it("refuses every invalid case, but for a date only the calendar refuses", () => {
    expect(cases.length).toBeGreaterThan(50);
    const passed = cases.filter((each) => meets(changed(each)));
    expect(passed.filter((each) => each.rejects.join() !== "format").map((each) => each.name)).toEqual([]);
  });
});

describe("what the read-me says was left out", () => {
  const section = (...items: string[]): string =>
    `${README}\nNot in this pack\n----------------\nThese sources do not allow it.\n${items.join("\n")}\n\nCredits\n-------\n- Not: 1 of these\n`;

  it("reads each source, in plain words", () => {
    expect(leftOut(section("- A: the source: 2 finding(s), 1 place(s) with no phone coverage. https://a.example/x", "- B: 3 emergency point(s). https://b.example/"))).toEqual({
      left: [
        { name: "A: the source", what: "2 findings, 1 place with no phone coverage", link: "https://a.example/x" },
        { name: "B", what: "3 emergency points", link: "https://b.example/" },
      ],
      unnamed: false,
    });
  });

  it("says so when a line cannot be read, or there are none", () => {
    expect(leftOut(section("- A: 1 finding(s). javascript:alert(1)"))).toEqual({ left: [], unnamed: true });
    expect(leftOut(section())).toEqual({ left: [], unnamed: true });
  });

  it("finds nothing when the read-me has no such section", () => {
    expect(leftOut(README)).toEqual({ left: [], unnamed: false });
  });
});
