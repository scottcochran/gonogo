// interface.spec.ts: the interface checks of ADR 0038, on the built app with
// the api's headers. Every screen, in both themes, at phone, tablet and
// desktop widths, in Chromium and WebKit: axe-core finds no violation of
// WCAG 2.2 AA, nothing scrolls sideways, and the browser reports no error,
// which is where a Content-Security-Policy violation would show.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const RUN = "local-019c1a2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b";
const TOKEN = "t".repeat(32);
const WIDTHS = [320, 768, 1280] as const;
const THEMES = ["light", "dark"] as const;
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

// The briefing schema's own valid examples. Outside the tree, set
// GONOGO_SCHEMAS to app/schemas.
const SCHEMAS = process.env.GONOGO_SCHEMAS ?? new URL("../../app/schemas", import.meta.url).pathname;
type Example = "assessed-proceed" | "assessed-do-not-proceed" | "emergency" | "not-assessed";
function example(name: Example): Record<string, unknown> {
  return JSON.parse(readFileSync(join(SCHEMAS, "briefing/examples/v1/valid", `${name}.json`), "utf8")) as Record<
    string,
    unknown
  >;
}

interface Screen {
  name: string;
  open: (page: Page) => Promise<void>;
}

// The api is answered here, so the checks need no running service.
async function withRun(page: Page): Promise<void> {
  await page.addInitScript(
    ([run, token]) => localStorage.setItem("gonogo.runs", JSON.stringify({ [run as string]: token })),
    [RUN, TOKEN],
  );
  // With no basemap the map draws on a plain background. Vite's preview
  // answers any path with the app, so the api's 404 is given here.
  await page.route("**/tiles/basemap.pmtiles", (route) => route.fulfill({ status: 404, body: "no basemap" }));
  // A briefing asks whether its pack is made. On the context, so a test that
  // answers it on the page wins, whichever was set first.
  await page.context().route(`**/runs/${RUN}/pack`, (route) => route.fulfill({ json: { run: RUN, state: "none" } }));
}

let sequence = 0;

// Server-sent events, as the api frames them, one CloudEvent each.
function stream(steps: string[], end?: { type: string; data: Record<string, unknown> }): string {
  const events = steps.map((step) => ({ type: "agent.run.step-completed.v1", data: { step } }));
  if (end !== undefined) events.push(end as (typeof events)[number]);
  return events
    .map((event) => {
      sequence += 1;
      const id = `${RUN}-${String(sequence).padStart(4, "0")}`;
      return `id: ${id}\ndata: ${JSON.stringify({ id, time: "2026-12-13T10:00:00Z", ...event })}\n\n`;
    })
    .join("");
}

async function events(page: Page, bodies: string[]): Promise<void> {
  let call = 0;
  await page.route(`**/runs/${RUN}/events`, (route) => {
    const body = bodies[Math.min(call, bodies.length - 1)] ?? "";
    call += 1;
    return route.fulfill({ headers: { "Content-Type": "text/event-stream" }, body });
  });
}

async function threads(page: Page, answers: Record<string, unknown>[]): Promise<void> {
  let call = 0;
  await page.route(`**/threads/${RUN}`, (route) => {
    const json = answers[Math.min(call, answers.length - 1)];
    call += 1;
    return route.fulfill({ json });
  });
}

const ASKED = ["admit-request", "intake"];
const WAITING = { type: "agent.run.interrupted.v1", data: { step: "complete-plan" } };
const QUESTION = {
  ask: "plan",
  draft: {
    profile: "camping",
    destination: [{ name: "Turquoise Lake" }],
    ingress: { place: { name: "Denver" }, mode: "drive" },
    window: { arrive: "2027-08-14T16:00:00Z", depart: "2027-08-16T18:00:00Z", time_zone: "America/Denver" },
  },
  missing: ["destination.location", "ingress.location", "ingress.route", "egress.route"],
};

async function asking(page: Page): Promise<void> {
  await withRun(page);
  await events(page, [stream(ASKED, WAITING)]);
  await threads(page, [{ run: RUN, state: "waiting", asking: [QUESTION] }]);
  await page.goto(`/#/runs/${RUN}`);
  await expect(page.getByRole("heading", { name: "Confirm your plan" })).toBeVisible();
  await expect(page.getByText(/base map is not available/)).toBeVisible();
}

// Types a place's coordinates, behind its "Change" disclosure.
async function typeAt(page: Page, key: "start" | "destination" | "end", text: string): Promise<void> {
  const stop = page.locator("li").filter({ has: page.locator(`#${key}-where`) });
  await stop.locator("summary").click();
  await stop.locator(`#${key}-typed`).fill(text);
  await stop.getByRole("button", { name: /^Use these/ }).click();
}

// A service with a router, and the way it gives there and back.
const BEND = [-105.7, 39.5];
const RETURN = [-105.8, 39.4];
type Asked = { places: number[][]; mode: string };
async function withRoads(page: Page, answer?: (asked: Asked) => { status?: number; json: unknown }): Promise<Asked[]> {
  const asked: Asked[] = [];
  await page.route(`**/runs/${RUN}/way`, (route) => {
    const body = route.request().postDataJSON() as Asked;
    asked.push(body);
    const back = (body.places[0]?.[0] ?? 0) < -106;
    const line = [body.places[0], back ? RETURN : BEND, body.places.at(-1)];
    const way = {
      found: true,
      route: { type: "LineString", coordinates: line },
      distance_m: back ? 166_000 : 164_000,
      duration_minutes: back ? 132 : 130,
      gaps_m: back ? [2_400, 12] : [12, 2_400],
    };
    return route.fulfill(answer?.(body) ?? { json: way });
  });
  await withRun(page);
  await events(page, [stream(ASKED, WAITING)]);
  const router = { covers: "Colorado", data_date: "2026-12-20" };
  await threads(page, [{ run: RUN, state: "waiting", asking: [QUESTION], router }]);
  await page.goto(`/#/runs/${RUN}`);
  await expect(page.getByText(/base map is not available/)).toBeVisible();
  return asked;
}

// A service with a list of place names, and what it finds for each.
const NAMES = {
  covers: "Colorado",
  sources: [
    { name: "GeoNames (CC BY 4.0)", data_date: "2026-12-21" },
    { name: "U.S. Geological Survey", data_date: "2026-11-02" },
  ],
};
const LAKES = [
  { name: "Turquoise Lake", kind: "reservoir", area: "Lake County, Colorado", at: [-106.3725, 39.2647], near: { name: "Leadville", distance_m: 7_100 } },
  { name: "Turquoise Lake", kind: "lake", area: "Larimer County, Colorado", at: [-105.6547, 40.1636], near: { name: "Allenspark", distance_m: 11_900 }, also: "Lake Turquoise" },
];
async function withNames(page: Page, answer?: (name: string) => { status?: number; json: unknown }): Promise<string[]> {
  const asked: string[] = [];
  await page.route(`**/runs/${RUN}/places`, (route) => {
    const { name } = route.request().postDataJSON() as { name: string };
    asked.push(name);
    return route.fulfill(answer?.(name) ?? { json: { places: LAKES, total: 14 } });
  });
  await withRun(page);
  await events(page, [stream(ASKED, WAITING)]);
  await threads(page, [{ run: RUN, state: "waiting", asking: [QUESTION], names: NAMES }]);
  await page.goto(`/#/runs/${RUN}`);
  await expect(page.getByText(/base map is not available/)).toBeVisible();
  return asked;
}

async function markBoth(page: Page): Promise<void> {
  await typeAt(page, "start", "39.7392, -104.9903");
  await typeAt(page, "destination", "39.2508, -106.2925");
}

async function ending(
  page: Page,
  ended: Record<string, unknown>,
  steps: string[],
  briefing?: Record<string, unknown>,
): Promise<void> {
  await withRun(page);
  await events(page, [stream(steps, { type: "agent.run.completed.v1", data: { ending: ended.kind } })]);
  await threads(page, [{ run: RUN, state: "ended", ended, ...(briefing === undefined ? {} : { briefing }) }]);
  await page.goto(`/#/runs/${RUN}`);
}

const ALL = ["admit-request", "intake", "complete-plan", "admit-plan", "envelope", "source-plan", "specialist", "sufficiency", "emergency", "verdict", "narrate", "release"];

// A briefing's screen, once its map has drawn what the briefing holds.
async function briefed(page: Page, name: Example, heading: string, ended: Record<string, unknown>): Promise<void> {
  await ending(page, ended, ALL, example(name));
  await expect(page.getByRole("heading", { level: 2, name: heading })).toBeVisible();
  await expect(page.locator("[data-drawn]")).not.toHaveAttribute("data-drawn", "0");
}

// Briefings saved on the device, written to IndexedDB as the app writes them.
interface SavedEntry {
  run: string;
  saved: string;
  briefing: Record<string, unknown>;
  ended?: Record<string, unknown>;
}

function savedRun(index: number): string {
  return `local-019c1a2b-3c4d-7e5f-8a9b-${String(index).padStart(12, "0")}`;
}

async function seed(page: Page, entries: SavedEntry[]): Promise<void> {
  await page.goto("/#/accessibility");
  await page.evaluate(
    (all) =>
      new Promise<void>((resolve, reject) => {
        const opened = indexedDB.open("gonogo", 1);
        opened.onupgradeneeded = () => opened.result.createObjectStore("briefings", { keyPath: "run" });
        opened.onerror = () => reject(opened.error);
        opened.onsuccess = () => {
          const transaction = opened.result.transaction("briefings", "readwrite");
          for (const entry of all) transaction.objectStore("briefings").put(entry);
          transaction.oncomplete = () => (opened.result.close(), resolve());
          transaction.onerror = () => reject(transaction.error);
        };
      }),
    entries,
  );
  // A document of the same origin that is not the app, so the next page.goto
  // loads the app afresh rather than changing its hash.
  await page.goto("/favicon.svg");
}

const SAVED: SavedEntry[] = [
  { run: savedRun(1), saved: "2026-12-14T09:00:00Z", briefing: example("assessed-proceed"), ended: { kind: "assessed" } },
  { run: savedRun(2), saved: "2026-12-15T09:00:00Z", briefing: example("assessed-do-not-proceed"), ended: { kind: "assessed" } },
];

// The service's answers about a run's pack: the first when the page opens,
// then one for each time it is asked.
async function packs(page: Page, answers: Record<string, unknown>[]): Promise<void> {
  let call = 0;
  await page.route(`**/runs/${RUN}/pack`, (route) => {
    const json = { run: RUN, ...answers[Math.min(call, answers.length - 1)] };
    call += 1;
    return route.fulfill({ status: route.request().method() === "POST" ? 202 : 200, json });
  });
}

const PACK = {
  state: "ready",
  bytes: 3_240_000,
  name: "gonogo-2026-07-18-0201.zip",
  map: false,
  left: [{ name: "Wildfire perimeter history", link: "https://nifc-fire-history.example/" }],
};

// A pack the service's own code made (app/tests/test_pack.py keeps it so),
// from the assessed-proceed example, with a map and one source left out.
const PACK_FILE = new URL("./fixtures/pack.zip", import.meta.url).pathname;

async function openPack(page: Page): Promise<void> {
  await page.getByLabel("Download pack").setInputFiles(PACK_FILE);
  await expect(page.getByRole("heading", { level: 2, name: "No reason found not to go" })).toBeVisible();
  await expect(page.locator("[data-drawn]")).not.toHaveAttribute("data-drawn", "0");
}

const GUIDANCE = {
  instructions: [{ key: "act-now", text: "If you or anyone with you is in danger, call for help now." }],
  numbers: [{ service: "Emergency services (United States)", number: "911" }],
};

const SCREENS: Screen[] = [
  { name: "ask", open: (page) => page.goto("/#/").then(() => undefined) },
  {
    name: "ask, after the service could not be reached",
    open: async (page) => {
      await page.route("**/runs", (route) => route.abort("failed"));
      await page.goto("/#/");
      await page.getByLabel("Your plan").fill("Camping near Leadville");
      await page.getByRole("button", { name: "Get a briefing" }).click();
      await expect(page.getByText(/could not be reached/)).toBeVisible();
    },
  },
  {
    name: "run, following",
    open: async (page) => {
      await withRun(page);
      await events(page, [stream(ASKED)]);
      await threads(page, [{ run: RUN, state: "running" }]);
      await page.goto(`/#/runs/${RUN}`);
      await expect(page.getByRole("listitem").filter({ hasText: "Checking the request" })).toContainText("Done");
    },
  },
  { name: "run, confirming the plan", open: asking },
  {
    name: "run, refused",
    open: async (page) => {
      const refusals = [{ rule: "session-runs-day", text: "This device has asked for its briefings for today.", retry_at: "2026-12-14T10:00:00Z" }];
      await ending(page, { kind: "refused", refusals, guidance: GUIDANCE }, ["admit-request"]);
      await expect(page.getByText("The request was not taken.")).toBeVisible();
    },
  },
  {
    name: "run, an emergency",
    open: async (page) => {
      await ending(page, { kind: "emergency", reason: "distress", guidance: GUIDANCE }, ["admit-request", "intake", "emergency-briefing"]);
      await expect(page.getByRole("heading", { name: "What to do now" })).toBeVisible();
    },
  },
  {
    name: "briefing, not recommended",
    open: (page) => briefed(page, "assessed-do-not-proceed", "Not recommended", { kind: "assessed" }),
  },
  {
    name: "briefing, no reason found not to go",
    open: (page) => briefed(page, "assessed-proceed", "No reason found not to go", { kind: "assessed" }),
  },
  {
    name: "briefing, not assessed",
    open: (page) => briefed(page, "not-assessed", "Not recommended", { kind: "not-assessed" }),
  },
  {
    name: "briefing, an emergency",
    open: (page) =>
      briefed(page, "emergency", "If anyone is in danger now", { kind: "emergency", guidance: GUIDANCE }),
  },
  {
    name: "briefing, its pack ready",
    open: async (page) => {
      await packs(page, [PACK]);
      await briefed(page, "assessed-proceed", "No reason found not to go", { kind: "assessed" });
      await expect(page.getByRole("button", { name: "Download the pack (3.2 MB)" })).toBeVisible();
    },
  },
  {
    name: "briefing, its pack refused",
    open: async (page) => {
      const refusals = [{ rule: "admission.refuse.session-exports-day", text: "You have reached the limit of downloads for one day. Try again later.", limit: 4, retry_at: "2026-12-16T10:00:00Z" }];
      await packs(page, [{ state: "none" }, { state: "building" }, { state: "refused", refusals }]);
      await briefed(page, "assessed-proceed", "No reason found not to go", { kind: "assessed" });
      await page.getByRole("button", { name: "Make the download pack" }).click();
      await expect(page.getByText(/You can try again after/)).toBeVisible();
    },
  },
  {
    name: "saved, none",
    open: async (page) => {
      await page.goto("/#/saved");
      await expect(page.getByText("No briefings are saved on this device.")).toBeVisible();
    },
  },
  {
    name: "confirm, a way found",
    open: async (page) => {
      await withRoads(page);
      await markBoth(page);
      await page.getByRole("button", { name: "Find the way there by road" }).click();
      await expect(page.locator("#found-there")).toContainText("The way back: 166.0 km");
    },
  },
  {
    name: "confirm, a place looked up",
    open: async (page) => {
      await withNames(page);
      await page.getByRole("button", { name: "Look up “Turquoise Lake” for the destination" }).click();
      await expect(page.locator(".places li")).toHaveCount(2);
    },
  },
  {
    name: "saved, a list",
    open: async (page) => {
      await seed(page, SAVED);
      await page.goto("/#/saved");
      await expect(page.locator(".saved li")).toHaveCount(2);
    },
  },
  {
    name: "saved, one opened",
    open: async (page) => {
      await withRun(page);
      await seed(page, SAVED);
      await page.goto(`/#/saved/${savedRun(1)}`);
      await expect(page.getByRole("heading", { level: 2, name: "No reason found not to go" })).toBeVisible();
      await expect(page.locator("[data-drawn]")).not.toHaveAttribute("data-drawn", "0");
    },
  },
  {
    name: "open a pack, none chosen",
    open: async (page) => {
      await page.goto("/#/open");
      await expect(page.getByLabel("Download pack")).toBeVisible();
    },
  },
  {
    name: "open a pack, one opened",
    open: async (page) => {
      await page.goto("/#/open");
      await openPack(page);
    },
  },
  {
    name: "open a pack, not a pack",
    open: async (page) => {
      await page.goto("/#/open");
      await page.getByLabel("Download pack").setInputFiles({ name: "letter.zip", mimeType: "application/zip", buffer: Buffer.from("a letter home") });
      await expect(page.locator("#pack-problem")).toContainText("not a gonogo download pack");
    },
  },
  { name: "accessibility", open: (page) => page.goto("/#/accessibility").then(() => undefined) },
  { name: "missing", open: (page) => page.goto("/#/elsewhere").then(() => undefined) },
];

function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  return errors;
}

for (const screen of SCREENS) {
  for (const theme of THEMES) {
    for (const width of WIDTHS) {
      test(`${screen.name}, ${theme}, ${width} pixels`, async ({ page }) => {
        // The failed request on one screen is meant; anything else is not.
        const errors = watchErrors(page);
        await page.setViewportSize({ width, height: 900 });
        await page.emulateMedia({ colorScheme: theme });
        await screen.open(page);
        await expect(page.locator("main h1")).toBeVisible();

        const scan = await new AxeBuilder({ page }).withTags(TAGS).analyze();
        expect(scan.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual(
          [],
        );

        const sideways = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(sideways).toBeLessThanOrEqual(0);

        // The basemap's 404 is meant too: it is how the map learns there is none.
        expect(
          errors.filter(
            (text) => !text.includes("net::ERR_FAILED") && !text.includes("Load failed") && !text.includes("404"),
          ),
        ).toEqual([]);
      });
    }
  }
}

test("a chosen theme is kept on the device, and System forgets it", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/#/");
  await page.getByRole("radio", { name: "Dark" }).check();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.getByRole("radio", { name: "Dark" })).toBeChecked();
  await page.getByRole("radio", { name: "System" }).check();
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", /.*/);
});

test("the dark theme chosen on a light system is the dark theme", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/#/");
  const light = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await page.getByRole("radio", { name: "Dark" }).check();
  const dark = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  expect(dark).not.toBe(light);
  const scan = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(scan.violations).toEqual([]);
});

// Safari moves Tab between form fields only, unless the user changes a
// setting; Option+Tab reaches links, as a Safari keyboard user presses it.
test("the first key press reaches the link that skips to the content", async ({ page, browserName }) => {
  await page.goto("/#/");
  await page.keyboard.press(browserName === "webkit" ? "Alt+Tab" : "Tab");
  await expect(page.getByRole("link", { name: "Skip to the content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
  await expect(page.getByRole("heading", { level: 1, name: "Check a plan" })).toBeVisible();
  expect(new URL(page.url()).hash).toBe("#/");
});

test("moving to another screen puts focus on its heading and names it in the title", async ({ page }) => {
  await page.goto("/#/");
  await page.getByRole("link", { name: "Accessibility" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Accessibility" })).toBeFocused();
  await expect(page).toHaveTitle("Accessibility - gonogo");
});

test("a started run opens its screen", async ({ page }) => {
  await page.route("**/runs", (route) => route.fulfill({ status: 202, json: { run: RUN, token: TOKEN } }));
  await events(page, [stream([])]);
  await threads(page, [{ run: RUN, state: "queued" }]);
  await page.goto("/#/");
  await page.getByLabel("Your plan").fill("Camping near Leadville");
  await page.getByRole("button", { name: "Get a briefing" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Your briefing" })).toBeFocused();
  await expect(page.getByRole("listitem").filter({ hasText: "Checking the request" })).toContainText("In progress");
});

test("a page answering in place of the api is said plainly, not followed forever", async ({ page }) => {
  await withRun(page);
  const html = { status: 200, contentType: "text/html", body: "<!doctype html><title>gonogo</title>" };
  await page.route(`**/runs/${RUN}/events`, (route) => route.fulfill(html));
  await page.route(`**/threads/${RUN}`, (route) => route.fulfill(html));
  await page.goto(`/#/runs/${RUN}`);
  await expect(page.getByRole("alert")).toContainText("cannot read");
});

test("a plan confirmed with nothing marked says what is missing, and sends nothing", async ({ page }) => {
  let answered = 0;
  await page.route(`**/threads/${RUN}/resume`, (route) => (answered++, route.fulfill({ status: 202, json: {} })));
  await asking(page);
  await page.getByRole("button", { name: "Confirm the plan" }).click();
  const summary = page.getByRole("alert").filter({ hasText: "Check these before you confirm" });
  await expect(summary).toBeFocused();
  await expect(summary).toContainText("Mark the destination on the map.");
  await expect(summary).toContainText("Mark where you start on the map.");
  expect(answered).toBe(0);
});

test("a plan marked by typed coordinates and the map's centre is sent, and the run goes on to its end", async ({
  page,
}) => {
  let sent: unknown;
  await page.route(`**/threads/${RUN}/resume`, (route) => {
    sent = route.request().postDataJSON();
    return route.fulfill({ status: 202, json: { run: RUN } });
  });
  await withRun(page);
  const rest = ["complete-plan", "admit-plan", "envelope", "source-plan", "specialist", "sufficiency", "emergency", "verdict", "narrate", "release"];
  await events(page, [
    stream(ASKED, WAITING),
    stream(rest, { type: "agent.run.completed.v1", data: { ending: "assessed", verdict: "go" } }),
  ]);
  await threads(page, [
    { run: RUN, state: "waiting", asking: [QUESTION] },
    { run: RUN, state: "ended", ended: { kind: "assessed" }, briefing: example("assessed-proceed") },
  ]);
  await page.goto(`/#/runs/${RUN}`);

  // The start is chosen first; typing the destination leaves it chosen.
  await expect(page.getByRole("radio", { name: /Start/ })).toBeChecked();
  await typeAt(page, "destination", "39.2508, -106.2925");
  await expect(page.locator("#destination-where")).toHaveText("39.2508, -106.2925");
  await typeAt(page, "start", "39.7392 -104.9903");
  // Marked again by the map's button: the map is centred on the start.
  await page.getByRole("radio", { name: /Start/ }).check();
  await page.getByRole("button", { name: "Mark the start here: Denver" }).click();
  await expect(page.locator("#start-where")).toHaveText("39.7392, -104.9903");
  // The map now centres on the start; a point marked here is on it.
  await page.getByRole("button", { name: "Add a point on the way there at the cross" }).click();
  await expect(page.getByText("Point 1: 39.7392, -104.9903")).toBeVisible();

  await page.getByRole("button", { name: "Confirm the plan" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "No reason found not to go" })).toBeVisible();
  // Progress folds away under the briefing, and still says it is done.
  await expect(page.getByText(/^The run has finished: \d+ of \d+ steps done$/)).toBeVisible();

  const plan = (sent as { answer: { plan: Record<string, unknown> } }).answer.plan;
  expect(plan).toMatchObject({
    profile: "camping",
    destination: [{ name: "Turquoise Lake", geometry: { type: "Point", coordinates: [-106.2925, 39.2508] } }],
    ingress: {
      place: { name: "Denver", geometry: { type: "Point", coordinates: [-104.9903, 39.7392] } },
      mode: "drive",
      route: { type: "LineString", coordinates: [[-104.9903, 39.7392], [-104.9903, 39.7392], [-106.2925, 39.2508]] },
    },
    egress: { route: { coordinates: [[-106.2925, 39.2508], [-104.9903, 39.7392], [-104.9903, 39.7392]] } },
    window: { arrive: "2027-08-14T16:00:00Z", depart: "2027-08-16T18:00:00Z", time_zone: "America/Denver" },
  });
});

test("a way found by road is described, drawn and sent as the plan's route", async ({ page }) => {
  let sent: unknown;
  await page.route(`**/threads/${RUN}/resume`, (route) => {
    sent = route.request().postDataJSON();
    return route.fulfill({ status: 202, json: { run: RUN } });
  });
  const asked = await withRoads(page);
  const find = page.getByRole("button", { name: "Find the way there by road" });
  await find.click();
  await expect(page.locator("#found-there")).toContainText("Mark the start and the destination first.");
  expect(asked).toEqual([]);

  await markBoth(page);
  await find.click();
  const found = page.locator("#found-there");
  await expect(found).toContainText("The way there: 164.0 km (101.9 mi), about 2 h 10 min without traffic.");
  await expect(found).toContainText("The way back: 166.0 km (103.1 mi), about 2 h 12 min without traffic.");
  await expect(found).toContainText("The nearest road is 2.4 km (1.5 mi) from the destination.");
  await expect(found).toContainText("OpenStreetMap contributors, Colorado");
  // Two places, the way there, and the way back.
  await expect(page.locator("[data-drawn]")).toHaveAttribute("data-drawn", "4");
  expect(asked).toEqual([
    { places: [[-104.9903, 39.7392], [-106.2925, 39.2508]], mode: "drive" },
    { places: [[-106.2925, 39.2508], [-104.9903, 39.7392]], mode: "drive" },
  ]);

  await page.getByRole("button", { name: "Confirm the plan" }).click();
  await expect.poll(() => sent).toMatchObject({
    answer: {
      plan: {
        ingress: { route: { coordinates: [[-104.9903, 39.7392], BEND, [-106.2925, 39.2508]] } },
        egress: { route: { coordinates: [[-106.2925, 39.2508], RETURN, [-104.9903, 39.7392]] } },
      },
    },
  });
});

test("a way found is dropped when the way of travelling changes, and can be given up", async ({ page }) => {
  await withRoads(page);
  await markBoth(page);
  const find = page.getByRole("button", { name: "Find the way there by road" });
  const found = page.locator("#found-there");
  await find.click();
  await expect(found).toContainText("164.0 km");
  await page.getByLabel("How you travel there").selectOption("cycle");
  await expect(found).not.toContainText("164.0 km");
  await expect(found).toContainText("drawn in straight lines again");
  await find.click();
  await expect(found).toContainText("164.0 km");
  await expect(found).not.toContainText("drawn in straight lines again");
  await page.getByRole("button", { name: "Use straight lines instead for the way there" }).click();
  await expect(found).not.toContainText("164.0 km");
  await expect(found).toContainText("Until a way is found, straight lines join the places.");
});

test("no way, and a service that could not look, are said apart", async ({ page }) => {
  let down = false;
  await withRoads(page, () =>
    down ? { status: 503, json: { detail: "" } } : { json: { found: false, why: "no road joins the places" } },
  );
  await markBoth(page);
  const find = page.getByRole("button", { name: "Find the way there by road" });
  const found = page.locator("#found-there");
  await find.click();
  await expect(found).toContainText("No way was found: no road joins the places. The roads cover Colorado.");
  down = true;
  await find.click();
  await expect(found).toContainText("The service could not look for a way.");
  await expect(found).not.toContainText("No way was found");
});

test("a service with no router offers no way by road", async ({ page }) => {
  await asking(page);
  await expect(page.getByRole("button", { name: /by road/ })).toHaveCount(0);
});

test("a place looked up by name is picked, marked and named", async ({ page }) => {
  let sent: unknown;
  await page.route(`**/threads/${RUN}/resume`, (route) => {
    sent = route.request().postDataJSON();
    return route.fulfill({ status: 202, json: { run: RUN } });
  });
  const asked = await withNames(page);
  const look = page.getByRole("button", { name: "Look up “Turquoise Lake” for the destination" });
  expect(asked).toEqual([]);
  await look.focus();
  await page.keyboard.press("Enter");
  const found = page.locator(".places").filter({ has: look });
  await expect(found).toContainText("2 of 14 places are shown. To see others, add the county to the name.");
  await expect(page.getByRole("status").filter({ hasText: "2 of 14 places are shown." })).toHaveCount(1);
  await expect(found).toContainText("GeoNames (CC BY 4.0)");
  // Nothing is marked until one is picked.
  await expect(page.locator("#destination-where")).toHaveText("Not marked yet");
  const second = found.locator("li").nth(1);
  await expect(second).toContainText("lake, Larimer County, Colorado");
  await expect(second).toContainText("11.9 km (7.4 mi) from Allenspark");
  await expect(second).toContainText("also called Lake Turquoise");
  await found.locator("li").first().getByRole("button").click();
  await expect(page.locator("#destination-where")).toHaveText("39.2647, -106.3725");
  await expect(found.locator("li")).toHaveCount(0);
  await expect(look).toBeFocused();
  // The map went there: a point marked at the cross is on it.
  await page.getByRole("button", { name: "Add a point on the way there at the cross" }).click();
  await expect(page.getByText("Point 1: 39.2647, -106.3725")).toBeVisible();
  await page.getByRole("button", { name: "Remove point 1 on the way there" }).click();

  await typeAt(page, "start", "39.7392, -104.9903");
  await page.getByRole("button", { name: "Confirm the plan" }).click();
  await expect.poll(() => sent).toMatchObject({
    answer: {
      plan: { destination: [{ name: "Turquoise Lake", geometry: { type: "Point", coordinates: [-106.3725, 39.2647] } }] },
    },
  });
  expect(asked).toEqual(["Turquoise Lake"]);
});

test("a name that is changed, unknown or not looked up says so", async ({ page }) => {
  await withNames(page, (name) => (name === "Nowhere" ? { json: { places: [], total: 0 } } : { status: 503, json: { detail: "" } }));
  const stop = page.locator("li").filter({ has: page.locator("#start-where") });
  await stop.getByRole("button", { name: /^Look up “Denver”/ }).click();
  await expect(stop).toContainText("The service could not look up the name.");
  await stop.locator("summary").click();
  await stop.getByLabel("Name").fill("Nowhere");
  await expect(stop).not.toContainText("could not look up");
  await stop.getByRole("button", { name: /^Look up “Nowhere”/ }).click();
  await expect(stop).toContainText("No place in Colorado has this name.");
  await stop.getByLabel("Name").fill("");
  await expect(stop.getByRole("button", { name: /^Look up/ })).toHaveCount(0);
  await expect(stop.locator("summary")).toContainText("Type a name to look up, or coordinates");
});

test("a service with no place names offers no lookup", async ({ page }) => {
  await asking(page);
  await expect(page.getByRole("button", { name: /^Look up/ })).toHaveCount(0);
});

test("another way back is found from the box, and its place is the next to mark", async ({ page }) => {
  await asking(page);
  const box = page.getByRole("checkbox", { name: "Come back the same way, to the start" });
  await expect(box).toBeChecked();
  await expect(page.getByText(/clear this box/)).toBeVisible();
  await box.focus();
  await page.keyboard.press("Space");
  await expect(box).toBeFocused();
  await expect(page.getByRole("radio", { name: /Where you go afterwards/ })).toBeChecked();
  await expect(page.getByRole("button", { name: /^Mark where you go afterwards here/ })).toBeVisible();
  // Put back, the place no longer shown is no longer the one to mark.
  await page.keyboard.press("Space");
  await expect(page.getByRole("radio", { name: /Start/ })).toBeChecked();
  await expect(page.getByRole("button", { name: /^Mark the start here/ })).toBeVisible();
});

test("a request that goes on to another place shows it", async ({ page }) => {
  await withRun(page);
  await events(page, [stream(ASKED, WAITING)]);
  const draft = { ...QUESTION.draft, egress: { place: { name: "Aspen" }, mode: "drive" } };
  await threads(page, [{ run: RUN, state: "waiting", asking: [{ ...QUESTION, draft }] }]);
  await page.goto(`/#/runs/${RUN}`);
  await expect(page.getByRole("checkbox", { name: "Come back the same way, to the start" })).not.toBeChecked();
  await expect(page.getByRole("radio", { name: /Where you go afterwards Aspen/ })).toBeVisible();
});

// The tiny extract scripts/get-basemap.sh --test-fixture cut, served by
// byte ranges as the api serves the real one.
const FIXTURE = readFileSync(new URL("./fixtures/basemap.pmtiles", import.meta.url));

async function withBasemap(page: Page): Promise<number[]> {
  const asked: number[] = [];
  await page.route("**/tiles/basemap.pmtiles", (route) => {
    const range = /^bytes=(\d+)-(\d*)$/.exec(route.request().headers()["range"] ?? "");
    if (range === null) return route.fulfill({ status: 200, body: FIXTURE });
    const first = Number(range[1]);
    const last = Math.min(range[2] ? Number(range[2]) : FIXTURE.length - 1, FIXTURE.length - 1);
    asked.push(first);
    return route.fulfill({
      status: 206,
      headers: { "Content-Range": `bytes ${first}-${last}/${FIXTURE.length}`, "Accept-Ranges": "bytes" },
      body: FIXTURE.subarray(first, last + 1),
    });
  });
  return asked;
}

for (const theme of THEMES) {
  test(`the map draws the basemap by byte ranges, ${theme}`, async ({ page }) => {
    const errors = watchErrors(page);
    await page.emulateMedia({ colorScheme: theme });
    await page.addInitScript(
      ([run, token]) => localStorage.setItem("gonogo.runs", JSON.stringify({ [run as string]: token })),
      [RUN, TOKEN],
    );
    // Routes added later win, so this replaces the 404 withRun would give.
    const asked = await withBasemap(page);
    await events(page, [stream(ASKED, WAITING)]);
    const question = { ...QUESTION, draft: { ...QUESTION.draft, destination: [{ name: "Turquoise Lake" }] } };
    await threads(page, [{ run: RUN, state: "waiting", asking: [question] }]);
    await page.goto(`/#/runs/${RUN}`);
    await typeAt(page, "destination", "39.2550, -106.2900");
    // The header, the root directory, then tiles: more than the probe.
    await expect.poll(() => asked.length, { timeout: 10000 }).toBeGreaterThan(2);
    await expect(page.getByText(/base map is not available/)).toHaveCount(0);
    // The destination's mark is drawn over the basemap.
    await expect(page.locator("[data-drawn]")).toHaveAttribute("data-drawn", "1");
    await expect(page.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
    const scan = await new AxeBuilder({ page }).withTags(TAGS).analyze();
    expect(scan.violations).toEqual([]);
    expect(errors).toEqual([]);
  });
}

test("the emergency guidance is on every page, with the numbers for an unknown place", async ({ page }) => {
  await page.goto("/#/accessibility");
  const guidance = page.getByRole("region", { name: "In an emergency" });
  await expect(guidance.getByRole("link", { name: "112" })).toHaveAttribute("href", "tel:112");
  await expect(guidance.getByRole("link", { name: "911" })).toHaveAttribute("href", "tel:911");
});

test("the briefing's map draws every layer it holds, with a key in words", async ({ page }) => {
  const errors = watchErrors(page);
  const briefing = example("assessed-proceed") as {
    envelope: object;
    findings: unknown[];
    routes: { ingress: unknown[]; egress: unknown[] };
    emergency_plan: { facilities: unknown[]; communications: { gaps: unknown[] } };
  };
  await briefed(page, "assessed-proceed", "No reason found not to go", { kind: "assessed" });
  // The three parts of the area assessed, the gaps, the findings, the
  // routes, the destination and start, and the emergency points.
  const expected =
    3 +
    briefing.emergency_plan.communications.gaps.length +
    briefing.findings.length +
    briefing.routes.ingress.length +
    briefing.routes.egress.length +
    2 +
    briefing.emergency_plan.facilities.length;
  await expect(page.locator("[data-drawn]")).toHaveAttribute("data-drawn", String(expected));
  const key = page.getByRole("list", { name: "Key" });
  await expect(key).toContainText("Area assessed");
  await expect(key).toContainText("Alternate way in or out");
  await expect(key).toContainText("Emergency point");
  expect(errors.filter((text) => !text.includes("404"))).toEqual([]);
});

test("a briefing's home cloud that cannot be reached is named, and the run is not moved", async ({ page }) => {
  await withRun(page);
  await page.route(`**/runs/${RUN}/events`, (route) => route.abort("failed"));
  await page.goto(`/#/runs/${RUN}`);
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("The service on this machine, where this briefing is kept, could not be reached.");
  await expect(alert.getByRole("link", { name: "start a new briefing" })).toHaveAttribute("href", "#/");
});

test("before the first request, the app says how long the service keeps a plan", async ({ page }) => {
  await page.goto("/#/");
  await expect(page.getByText(/keeps your plan and its briefing for 7 days after you ask, then deletes them/)).toBeVisible();
});

test("a briefing says when the service deletes it, and saves a copy that opens from Saved", async ({ page }) => {
  await briefed(page, "assessed-proceed", "No reason found not to go", { kind: "assessed" });
  const keeping = page.getByRole("region", { name: "Keeping this briefing" });
  // The run's id was made on 1 February 2026, so the service deletes it a week later.
  await expect(keeping).toContainText("for 7 days, then deletes them, on Sunday, February 8, 2026");
  await keeping.getByRole("button", { name: "Save on this device" }).click();
  await expect(keeping.getByRole("status")).toHaveText("Saved on this device.");
  await keeping.getByRole("link", { name: "Saved briefings" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Saved briefings" })).toBeFocused();
  await page.getByRole("link", { name: /No reason found not to go/ }).click();
  await expect(page.getByRole("heading", { level: 2, name: "No reason found not to go" })).toBeVisible();
  await page.getByRole("button", { name: "Delete from this device" }).click();
  await expect(page.getByText("No briefings are saved on this device.")).toBeVisible();
});

test("a device that holds the most saved briefings asks which to drop, and drops only that one", async ({ page }) => {
  const full = Array.from({ length: 20 }, (_, index) => ({
    run: savedRun(100 + index),
    saved: `2026-12-${String(10 + (index % 5)).padStart(2, "0")}T09:00:00Z`,
    briefing: example("assessed-do-not-proceed"),
  }));
  await seed(page, full);
  await briefed(page, "assessed-proceed", "No reason found not to go", { kind: "assessed" });
  await page.getByRole("button", { name: "Save on this device" }).click();
  const choice = page.getByRole("group", { name: /holds 20 saved briefings/ });
  await expect(choice.getByRole("radio")).toHaveCount(20);
  await expect(page.getByRole("button", { name: "Delete it and save this one" })).toBeDisabled();
  await choice.getByRole("radio").first().check();
  await page.getByRole("button", { name: "Delete it and save this one" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Saved on this device." })).toBeVisible();
  await page.goto("/#/saved");
  await expect(page.locator(".saved li")).toHaveCount(20);
  await expect(page.getByRole("link", { name: /No reason found not to go/ })).toHaveCount(1);
});

test("a briefing deleted from the service is gone from it, and its token is forgotten", async ({ page }) => {
  let deleted = "";
  await page.route(`**/runs/${RUN}`, (route) => {
    if (route.request().method() !== "DELETE") return route.fallback();
    deleted = route.request().headers()["authorization"] ?? "";
    return route.fulfill({ status: 204 });
  });
  await briefed(page, "assessed-proceed", "No reason found not to go", { kind: "assessed" });
  await page.getByRole("button", { name: "Delete from the service now" }).click();
  await expect(page.getByText("This cannot be undone.")).toBeVisible();
  await page.getByRole("button", { name: "Delete them now" }).click();
  await expect(page.getByText("You deleted this briefing and your plan from the service.")).toBeVisible();
  // Its pack went with it.
  await expect(page.getByRole("region", { name: "Taking it with you" })).toHaveCount(0);
  expect(deleted).toBe(`Bearer ${TOKEN}`);
  const runs = await page.evaluate(() => localStorage.getItem("gonogo.runs"));
  expect(JSON.parse(runs ?? "{}")).toEqual({});
});

test("a pack is made, its size is said, and it is downloaded with the token", async ({ page }) => {
  const errors = watchErrors(page);
  await packs(page, [{ state: "none" }, { state: "building" }, PACK]);
  let asked = "";
  await page.route(`**/runs/${RUN}/pack.zip`, (route) => {
    asked = route.request().headers()["authorization"] ?? "";
    return route.fulfill({ contentType: "application/zip", body: "PK-a-pack" });
  });
  await briefed(page, "assessed-proceed", "No reason found not to go", { kind: "assessed" });
  const section = page.getByRole("region", { name: "Taking it with you" });
  const make = section.getByRole("button", { name: "Make the download pack" });
  await make.focus();
  await page.keyboard.press("Enter");
  const download = section.getByRole("button", { name: "Download the pack (3.2 MB)" });
  await expect(download).toBeVisible();
  // The keyboard is where it was, and nothing was downloaded yet.
  await expect(download).toBeFocused();
  expect(asked).toBe("");
  await expect(section).toContainText("Not in the pack.");
  await expect(section.getByRole("link", { name: "Wildfire perimeter history" })).toBeVisible();

  const saving = page.waitForEvent("download");
  await page.keyboard.press("Enter");
  const saved = await saving;
  expect(saved.suggestedFilename()).toBe(PACK.name);
  expect(readFileSync(await saved.path(), "utf8")).toBe("PK-a-pack");
  expect(asked).toBe(`Bearer ${TOKEN}`);
  await expect(section.getByRole("status")).toHaveText("The pack was handed to your browser to save.");
  expect(errors.filter((text) => !text.includes("404"))).toEqual([]);
});

test("a briefing the service no longer has offers the copy saved on this device", async ({ page }) => {
  await withRun(page);
  await seed(page, [{ ...SAVED[0]!, run: RUN }]);
  await page.route(`**/runs/${RUN}/events`, (route) => route.fulfill({ status: 404, json: { detail: "not found" } }));
  await page.goto(`/#/runs/${RUN}`);
  await expect(page.getByText(/could not be found/)).toBeVisible();
  await page.getByRole("link", { name: "open the saved copy" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "No reason found not to go" })).toBeVisible();
});

test("a place for messages is in the page before it has one", async ({ page }) => {
  for (const address of ["/#/", "/#/saved", "/#/open"]) {
    await page.goto(address);
    await expect(page.getByRole("status").first()).toBeAttached();
    expect(await page.getByRole("status").first().evaluate((each) => getComputedStyle(each).display), address).not.toBe("none");
  }
});

test("an opened pack shows its briefing and its own map, names what it leaves out, and asks the service nothing", async ({
  page,
  browserName,
}) => {
  const errors = watchErrors(page);
  const asked: string[] = [];
  page.on("request", (request) => {
    if (/^\/(runs|threads|tiles)(\/|$)/.test(new URL(request.url()).pathname)) asked.push(request.url());
  });
  await page.goto("/#/open");
  await openPack(page);
  await expect(page.getByRole("status").first()).toHaveText("The pack is open. It is out of date: get a new briefing before you go.");
  // First the list of what is missing, then the verdict that still counts it.
  const left = page.getByRole("region", { name: "Not in this pack" });
  await expect(left.getByRole("link", { name: "Wildfire perimeter history" })).toBeVisible();
  await expect(left).toContainText("1 finding");
  await expect(page.getByText("No summary is in this pack")).toBeVisible();
  // The example is from July 2026, so it says it is out of date.
  await expect(page.getByText("Out of date.")).toBeVisible();
  await expect(page.getByText(/no base map/)).toHaveCount(0);
  await expect(page.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
  expect(asked).toEqual([]);
  expect(errors).toEqual([]);

  // Another file takes its place, and a bad one leaves nothing of the first.
  await page.getByLabel("Download pack").setInputFiles({ name: "x.zip", mimeType: "application/zip", buffer: Buffer.from("x") });
  // It takes the focus, so that a screen reader says it as the file window
  // closes, and the next press goes back to the button.
  await expect(page.locator("#pack-problem")).toContainText("not a gonogo download pack");
  await expect(page.locator("#pack-problem")).toBeFocused();
  await page.keyboard.press(browserName === "webkit" ? "Alt+Tab" : "Tab");
  await expect(page.getByLabel("Download pack")).toBeFocused();
  await expect(page.locator(".briefing")).toHaveCount(0);
});

test("the app can be installed", async ({ page, browserName }) => {
  await page.goto("/#/");
  const address = await page.locator('link[rel="manifest"]').getAttribute("href");
  const manifest = (await (await page.request.get(address ?? "")).json()) as {
    start_url: string;
    icons: { src: string; sizes: string }[];
  };
  expect(manifest.start_url).toBe("/");
  const icons = [...manifest.icons.map((each) => each.src), "/icons/apple-touch-icon.png"];
  for (const icon of icons) expect((await page.request.get(icon)).headers()["content-type"]).toBe("image/png");
  if (browserName !== "chromium") return;
  const devtools = await page.context().newCDPSession(page);
  const { installabilityErrors } = await devtools.send("Page.getInstallabilityErrors");
  // Playwright's pages are private ones, where nothing can be installed.
  expect(installabilityErrors.map((each) => each.errorId).filter((id) => id !== "in-incognito")).toEqual([]);
});

test.describe("with the service worker", () => {
  test.use({ serviceWorkers: "allow" });

  test("the app and a saved briefing open with no connection", async ({ page, context, browserName }) => {
    // WebKit in Playwright cannot take a context offline with a service worker.
    test.skip(browserName !== "chromium", "offline is tested in Chromium");
    await seed(page, SAVED);
    await page.goto("/#/saved");
    await page.evaluate(async () => {
      await navigator.serviceWorker.ready;
    });
    // The worker controls the page once it is reloaded.
    await page.reload();
    await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null)).toBe(true);
    await context.setOffline(true);
    await page.goto(`/#/saved/${savedRun(2)}`);
    await page.reload();
    await expect(page.getByRole("heading", { level: 2, name: "Not recommended" })).toBeVisible();
    await expect(page.getByRole("region", { name: "In an emergency" })).toBeVisible();
    await context.setOffline(false);
  });

  test("a pack opens with no connection, with its briefing and its map", async ({ page, context, browserName }) => {
    test.skip(browserName !== "chromium", "offline is tested in Chromium");
    const errors = watchErrors(page);
    await page.goto("/#/");
    await page.evaluate(async () => {
      await navigator.serviceWorker.ready;
    });
    await page.reload();
    await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null)).toBe(true);
    await context.setOffline(true);
    // Started with no connection, as the installed app would be.
    await page.reload();
    await page.getByRole("link", { name: "Open a pack" }).click();
    await openPack(page);
    await expect(page.getByRole("region", { name: "Not in this pack" })).toBeVisible();
    await expect(page.getByText(/no base map/)).toHaveCount(0);
    await expect(page.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
    expect(errors).toEqual([]);
    await context.setOffline(false);
  });
});
