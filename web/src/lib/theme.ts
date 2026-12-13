// theme.ts: the user's choice of theme (ADR 0038). With no choice the page
// follows the system setting; a choice is kept on this device and sets
// data-theme on the root element. public/theme.js applies a kept choice
// before the first paint, so the page does not flash the wrong theme.

export type Theme = "system" | "light" | "dark";

export const THEMES: readonly Theme[] = ["system", "light", "dark"];

export const KEY = "gonogo.theme";

export function kept(storage: Pick<Storage, "getItem">): Theme {
  const value = storage.getItem(KEY);
  return value === "light" || value === "dark" ? value : "system";
}

export function choose(theme: Theme, storage: Pick<Storage, "setItem" | "removeItem">, root: HTMLElement): void {
  if (theme === "system") {
    storage.removeItem(KEY);
    delete root.dataset.theme;
  } else {
    storage.setItem(KEY, theme);
    root.dataset.theme = theme;
  }
}
