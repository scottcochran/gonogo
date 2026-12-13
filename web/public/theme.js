// theme.js: applies the theme kept on this device before the first paint
// (ADR 0038). It is a file, not an inline script, because the
// Content-Security-Policy allows no inline script. It must stay in step with
// src/lib/theme.ts.
try {
  var kept = window.localStorage.getItem("gonogo.theme");
  if (kept === "light" || kept === "dark") {
    document.documentElement.dataset.theme = kept;
  }
} catch (e) {
  // Storage can be refused; the system setting then applies.
}
