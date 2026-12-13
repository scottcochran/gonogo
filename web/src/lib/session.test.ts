// session.test.ts: the session token is one the api accepts, and it is kept.
import { describe, expect, it } from "vitest";
import { fresh, KEY, PATTERN, session } from "./session";

describe("session", () => {
  it("makes tokens the api accepts", () => {
    for (let i = 0; i < 50; i++) expect(fresh()).toMatch(PATTERN);
  });

  it("uses every byte, including those base64 writes as + and /", () => {
    expect(fresh((bytes) => bytes.fill(0xff))).toBe("________________________________");
  });

  it("keeps one token on the device", () => {
    const values = new Map<string, string>();
    const storage = { getItem: (k: string) => values.get(k) ?? null, setItem: (k: string, v: string) => void values.set(k, v) };
    const first = session(storage);
    expect(session(storage)).toBe(first);
    expect(values.get(KEY)).toBe(first);
  });

  it("replaces a kept value the api would refuse", () => {
    const values = new Map([[KEY, "short"]]);
    const storage = { getItem: (k: string) => values.get(k) ?? null, setItem: (k: string, v: string) => void values.set(k, v) };
    expect(session(storage)).toMatch(PATTERN);
  });
});
