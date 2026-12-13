// interface.spec.ts: the interface checks of ADR 0038, on the built app with
// the api's headers. Every screen, in both themes, at phone, tablet and
// desktop widths, in Chromium and WebKit: axe-core finds no violation of
// WCAG 2.2 AA, nothing scrolls sideways, and the browser reports no error,
// which is where a Content-Security-Policy violation would show.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const RUN = "local-019c1a2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b";
const TOKEN = "t".repeat(32);
const WIDTHS = [320, 768, 1280] as const;
const THEMES = ["light", "dark"] as const;
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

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
  await page.route(`**/runs/${RUN}`, (route) =>
    route.fulfill({ json: { run: RUN, state: "running", events: 2 } }),
  );
}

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
    name: "run",
    open: async (page) => {
      await withRun(page);
      await page.goto(`/#/runs/${RUN}`);
      await expect(page.getByText("Being prepared.")).toBeVisible();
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

        expect(errors.filter((text) => !text.includes("net::ERR_FAILED") && !text.includes("Load failed"))).toEqual(
          [],
        );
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
  await page.route(`**/runs/${RUN}`, (route) => route.fulfill({ json: { run: RUN, state: "queued", events: 0 } }));
  await page.goto("/#/");
  await page.getByLabel("Your plan").fill("Camping near Leadville");
  await page.getByRole("button", { name: "Get a briefing" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Your briefing" })).toBeFocused();
  await expect(page.getByText("Waiting to start.")).toBeVisible();
});

test("the emergency guidance is on every page, with the numbers for an unknown place", async ({ page }) => {
  await page.goto("/#/accessibility");
  const guidance = page.getByRole("region", { name: "In an emergency" });
  await expect(guidance.getByRole("link", { name: "112" })).toHaveAttribute("href", "tel:112");
  await expect(guidance.getByRole("link", { name: "911" })).toHaveAttribute("href", "tel:911");
});
