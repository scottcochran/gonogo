// opened.ts: a download pack opened from the device (ADR 0037). Everything is
// read here, in the browser, and nothing is sent or kept.
//
// The file is the user's, and may be old, cut short or made by someone else,
// so it is checked before any of it is shown: the briefing must meet the
// whole contract in app/schemas, as policy's answers must on the service. A
// briefing that fails is not shown in part, because a part left out could be
// the warning. The check cannot tell whether a pack was changed with care
// after it was made; the screen says so.
//
// What the pack leaves out is said in its read-me, in words. It is read from
// there. The briefing is a second witness: a verdict that cites a finding the
// briefing does not hold was cut, whatever the read-me says.
import type { Briefing } from "./briefing";
import { content, Damaged, entries, large, NotZip, type Entry } from "./zip";

export type Problem = "not-a-pack" | "damaged" | "another-version" | "not-a-briefing";

export const PROBLEM_WORDS: Record<Problem, string> = {
  "not-a-pack": "This file is not a gonogo download pack. Choose the zip file whose name starts with gonogo.",
  damaged:
    "This pack is damaged or not whole, so none of it is shown. Download it again if the service still has the briefing.",
  "another-version":
    "This pack was made by another version of the app, which this one cannot read. Reload this page with a connection to get the newest version, and open the pack again.",
  "not-a-briefing":
    "The briefing in this pack does not hold what a briefing must, so none of it is shown. Do not rely on this pack: get a new briefing.",
};

export class NotOpened extends Error {
  override name = "NotOpened";
  constructor(readonly problem: Problem) {
    super(PROBLEM_WORDS[problem]);
  }
}

// One source whose results the pack leaves out.
export interface LeftOut {
  name: string;
  what: string;
  link: string;
}

export interface Opened {
  briefing: Briefing;
  left: LeftOut[];
  // Results were left out, and the pack does not say whose in a form this
  // can read.
  unnamed: boolean;
  map?: Blob;
}

const MOST_WORDS = 1_000_000;
const MOST_BRIEFING = 20_000_000;
const MOST_MAP = 500_000_000;
const MAGIC = "PMTiles";

// The pack's files are in one folder. Software that packs it again may add
// files of its own, or drop the folder, so each is found by its name.
function find(listed: Entry[], name: string): Entry | undefined {
  const found = listed.filter((each) => /^(?:[^/]+\/)?([^/]+)$/.exec(each.name)?.[1] === name);
  if (found.length > 1) throw new NotOpened("damaged");
  return found[0];
}

// The read-me's list of what was left out, as app/src/agents/pack/build.py
// writes it.
export function leftOut(readme: string): { left: LeftOut[]; unnamed: boolean } {
  const lines = readme.split(/\r?\n/);
  const start = lines.findIndex((line, index) => line === "Not in this pack" && /^-+$/.test(lines[index + 1] ?? ""));
  if (start === -1) return { left: [], unnamed: false };
  const section = lines.slice(start + 2);
  const end = section.indexOf("");
  const items = (end === -1 ? section : section.slice(0, end)).filter((line) => line.startsWith("- "));
  const left: LeftOut[] = [];
  for (const item of items) {
    const [, name, what, link] = /^- (.+): (\d+ [^:]+)\. (https:\/\/\S+)$/.exec(item) ?? [];
    if (name !== undefined && what !== undefined && link !== undefined) left.push({ name, what: plain(what), link });
  }
  return { left, unnamed: items.length === 0 || left.length < items.length };
}

// "1 finding(s), 2 place(s) with no phone coverage" as it would be said.
function plain(what: string): string {
  return what.replace(/(\d+) (\w+(?: \w+)?)\(s\)/g, (_, count: string, name: string) =>
    count === "1" ? `1 ${name}` : `${count} ${name}s`,
  );
}

// A finding the verdict or the emergency plan rests on that is not here.
function cut(briefing: Briefing): boolean {
  const held = new Set(briefing.findings.map((each) => each.id));
  const verdict = briefing.verdict as { blockers?: { finding?: string }[]; conditions?: { finding?: string }[] } | undefined;
  const cited = [
    ...(verdict?.blockers ?? []),
    ...(verdict?.conditions ?? []),
    ...(briefing.emergency_plan?.triggers ?? []),
  ].flatMap((each) => each.finding ?? []);
  return cited.some((id) => !held.has(id));
}

// What a schema cannot say, and the screen would fail on: a day that does not
// exist, a time zone this browser does not know, or two things with one id.
function sound(briefing: Briefing): boolean {
  const TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;
  const real = (value: unknown): boolean => {
    if (typeof value === "string" && TIME.test(value)) {
      const time = new Date(value);
      return !Number.isNaN(time.getTime()) && time.toISOString().slice(0, 19) === value.slice(0, 19);
    }
    return typeof value !== "object" || value === null || Object.values(value).every(real);
  };
  const single = (ids: string[]): boolean => new Set(ids).size === ids.length;
  try {
    const zone = briefing.plan?.window?.time_zone;
    if (zone !== undefined) new Intl.DateTimeFormat(undefined, { timeZone: zone });
  } catch {
    return false;
  }
  return (
    real(briefing) &&
    single(briefing.findings.map((each) => each.id)) &&
    single(briefing.sources.map((each) => each.id)) &&
    single([...(briefing.routes?.ingress ?? []), ...(briefing.routes?.egress ?? [])].map((each) => each.id))
  );
}

async function read(file: Blob): Promise<Opened> {
  const listed = await entries(file);
  const named = find(listed, "briefing.json");
  if (named === undefined) throw new NotOpened("not-a-pack");
  const readme = find(listed, "READ-ME.txt");
  // Without it, what was left out could not be said.
  if (readme === undefined) throw new NotOpened("damaged");

  let document: unknown;
  try {
    document = JSON.parse(await (await content(file, named, MOST_BRIEFING)).text());
  } catch (error) {
    if (error instanceof SyntaxError) throw new NotOpened("damaged");
    throw error;
  }
  const schema = (document as { schema?: unknown } | null)?.schema;
  if (typeof schema === "string" && /^briefing\.v\d+$/.test(schema) && schema !== "briefing.v1") {
    throw new NotOpened("another-version");
  }
  // The checker is large, so it loads when a pack is opened.
  const { briefing: meets } = await import("../generated/checker");
  if (!meets(document)) throw new NotOpened("not-a-briefing");
  const briefing = document as Briefing;
  if (!sound(briefing)) throw new NotOpened("not-a-briefing");

  const said = leftOut(await (await content(file, readme, MOST_WORDS)).text());
  const opened: Opened = {
    briefing,
    left: said.left,
    unnamed: said.unnamed || (said.left.length === 0 && cut(briefing)),
  };
  // A map that cannot be read does not keep the briefing from being shown:
  // the plan is then drawn on a plain background, and the map says so.
  const drawn = find(listed, "map.pmtiles");
  if (drawn !== undefined) {
    const map = await large(file, drawn, MOST_MAP).catch(() => undefined);
    if (map !== undefined && (await map.slice(0, MAGIC.length).text()) === MAGIC) opened.map = map;
  }
  return opened;
}

export async function open(file: Blob): Promise<Opened> {
  try {
    return await read(file);
  } catch (error) {
    if (error instanceof NotOpened) throw error;
    if (error instanceof NotZip) throw new NotOpened("not-a-pack");
    if (error instanceof Damaged) throw new NotOpened("damaged");
    // The browser could not read the file: it was moved, or the card it is
    // on was taken out.
    throw new NotOpened("damaged");
  }
}
