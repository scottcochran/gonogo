// retention.test.ts: the date the service deletes a run, from the run's id.
import { describe, expect, it } from "vitest";
import { day, deletedAt, madeAt } from "./retention";

const RUN = "local-019c1a2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b";

describe("retention", () => {
  it("reads when a run was made from the first 48 bits of its id", () => {
    expect(madeAt(RUN)?.toISOString()).toBe(new Date(0x019c1a2b3c4d).toISOString());
  });

  it("puts the deletion the period after the run was made", () => {
    expect(deletedAt(RUN, 7)?.getTime()).toBe(0x019c1a2b3c4d + 7 * 86_400_000);
  });

  it("gives no date for an id that is not a UUID version 7", () => {
    expect(madeAt("local-6ba7b810-9dad-11d1-80b4-00c04fd430c8")).toBeUndefined();
    expect(deletedAt("not-a-run", 7)).toBeUndefined();
  });

  it("says the day in words", () => {
    expect(day(new Date("2026-12-22T10:00:00Z"), "en-US", "UTC")).toBe("Tuesday, December 22, 2026");
  });
});
