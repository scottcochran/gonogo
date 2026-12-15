<!--
  Saved: the briefings saved on this device (ADR 0032). The list names each
  by place and verdict, with when it was saved; one opens from here with no
  connection, as the service gave it. A saved briefing is not updated: it
  says when it was saved, and the briefing marks itself out of date when its
  time has passed. Deleting from the device leaves the service's copy as it
  is.
-->
<script lang="ts">
  import { day } from "../lib/retention";
  import { label, Shelf, type Saved } from "../lib/saved";
  import { href } from "../lib/routes";

  const briefed = () => import("../components/Briefing.svelte");

  let { run, shelf = new Shelf() }: { run?: string | undefined; shelf?: Shelf } = $props();

  type Phase = "loading" | "ready" | "unavailable";
  let phase: Phase = $state("loading");
  let held: Saved[] = $state([]);
  let one: Saved | undefined = $state();
  let said = $state("");

  async function load(): Promise<void> {
    try {
      if (run === undefined) held = await shelf.list();
      else one = await shelf.get(run);
      phase = "ready";
    } catch {
      phase = "unavailable";
    }
  }

  async function remove(entry: Saved): Promise<void> {
    await shelf.remove(entry.run);
    said = `Deleted ${label(entry.briefing)} from this device.`;
    if (run === undefined) {
      held = held.filter((each) => each.run !== entry.run);
      document.querySelector<HTMLElement>("main h1")?.focus();
    } else {
      location.hash = "#/saved";
    }
  }

  $effect(() => {
    void load();
  });
</script>

<h1 tabindex="-1">{run === undefined ? "Saved briefings" : "Saved briefing"}</h1>

<div role="status" aria-live="polite" class="status">
  {#if said}<p>{said}</p>{/if}
</div>

{#if phase === "unavailable"}
  <p>This browser does not let the app keep briefings on this device.</p>
{:else if phase === "ready" && run === undefined}
  {#if held.length === 0}
    <p>
      No briefings are saved on this device. When you have a briefing, choose "Save on this device" under it to read it
      here with no connection.
    </p>
  {:else}
    <p>
      These briefings are kept on this device only. They are not updated: get a new briefing before you go. Deleting one
      here leaves the service's copy as it is.
    </p>
    <ul class="saved">
      {#each held as each (each.run)}
        <li>
          <a href={`#/saved/${each.run}`}>{label(each.briefing)}</a>
          <span class="when">Saved {day(new Date(each.saved))}</span>
          <button type="button" class="secondary" onclick={() => void remove(each)}
            >Delete<span class="visually-hidden"> {label(each.briefing)}</span> from this device</button
          >
        </li>
      {/each}
    </ul>
  {/if}
{:else if phase === "ready" && one === undefined}
  <p>This briefing is not saved on this device. <a href="#/saved">See the saved briefings</a>.</p>
{:else if phase === "ready" && one !== undefined}
  {@const entry = one}
  <p class="note">
    Saved on this device on {day(new Date(entry.saved))}. This copy is not updated.
    <a href={href({ screen: "run", run: entry.run })}>Open it from the service</a> while the service still keeps it.
  </p>
  {#await briefed()}
    <p>Loading the briefing.</p>
  {:then { default: Briefing }}
    <Briefing briefing={entry.briefing} ended={entry.ended} />
  {:catch}
    <p class="error" role="alert">The briefing could not be shown. Reload the page.</p>
  {/await}
  <button type="button" class="secondary" onclick={() => void remove(entry)}>Delete from this device</button>
{/if}

<style>
  .saved {
    list-style: none;
    padding: 0;
    margin: 0;
  }

  .saved li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1) var(--space-4);
    padding: var(--space-3) 0;
    border-bottom: var(--border-width) solid var(--color-border);
  }

  .saved a {
    flex: 1 1 16rem;
    font-weight: 600;
  }

  .when,
  .note {
    color: var(--color-text-muted);
  }

  .status:empty {
    display: none;
  }
</style>
