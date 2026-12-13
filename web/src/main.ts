// main.ts: starts the web app (ADR 0032).
import { mount } from "svelte";
import App from "./App.svelte";
import "./lib/tokens.css";
import "./lib/base.css";

const target = document.getElementById("app");
if (target === null) throw new Error("no #app element");

export default mount(App, { target });
