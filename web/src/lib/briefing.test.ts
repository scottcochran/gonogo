// briefing.test.ts: reading a briefing. The examples are the briefing
// schema's own valid examples, so the app reads what the contract allows.
import { describe, expect, it } from "vitest";
import { example } from "../testing/examples";
import {
  blocker,
  byDomain,
  condition,
  distance,
  duration,
  extent,
  listName,
  meets,
  noneListed,
  outOfDate,
  routeName,
  shortfall,
  shown,
  status,
  when,
  type Ledger,
  type Route,
} from "./briefing";

describe("the verdict's shape", () => {
  it("is policy's for an assessed briefing", () => {
    const verdict = shown(example("assessed-do-not-proceed"));
    expect(verdict.kind).toBe("verdict");
    expect(verdict.kind === "verdict" && verdict.verdict.class).toBe("do-not-proceed");
  });

  it("is the app's own when policy failed", () => {
    expect(shown(example("not-assessed"))).toEqual({
      kind: "failure",
      verdict: { class: "do-not-proceed", reason: "policy-unavailable" },
    });
  });

  it("is none for an emergency", () => {
    expect(shown(example("emergency")).kind).toBe("none");
  });
});

describe("out of date", () => {
  const briefing = example("assessed-proceed");
  const until = Date.parse(briefing.valid_until ?? "");

  it("is marked from the time it stops being reliable", () => {
    expect(outOfDate(briefing, new Date(until - 1000))).toBe(false);
    expect(outOfDate(briefing, new Date(until))).toBe(true);
  });

  it("is never marked on a briefing that gave no time", () => {
    expect(outOfDate(example("emergency"), new Date("2100-01-01T00:00:00Z"))).toBe(false);
  });
});

describe("findings", () => {
  it("are grouped in the order of the domains, leaving out empty ones", () => {
    const groups = byDomain(example("assessed-do-not-proceed").findings);
    expect(groups.map((each) => each.domain)).toEqual(["weather", "access-and-traffic", "seasonal-and-historical"]);
  });

  it("say what they meet in a sentence", () => {
    expect(meets(["destination"])).toBe("the destination");
    expect(meets(["ingress", "egress"])).toBe("the way in and the way out");
    expect(meets(["destination", "ingress", "egress"])).toBe("the destination, the way in and the way out");
  });
});

describe("the verdict in words", () => {
  const headline = (id: string) => (id === "f" ? "Bear Lake Road closed" : undefined);

  it("names each blocker and condition, and falls back to the rule", () => {
    expect(blocker("verdict.blocks.egress-lost")).toMatch(/Every way out is lost/);
    expect(blocker("verdict.blocks.new-row")).toBe("It blocks this plan (verdict.blocks.new-row).");
    expect(condition("verdict.condition.in-margin")).toBe("It is near the plan, not on it.");
  });

  it("says what each shortfall is missing", () => {
    expect(shortfall({ rule: "verdict.short.domain", domain: "hazards", sources: ["x"] }, headline)).toBe(
      "Not enough sources answered for hazards.",
    );
    expect(shortfall({ rule: "verdict.short.emergency", element: "egress-alternate" }, headline)).toBe(
      "The emergency plan is missing a second way out that stands apart from the first.",
    );
    expect(shortfall({ rule: "verdict.short.emergency", element: "numbers" }, headline)).toBe(
      "The emergency plan is missing emergency numbers.",
    );
    expect(shortfall({ rule: "verdict.short.unsettled", finding: "f" }, headline)).toBe(
      "A finding could not be weighed: Bear Lake Road closed",
    );
  });
});

describe("the ledger", () => {
  const line = (more: Partial<Ledger>): Ledger => ({ id: "s", name: "S", link: "https://s.example/", domains: ["weather"], ...more });

  it("uses policy's status when there is one", () => {
    expect(status(line({ status: "stale" }))).toBe("Too old to rely on");
  });

  it("describes the facts when policy gave no status", () => {
    expect(status(line({ facts: { covered: false, reached: false } }))).toBe("Does not cover this plan");
    expect(status(line({ facts: { covered: true, reached: false } }))).toBe("Could not be reached");
    expect(status(line({ facts: { covered: true, reached: true, fetched: "2026-07-18T02:00:00Z", reported: "nothing" } }))).toBe(
      "Answered, with nothing for this plan",
    );
  });
});

describe("the nearest help", () => {
  const plan = () => structuredClone(example("assessed-proceed").emergency_plan!);

  it("names a place's list from the emergency plan, which the ledger does not hold", () => {
    expect(listName(plan(), "us-usgs-structures")).toBe("National structures");
    expect(listName(plan(), "a-list-not-named")).toBe("a-list-not-named");
  });

  it("says that a list did not answer, and never that nothing is near", () => {
    expect(noneListed(plan())).toEqual([
      "The list of open shelters did not answer: Open shelters. None is shown, and some may be near.",
    ]);
  });

  it("says that a list answered and nothing is near enough", () => {
    const answered = plan();
    answered.lists = (answered.lists ?? []).map((each) => ({ ...each, reached: true, fetched: "2026-07-18T02:00:56Z" }));
    answered.facilities = answered.facilities.filter((each) => each.kind !== "hospital");
    expect(noneListed(answered)).toEqual([
      "No hospitals were found within the distance this kind of plan allows.",
      "No open shelters were found within the distance this kind of plan allows.",
    ]);
  });

  it("does not guess for a briefing made before the lists were named", () => {
    const older = plan();
    delete older.lists;
    expect(noneListed(older)).toEqual([]);
    expect(listName(older, "us-usgs-structures")).toBe("us-usgs-structures");
    older.facilities = [];
    expect(noneListed(older)).toEqual(["No hospital, shelter or station is listed."]);
  });

  it("says that a pack left a list's places out", () => {
    const packed = plan();
    packed.lists = (packed.lists ?? []).map((each) =>
      each.id === "us-fema-open-shelters" ? { ...each, reached: true, withheld: true as const } : each,
    );
    expect(noneListed(packed)).toEqual([
      "The open shelters are left out of this copy: Open shelters may not be passed on.",
    ]);
  });

  it("says that no list covers the place", () => {
    const abroad = plan();
    abroad.lists = [];
    abroad.facilities = [];
    expect(noneListed(abroad)).toEqual([
      "No list of hospitals covers this place.",
      "No list of open shelters covers this place.",
      "No list of stations covers this place.",
    ]);
  });
});

describe("routes and measures", () => {
  it("names the routes by leg and role", () => {
    const routes = example("assessed-proceed").routes?.egress ?? [];
    expect(routes.map((each) => routeName("egress", each, routes))).toEqual(["Way out", "Way out, alternate"]);
  });

  it("numbers alternates when there is more than one", () => {
    const primary: Route = {
      id: "a",
      role: "primary",
      geometry: { type: "LineString", coordinates: [[0, 0], [1, 1]] },
      distance_m: 1,
    };
    const second: Route = { ...primary, id: "b", role: "alternate" };
    const third: Route = { ...primary, id: "c", role: "alternate" };
    const routes = [primary, second, third];
    expect(routeName("ingress", third, routes)).toBe("Way in, alternate 2");
  });

  it("gives distances and times in words", () => {
    expect(distance(60)).toBe("60 m");
    expect(distance(16900)).toBe("16.9 km (10.5 mi)");
    expect(duration(31)).toBe("31 min");
    expect(duration(120)).toBe("2 h");
    expect(duration(102)).toBe("1 h 42 min");
  });

  it("names the time zone with every time", () => {
    expect(when("2026-07-18T15:00:00Z", "America/Denver", "en-US")).toBe("Jul 18, 2026, 09:00 AM MDT");
  });

  it("finds the box around every position", () => {
    expect(
      extent([
        { coordinates: [-105.6, 40.3] },
        { coordinates: [[[-105.7, 40.2], [-105.5, 40.4], [-105.6, 40.25]]] },
      ]),
    ).toEqual([
      [-105.7, 40.2],
      [-105.5, 40.4],
    ]);
    expect(extent([])).toBeUndefined();
  });
});
