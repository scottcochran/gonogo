// main.ts: starts the web app (ADR 0032).
import { mount } from "svelte";
import App from "./App.svelte";
import "./lib/tokens.css";
import "./lib/base.css";

const target = document.getElementById("app");
if (target === null) throw new Error("no #app element");

export default mount(App, { target });

// The service worker keeps the app on the device so it opens with no
// connection (ADR 0032). It is built only for production.
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`).catch(() => undefined);
}
