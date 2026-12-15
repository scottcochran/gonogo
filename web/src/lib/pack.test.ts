// pack.test.ts: a pack's size, as a person reads it.
import { describe, expect, it } from "vitest";
import { size } from "./pack";

describe("size", () => {
  it("says kilobytes under a million bytes, and megabytes from there", () => {
    expect(size(12)).toBe("1 KB");
    expect(size(641_990)).toBe("642 KB");
    expect(size(1_000_000)).toBe("1.0 MB");
    expect(size(3_240_000)).toBe("3.2 MB");
  });
});
