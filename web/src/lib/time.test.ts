// time.test.ts: local times in a zone, to UTC and back.
import { describe, expect, it } from "vitest";
import { knownZone, toLocal, toUtc } from "./time";

describe("time", () => {
  it.each([
    ["2026-08-14T09:30", "America/Denver", "2026-08-14T15:30:00Z"],
    ["2026-01-14T09:30", "America/Denver", "2026-01-14T16:30:00Z"],
    ["2026-07-01T00:00", "UTC", "2026-07-01T00:00:00Z"],
    ["2026-07-01T12:00", "Asia/Kabul", "2026-07-01T07:30:00Z"],
    ["2026-12-31T23:30", "America/New_York", "2027-01-01T04:30:00Z"],
  ])("%s in %s is %s", (local, zone, utc) => {
    expect(toUtc(local, zone)).toBe(utc);
    expect(toLocal(utc, zone)).toBe(local);
  });

  it("reads a time the clocks skip forward", () => {
    // 02:30 does not happen in Denver on 8 March 2026.
    expect(toUtc("2026-03-08T02:30", "America/Denver")).toBe("2026-03-08T09:30:00Z");
  });

  it("refuses what is not a local time", () => {
    expect(toUtc("14/08/2026", "UTC")).toBeUndefined();
  });

  it("knows a zone's name", () => {
    expect(knownZone("America/Denver")).toBe(true);
    expect(knownZone("Mars/Olympus")).toBe(false);
  });
});
