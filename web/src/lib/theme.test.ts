// theme.test.ts: a kept choice of theme, and the system's setting without one.
import { describe, expect, it } from "vitest";
import { choose, KEY, kept } from "./theme";

function memory(): Storage {
  const values = new Map<string, string>();
  return {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => void values.set(key, value),
    removeItem: (key) => void values.delete(key),
    clear: () => values.clear(),
    key: () => null,
    get length() {
      return values.size;
    },
  };
}

describe("theme", () => {
  it("follows the system with no choice kept", () => {
    expect(kept(memory())).toBe("system");
  });

  it("ignores a kept value it does not know", () => {
    const storage = memory();
    storage.setItem(KEY, "purple");
    expect(kept(storage)).toBe("system");
  });

  it("keeps a choice and sets it on the root element", () => {
    const storage = memory();
    const root = document.createElement("html");
    choose("dark", storage, root);
    expect(kept(storage)).toBe("dark");
    expect(root.dataset.theme).toBe("dark");
  });

  it("forgets the choice when the system is chosen again", () => {
    const storage = memory();
    const root = document.createElement("html");
    choose("light", storage, root);
    choose("system", storage, root);
    expect(storage.getItem(KEY)).toBeNull();
    expect(root.dataset.theme).toBeUndefined();
  });
});
