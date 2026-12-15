<!--
  App: the frame every screen shares (ADR 0032, 0038). A link to skip to the
  content, the header with the theme choice, the screen the address names,
  and the fixed emergency guidance at the foot of every page. When the
  screen changes, focus moves to its heading and the page title changes, so
  a screen reader says where the user is.
-->
<script lang="ts">
  import { tick } from "svelte";
  import EmergencyGuidance from "./components/EmergencyGuidance.svelte";
  import ThemeChoice from "./components/ThemeChoice.svelte";
  import { route, type Route } from "./lib/routes";
  import Accessibility from "./screens/Accessibility.svelte";
  import Ask from "./screens/Ask.svelte";
  import Missing from "./screens/Missing.svelte";
  import Open from "./screens/Open.svelte";
  import Run from "./screens/Run.svelte";
  import Saved from "./screens/Saved.svelte";

  const titles: Record<Route["screen"], string> = {
    ask: "Check a plan",
    run: "Your briefing",
    saved: "Saved briefings",
    open: "Open a pack",
    accessibility: "Accessibility",
    missing: "Page not found",
  };

  let current: Route = $state(route(location.hash));
  let moved = false;

  function follow(): void {
    current = route(location.hash);
    moved = true;
  }

  // The address names the screen, so the skip link moves focus without
  // changing it.
  function skip(event: MouseEvent): void {
    event.preventDefault();
    document.getElementById("main")?.focus();
  }

  $effect(() => {
    document.title = `${titles[current.screen]} - gonogo`;
    if (moved) {
      void tick().then(() => document.querySelector<HTMLElement>("main h1")?.focus());
    }
  });
</script>

<svelte:window onhashchange={follow} />

<a class="skip" href="#main" onclick={skip}>Skip to the content</a>

<header class="top">
  <div class="bar">
    <a class="name" href="#/">gonogo</a>
    <nav aria-label="Main">
      <ul>
        <li><a href="#/" aria-current={current.screen === "ask" ? "page" : undefined}>Check a plan</a></li>
        <li><a href="#/saved" aria-current={current.screen === "saved" ? "page" : undefined}>Saved briefings</a></li>
        <li><a href="#/open" aria-current={current.screen === "open" ? "page" : undefined}>Open a pack</a></li>
        <li>
          <a href="#/accessibility" aria-current={current.screen === "accessibility" ? "page" : undefined}
            >Accessibility</a
          >
        </li>
      </ul>
    </nav>
    <ThemeChoice />
  </div>
</header>

<main id="main" tabindex="-1">
  {#if current.screen === "ask"}
    <Ask />
  {:else if current.screen === "run"}
    {#key current.run}
      <Run run={current.run} />
    {/key}
  {:else if current.screen === "saved"}
    {#key current.run}
      <Saved run={current.run} />
    {/key}
  {:else if current.screen === "open"}
    <Open />
  {:else if current.screen === "accessibility"}
    <Accessibility />
  {:else}
    <Missing />
  {/if}
</main>

<footer class="foot">
  <EmergencyGuidance headingLevel={2} />
  <p class="note">
    This app is a planning aid. It reports what official sources said, and does not predict what will happen.
  </p>
</footer>

<style>
  .skip {
    position: absolute;
    left: var(--space-2);
    top: -10rem;
    padding: var(--space-2) var(--space-3);
    background: var(--color-background);
    border: 2px solid var(--color-accent);
    border-radius: var(--radius);
    z-index: 10;
  }

  .skip:focus {
    top: var(--space-2);
  }

  .top {
    border-bottom: var(--border-width) solid var(--color-border);
    background: var(--color-surface);
  }

  .bar,
  main,
  .foot {
    max-width: 72rem;
    margin: 0 auto;
    padding: 0 var(--space-4);
  }

  .bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-5);
    padding-top: var(--space-2);
    padding-bottom: var(--space-2);
  }

  .name {
    font-size: var(--font-size-large);
    font-weight: 700;
    color: var(--color-text);
    text-decoration: none;
    min-height: var(--target-size);
    display: inline-flex;
    align-items: center;
  }

  nav ul {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-4);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  nav a {
    display: inline-flex;
    align-items: center;
    min-height: var(--target-size);
  }

  nav a[aria-current="page"] {
    font-weight: 700;
    text-decoration-thickness: 3px;
  }

  main {
    padding-bottom: var(--space-6);
  }

  main:focus {
    outline: none;
  }

  .foot {
    padding-top: var(--space-4);
    padding-bottom: var(--space-6);
    border-top: var(--border-width) solid var(--color-border);
  }

  .note {
    margin-top: var(--space-4);
    color: var(--color-text-muted);
    font-size: var(--font-size-small);
  }
</style>
