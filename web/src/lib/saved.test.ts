// saved.test.ts: briefings saved on the device, at most LIMIT, and none
// dropped without the user naming it.
import { IDBFactory } from "fake-indexeddb";
import { describe, expect, it } from "vitest";
import { example } from "../testing/examples";
import type { Briefing } from "./briefing";
import { Full, LIMIT, Shelf, type Saved } from "./saved";

const briefing = example("assessed-proceed") as Briefing;

function entry(index: number): Saved {
  const run = `local-019c1a2b-3c4d-7e5f-8a9b-${String(index).padStart(12, "0")}`;
  return { run, saved: `2026-12-15T10:${String(index).padStart(2, "0")}:00Z`, briefing };
}

describe("saved briefings", () => {
  it("keeps a briefing and gives it back, newest first", async () => {
    const shelf = new Shelf(new IDBFactory());
    await shelf.save(entry(1));
    await shelf.save({ ...entry(2), ended: { kind: "assessed" } });
    expect((await shelf.list()).map((each) => each.run)).toEqual([entry(2).run, entry(1).run]);
    expect((await shelf.get(entry(2).run))?.ended).toEqual({ kind: "assessed" });
    expect(await shelf.get("local-none")).toBeUndefined();
  });

  it("saves the same run again in place", async () => {
    const shelf = new Shelf(new IDBFactory());
    await shelf.save(entry(1));
    await shelf.save({ ...entry(1), saved: "2026-12-16T00:00:00Z" });
    expect(await shelf.list()).toHaveLength(1);
  });

  it(`refuses a briefing past ${LIMIT}, and drops only the one named`, async () => {
    const shelf = new Shelf(new IDBFactory());
    for (let index = 0; index < LIMIT; index += 1) await shelf.save(entry(index));
    const refused = await shelf.save(entry(LIMIT)).catch((error: unknown) => error);
    expect(refused).toBeInstanceOf(Full);
    expect((refused as Full).held).toHaveLength(LIMIT);
    expect(await shelf.list()).toHaveLength(LIMIT);
    await shelf.save(entry(LIMIT), entry(3).run);
    const runs = (await shelf.list()).map((each) => each.run);
    expect(runs).toHaveLength(LIMIT);
    expect(runs).toContain(entry(LIMIT).run);
    expect(runs).not.toContain(entry(3).run);
  });

  it("removes a briefing", async () => {
    const shelf = new Shelf(new IDBFactory());
    await shelf.save(entry(1));
    await shelf.remove(entry(1).run);
    expect(await shelf.list()).toEqual([]);
  });
});
