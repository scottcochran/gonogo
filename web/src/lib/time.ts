// time.ts: times as a person enters them, in the destination's time zone,
// and as the plan stores them, in UTC to the second with Z (plan.v1). The
// browser's Intl data does the conversion; no library is needed.

// The offset of a zone from UTC at an instant, in minutes.
function offset(instant: number, zone: string): number {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: zone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).formatToParts(new Date(instant));
  const get = (type: string): number => Number(parts.find((part) => part.type === type)?.value);
  const local = Date.UTC(get("year"), get("month") - 1, get("day"), get("hour"), get("minute"), get("second"));
  return Math.round((local - instant) / 60000);
}

// "2026-08-14T09:30" in a zone, as a UTC time. A local time the clocks skip
// is read forward, as most calendars read it.
export function toUtc(local: string, zone: string): string | undefined {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(local);
  if (match === null) return undefined;
  const [, y, mo, d, h, mi] = match.map(Number) as [number, number, number, number, number, number];
  const wall = Date.UTC(y, mo - 1, d, h, mi);
  const first = wall - offset(wall, zone) * 60000;
  const second = wall - offset(first, zone) * 60000;
  const shows = (instant: number): boolean => instant + offset(instant, zone) * 60000 === wall;
  // A time that happens is the one that shows it; a time the clocks skip
  // shows on neither, and the later instant reads it forward.
  const chosen = shows(second) ? second : shows(first) ? first : Math.max(first, second);
  return new Date(chosen).toISOString().replace(/\.\d{3}Z$/, "Z");
}

// A UTC time as the local time an input shows, in a zone.
export function toLocal(utc: string, zone: string): string {
  const instant = Date.parse(utc);
  const shifted = new Date(instant + offset(instant, zone) * 60000);
  return shifted.toISOString().slice(0, 16);
}

export function knownZone(zone: string): boolean {
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: zone });
    return true;
  } catch {
    return false;
  }
}

export function zones(): string[] {
  return Intl.supportedValuesOf("timeZone");
}

export function deviceZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone;
}
