// briefing.ts: what the briefing screen needs to read a briefing (ADR 0020,
// 0030, 0031): which shape its verdict has, whether it is out of date, and
// the plain words for the names policy uses. The words for a policy failure
// are here, not in the bundle, because the bundle may be what failed.
import type { Briefing, FailureVerdict, Verdict } from "../generated/briefing";

export type { Briefing, FailureVerdict, Verdict };
export type Finding = Briefing["findings"][number];
export type Ledger = Briefing["sources"][number];
export type Route = NonNullable<Briefing["routes"]>["ingress"][number];
export type EmergencyPlan = NonNullable<Briefing["emergency_plan"]>;
export type Facility = EmergencyPlan["facilities"][number];
export type Domain = Finding["domain"];
export type Severity = Finding["severity"];
export type VerdictClass = Verdict["class"];

// PROVISIONAL wording, held in the app (ADR 0020). A person reviews it with
// the policy bundle's text before the app is opened to the public.
export const FAILURE = {
  word: "Not recommended",
  sentence:
    "Not recommended, because the assessment could not be completed. No source is behind this answer: the part of the service that applies the rules did not answer.",
  notice:
    "No assessment was made. This briefing holds what the run had gathered before it stopped. The absence of a warning in it means nothing.",
} as const;

// The word that heads each verdict. The sentence under it is the policy's.
export const VERDICT_WORDS: Record<VerdictClass, string> = {
  proceed: "No reason found not to go",
  "insufficient-information": "Not enough information",
  "do-not-proceed": "Not recommended",
};

export type Shown =
  | { kind: "verdict"; verdict: Verdict }
  | { kind: "failure"; verdict: FailureVerdict }
  | { kind: "none" };

// The verdict, by the outcome that says which shape it has.
export function shown(briefing: Briefing): Shown {
  const verdict = briefing.verdict;
  if (verdict === undefined) return { kind: "none" };
  if (briefing.outcome.kind === "not-assessed") return { kind: "failure", verdict: verdict as unknown as FailureVerdict };
  if (briefing.outcome.kind === "assessed") return { kind: "verdict", verdict: verdict as unknown as Verdict };
  return { kind: "none" };
}

// A briefing with no valid_until (an emergency, or one not assessed) is not
// marked: it never said it was reliable.
export function outOfDate(briefing: Briefing, now: Date): boolean {
  return briefing.valid_until !== undefined && now.getTime() >= Date.parse(briefing.valid_until);
}

// The domains in the order the briefing gives them (vocabulary.domains).
export const DOMAINS: readonly Domain[] = [
  "advisories",
  "weather",
  "hazards",
  "access-and-traffic",
  "health",
  "security",
  "seasonal-and-historical",
];

export const DOMAIN_WORDS: Record<Domain, string> = {
  advisories: "Advisories",
  weather: "Weather",
  hazards: "Hazards",
  "access-and-traffic": "Access and traffic",
  health: "Health",
  security: "Security",
  "seasonal-and-historical": "Seasonal and historical",
};

export function byDomain(findings: readonly Finding[]): { domain: Domain; findings: Finding[] }[] {
  return DOMAINS.map((domain) => ({ domain, findings: findings.filter((each) => each.domain === domain) })).filter(
    (group) => group.findings.length > 0,
  );
}

export const SEVERITIES: readonly Severity[] = ["Extreme", "Severe", "Moderate", "Minor", "Unknown"];

export const STATUS_WORDS: Record<NonNullable<Ledger["status"]>, string> = {
  answered: "Answered",
  empty: "Answered, with nothing for this plan",
  stale: "Too old to rely on",
  unreachable: "Could not be reached",
  "not-covered": "Does not cover this plan",
  "link-only": "Not asked: check it yourself",
};

// A ledger line policy gave no status (an emergency or a briefing not
// assessed) is described from its facts.
export function status(line: Ledger): string {
  if (line.status !== undefined) return STATUS_WORDS[line.status];
  if (line.facts === undefined) return STATUS_WORDS["link-only"];
  if (!line.facts.covered) return STATUS_WORDS["not-covered"];
  if (!line.facts.reached) return STATUS_WORDS.unreachable;
  return line.facts.reported === "nothing" ? STATUS_WORDS.empty : STATUS_WORDS.answered;
}

/** How many of a source's records can tell nothing about a risk (ADR 0048). */
export function leftOut(count: number): string {
  return count === 1
    ? "1 record here cannot tell of a risk, and is not listed."
    : `${count} records here cannot tell of a risk, and are not listed.`;
}

const ELEMENT_WORDS: Record<string, string> = {
  "egress-primary": "a main way out",
  "egress-alternate": "a second way out that stands apart from the first",
  hospital: "a hospital within reach",
  shelter: "a shelter",
  station: "a staffed station",
  numbers: "emergency numbers",
  "check-ins": "times to check in",
};

const BLOCK_WORDS: Record<string, string> = {
  "verdict.blocks.closure": "An official closure covers the plan.",
  "verdict.blocks.any-closure": "A closure covers the plan.",
  "verdict.blocks.evacuation": "An evacuation order covers the plan.",
  "verdict.blocks.do-not-travel": "An advisory says not to travel to the destination.",
  "verdict.blocks.history": "What happened here in past years blocks this plan.",
  "verdict.blocks.threshold": "Its levels reach this kind of plan's limit.",
  "verdict.blocks.egress-lost": "Every way out is lost: a closure lies on each, with no way round.",
};

const CONDITION_WORDS: Record<string, string> = {
  "verdict.condition.expired": "It has expired. It is listed so that you can check.",
  "verdict.condition.in-margin": "It is near the plan, not on it.",
  "verdict.condition.extracted": "Its levels were read from the source's own words, so it cannot block alone.",
  "verdict.condition.baseline": "It is about past years, not now.",
  "verdict.condition.low-tier": "Its source is not one that can block alone.",
  "verdict.condition.below-severity": "It is below this kind of plan's limit for severity.",
  "verdict.condition.below-certainty": "It is below this kind of plan's limit for certainty.",
};

export type Shortfall = Verdict["shortfalls"][number];

// One sentence for what a shortfall says is missing. The sources it names
// are listed beside it by the screen, from the ledger.
export function shortfall(entry: Shortfall, headline: (id: string) => string | undefined): string {
  switch (entry.rule) {
    case "verdict.short.domain":
      return entry.domain === undefined
        ? "Not enough sources answered."
        : `Not enough sources answered for ${DOMAIN_WORDS[entry.domain].toLowerCase()}.`;
    case "verdict.short.emergency":
      return `The emergency plan is missing ${ELEMENT_WORDS[entry.element ?? ""] ?? "a part it needs"}.`;
    case "verdict.short.emergency-not-judged":
      return "The emergency plan could not be checked.";
    case "verdict.short.sources-not-judged":
      return "Whether enough sources answered could not be checked.";
    case "verdict.short.profile-limits-not-defined":
      return "This kind of plan has no limits set yet, so no source can settle it either way.";
    case "verdict.short.unsettled": {
      const said = entry.finding === undefined ? undefined : headline(entry.finding);
      return said === undefined ? "A finding could not be weighed." : `A finding could not be weighed: ${said}`;
    }
    default:
      return `Something is missing (${entry.rule}).`;
  }
}

export function blocker(rule: string): string {
  return BLOCK_WORDS[rule] ?? `It blocks this plan (${rule}).`;
}

export function condition(rule: string): string {
  return CONDITION_WORDS[rule] ?? `It does not block, and still matters (${rule}).`;
}

// The routes' names, by leg and role. A second alternate is numbered.
export function routeName(leg: "ingress" | "egress", route: Route, routes: readonly Route[]): string {
  const way = leg === "ingress" ? "Way in" : "Way out";
  if (route.role === "primary") return way;
  const alternates = routes.filter((each) => each.role === "alternate");
  return alternates.length > 1 ? `${way}, alternate ${alternates.indexOf(route) + 1}` : `${way}, alternate`;
}

// Why a briefing gives no second way out (ADR 0052).
export const NO_SECOND_WAY_WORDS: Record<NonNullable<NonNullable<Briefing["routes"]>["no_second_way"]>, string> = {
  "drawn-by-hand": "No second way out was looked for, because the way out was drawn by hand.",
  "none-found": "No second way out was found that stands apart from the first.",
  "not-looked-for": "No second way out was looked for, because the router could not be asked.",
};

export function distance(metres: number): string {
  if (metres < 1000) return `${metres} m`;
  const km = metres / 1000;
  const miles = metres / 1609.344;
  return `${km.toFixed(1)} km (${miles.toFixed(1)} mi)`;
}

export function duration(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const rest = minutes % 60;
  return rest === 0 ? `${Math.floor(minutes / 60)} h` : `${Math.floor(minutes / 60)} h ${rest} min`;
}

// A time in the destination's zone, named, so a briefing read elsewhere is
// not misread. With no zone, the device's.
export function when(utc: string, zone?: string, locale?: string): string {
  return new Intl.DateTimeFormat(locale, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: zone,
    timeZoneName: "short",
  }).format(new Date(utc));
}

// The lists do not say whether a station is staffed (ADR 0050).
export const FACILITY_WORDS: Record<Facility["kind"], string> = {
  hospital: "Hospital",
  shelter: "Shelter",
  station: "Station",
};

const FACILITY_KINDS: Facility["kind"][] = ["hospital", "shelter", "station"];

const FACILITY_PLURALS: Record<Facility["kind"], string> = {
  hospital: "hospitals",
  shelter: "open shelters",
  station: "stations",
};

// What the lists cannot tell, said wherever a place is listed (ADR 0050).
export const FACILITY_LIMITS =
  "Distances are in a straight line. The way by road is longer. The lists do not say which hospital has an " +
  "emergency department, or whether a station is staffed. Check before you rely on one.";

// A facility source is not in the ledger (ADR 0021). The emergency plan names it.
export function listName(plan: EmergencyPlan, id: string): string {
  return plan.lists?.find((each) => each.id === id)?.name ?? id;
}

// For each kind with no place listed, why: no list covers the place, the
// list did not answer, or it answered and nothing is near enough. The three
// are never said as one. A pack says when it left them out. A briefing made before the lists were named does
// not say which, and neither does this.
export function noneListed(plan: EmergencyPlan): string[] {
  if (plan.lists === undefined) {
    return plan.facilities.length === 0 ? ["No hospital, shelter or station is listed."] : [];
  }
  const said: string[] = [];
  for (const kind of FACILITY_KINDS) {
    if (plan.facilities.some((each) => each.kind === kind)) continue;
    const lists: NonNullable<EmergencyPlan["lists"]> = plan.lists.filter((each) => each.kinds.includes(kind));
    const silent = lists.filter((each) => !each.reached).map((each) => each.name);
    const withheld = lists.filter((each) => each.withheld).map((each) => each.name);
    const plural = FACILITY_PLURALS[kind];
    if (withheld.length) {
      said.push(`The ${plural} are left out of this copy: ${withheld.join(", ")} may not be passed on.`);
    } else if (lists.length === 0) {
      said.push(`No list of ${plural} covers this place.`);
    } else if (silent.length === lists.length) {
      said.push(`The list of ${plural} did not answer: ${silent.join(", ")}. None is shown, and some may be near.`);
    } else {
      const rest = silent.length ? ` ${silent.join(", ")} did not answer.` : "";
      said.push(`No ${plural} were found within the distance this kind of plan allows.${rest}`);
    }
  }
  return said;
}

export const PROFILE_WORDS: Record<string, string> = {
  travel: "Travel",
  camping: "Camping",
  event: "An event",
  mission: "A mission",
  "emergency-response": "Emergency response",
};

export const MODE_WORDS: Record<string, string> = { drive: "by car", cycle: "by bicycle", walk: "on foot" };

type Corner = [number, number];

// The box around every position in these geometries, so the map opens on
// what the briefing shows.
export function extent(geometries: readonly { coordinates: unknown }[]): [Corner, Corner] | undefined {
  let west = Infinity;
  let south = Infinity;
  let east = -Infinity;
  let north = -Infinity;
  const visit = (node: unknown): void => {
    if (!Array.isArray(node)) return;
    if (node.length >= 2 && typeof node[0] === "number" && typeof node[1] === "number") {
      west = Math.min(west, node[0]);
      east = Math.max(east, node[0]);
      south = Math.min(south, node[1]);
      north = Math.max(north, node[1]);
      return;
    }
    for (const each of node) visit(each);
  };
  for (const geometry of geometries) visit(geometry.coordinates);
  if (!Number.isFinite(west)) return undefined;
  return [
    [west, south],
    [east, north],
  ];
}

// A source's name, from the ledger, by its id.
export function sourceName(briefing: Briefing, id: string): string {
  return briefing.sources.find((each) => each.id === id)?.name ?? id;
}

const MEETS_WORDS: Record<string, string> = { destination: "the destination", ingress: "the way in", egress: "the way out" };

export function meets(parts: readonly string[]): string {
  const words = parts.map((each) => MEETS_WORDS[each] ?? each);
  if (words.length < 2) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`;
}
