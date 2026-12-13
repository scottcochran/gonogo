/// <reference types="vitest/config" />
// vite.config.ts: builds the web app into dist/, which the api serves
// (ADR 0032). The preview server sends the same headers as the api, read from
// headers.json, so the browser checks run under the policy users get.
import { readFileSync } from "node:fs";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vite";

const headers = JSON.parse(readFileSync(new URL("./headers.json", import.meta.url), "utf8")) as Record<string, string>;

export default defineConfig({
  plugins: [svelte()],
  build: {
    target: "es2022",
    // No inline assets: the Content-Security-Policy allows only files from
    // this origin.
    assetsInlineLimit: 0,
    modulePreload: { polyfill: false },
  },
  preview: { headers },
  resolve: process.env.VITEST ? { conditions: ["browser"] } : {},
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.ts"],
  },
});
