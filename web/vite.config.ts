/// <reference types="vitest/config" />
// vite.config.ts: builds the web app into dist/, which the api serves
// (ADR 0032). The preview server sends the same headers as the api, read from
// headers.json, so the browser checks run under the policy users get. The
// development server passes the api's paths to python -m agents serve, at
// GONOGO_API or http://127.0.0.1:8000, so the app works while it is edited.
//
// The service worker (vite-plugin-pwa) precaches the app, its map fonts and
// sprites, so the app and its saved briefings open with no connection (ADR
// 0032). It answers navigations with the app, but never the api's paths, and
// caches nothing the api sends: a briefing is kept on the device only when
// the user saves it. Installing the app waits for opening a pack (ADR 0037),
// so there is no manifest yet.
import { readFileSync } from "node:fs";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

const api = process.env.GONOGO_API ?? "http://127.0.0.1:8000";
const API_PATHS = ["/runs", "/threads", "/tiles"];
const headers = JSON.parse(readFileSync(new URL("./headers.json", import.meta.url), "utf8")) as Record<string, string>;

export default defineConfig({
  plugins: [
    svelte(),
    VitePWA({
      strategies: "generateSW",
      injectRegister: false,
      manifest: false,
      workbox: {
        mode: "production",
        inlineWorkboxRuntime: true,
        globPatterns: ["**/*.{html,js,css,svg,png,json,pbf}"],
        navigateFallback: "index.html",
        navigateFallbackDenylist: API_PATHS.map((path) => new RegExp(`^${path}(/|$)`)),
        cleanupOutdatedCaches: true,
        clientsClaim: true,
        skipWaiting: true,
      },
    }),
  ],
  build: {
    target: "es2022",
    // No inline assets: the Content-Security-Policy allows only files from
    // this origin.
    assetsInlineLimit: 0,
    // The map (MapLibre) is one chunk of about 1.2 MB, loaded only when a
    // run asks the user to mark the plan. Anything larger is a surprise.
    chunkSizeWarningLimit: 1300,
    modulePreload: { polyfill: false },
  },
  // MapLibre's worker is a module.
  worker: { format: "es" },
  server: {
    proxy: Object.fromEntries(API_PATHS.map((path) => [path, { target: api }])),
  },
  preview: { headers },
  resolve: process.env.VITEST ? { conditions: ["browser"] } : {},
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.ts"],
  },
});
