// playwright.config.ts: the interface checks of ADR 0038. Every screen is
// scanned in Chromium and WebKit, the engines of most phones, against the
// built app served with the api's headers. The api is answered in each test
// by page.route, which a service worker would step around, so service
// workers are blocked except where a test allows them.
import { defineConfig, devices } from "@playwright/test";

const port = 4173;

export default defineConfig({
  testDir: "tests",
  fullyParallel: true,
  forbidOnly: true,
  retries: 0,
  reporter: [["list"]],
  outputDir: process.env.PLAYWRIGHT_OUTPUT ?? "test-results",
  use: { baseURL: `http://127.0.0.1:${port}`, serviceWorkers: "block" },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "webkit", use: { ...devices["Desktop Safari"] } },
  ],
  webServer: {
    command: `npx vite preview --host 127.0.0.1 --port ${port} --strictPort`,
    url: `http://127.0.0.1:${port}`,
    reuseExistingServer: false,
  },
});
