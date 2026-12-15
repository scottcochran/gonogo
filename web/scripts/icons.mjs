// icons.mjs: draws the icons of the installed app from public/favicon.svg
// (ADR 0032). Phones want pictures at fixed sizes: 192 and 512 pixels, one
// with room around the mark for a system that cuts icons to its own shape,
// and 180 for an iPhone's home screen. Run by hand when the mark changes; it
// uses the Chromium the interface checks install.
//
// Usage: node scripts/icons.mjs
import { mkdirSync, readFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const output = new URL("../public/icons/", import.meta.url).pathname;
const mark = readFileSync(new URL("../public/favicon.svg", import.meta.url), "utf8");
// With no rounded corners the colour reaches every edge, so a system that
// rounds or cuts the icon leaves no gap.
const full = mark.replace('rx="6"', 'rx="0"');
if (full === mark) throw new Error("public/favicon.svg no longer has the corners this script squares");
// What a system may cut away lies outside the middle four fifths.
const roomy = full.replace('viewBox="0 0 32 32"', 'viewBox="-4 -4 40 40"').replace("<rect ", '<rect x="-4" y="-4" ');

mkdirSync(output, { recursive: true });
const browser = await chromium.launch();
for (const [name, size, svg] of [
  ["icon-192.png", 192, mark],
  ["icon-512.png", 512, mark],
  ["icon-maskable-512.png", 512, roomy.replace('width="32" height="32"', 'width="40" height="40"')],
  ["apple-touch-icon.png", 180, full],
]) {
  const page = await browser.newPage({ viewport: { width: size, height: size } });
  await page.setContent(`<style>body{margin:0}svg{display:block;width:100vw;height:100vh}</style>${svg}`);
  await page.screenshot({ path: `${output}${name}`, omitBackground: true });
  await page.close();
}
await browser.close();
