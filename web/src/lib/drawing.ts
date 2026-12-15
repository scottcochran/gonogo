// drawing.ts: how the map draws each kind of area and route (ADR 0036,
// 0038). Severity is drawn by line pattern and label as well as colour, so
// the pattern alone tells the kinds apart. The map and the key beside it
// read the same table, as do the swatches in the findings table.

export type Tone = "envelope" | "gap" | "Extreme" | "Severe" | "Moderate" | "Minor" | "Unknown";

// How each tone's edge is drawn: the pattern carries the meaning without
// the colour. Dash lengths are in line widths.
export const EDGES: Record<Tone, { dash?: number[]; width: number }> = {
  envelope: { dash: [4, 3], width: 2 },
  gap: { dash: [0.5, 2], width: 3 },
  Extreme: { width: 4 },
  Severe: { dash: [5, 1.5], width: 3 },
  Moderate: { dash: [2.5, 1.5], width: 3 },
  Minor: { dash: [1, 1.5], width: 2.5 },
  Unknown: { dash: [5, 1.5, 1, 1.5], width: 2.5 },
};

// A route being drawn, a main or alternate route, or a way out that is lost.
export type Line = "plan" | "primary" | "alternate" | "lost";

export const LINES: Record<Line, { dash?: number[] }> = {
  plan: { dash: [2, 1] },
  primary: {},
  alternate: { dash: [3, 2] },
  lost: { dash: [1, 1.5] },
};

// The token each is coloured with.
export const COLOURS: Record<Tone | Line | "facility", string> = {
  envelope: "--color-accent",
  gap: "--color-text-muted",
  Extreme: "--color-danger",
  Severe: "--color-danger",
  Moderate: "--color-caution",
  Minor: "--color-text-muted",
  Unknown: "--color-text-muted",
  plan: "--color-accent",
  primary: "--color-accent",
  alternate: "--color-accent",
  lost: "--color-danger",
  facility: "--color-proceed",
};
