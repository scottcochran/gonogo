<!--
  Open: a download pack opened from the device (ADR 0037). It needs no
  connection and no service: the zip is read in the browser, nothing in it is
  sent, and nothing is kept, because the file is already the user's copy. It
  shows the briefing with the pack's own map, says first what the pack leaves
  out, and shows nothing of a pack that fails its checks.
-->
<script lang="ts">
  import { tick } from "svelte";
  import { outOfDate, when } from "../lib/briefing";
  import { NotOpened, open, PROBLEM_WORDS, type Opened } from "../lib/opened";

  let wrong: HTMLParagraphElement | undefined = $state();

  const briefed = () => import("../components/Briefing.svelte");

  let opened: (Opened & { name: string }) | undefined = $state.raw();
  let reading = $state(false);
  let said = $state("");
  let problem = $state("");
  // Counts the files chosen, so a slow one does not replace a later one.
  let turn = 0;

  async function choose(event: Event & { currentTarget: HTMLInputElement }): Promise<void> {
    const file = event.currentTarget.files?.[0];
    if (file === undefined) return;
    turn += 1;
    const mine = turn;
    opened = undefined;
    problem = "";
    reading = true;
    said = "Opening the pack.";
    try {
      const found = await open(file);
      if (mine !== turn) return;
      opened = { ...found, name: file.name };
      // Not the verdict: one that is out of date would be heard before its
      // mark is.
      said = outOfDate(found.briefing, new Date())
        ? "The pack is open. It is out of date: get a new briefing before you go."
        : "The pack is open. The briefing is below.";
    } catch (error) {
      if (mine !== turn) return;
      said = "";
      problem = PROBLEM_WORDS[error instanceof NotOpened ? error.problem : "damaged"];
      // The browser's file window is closing, and a screen reader then says
      // the button again, over an alert. What takes the focus is said.
      void tick().then(() => wrong?.focus());
    }
    reading = false;
  }
</script>

<h1 tabindex="-1">Open a pack</h1>

<p>
  Read a download pack from this device, with its map. It works with no connection. The file is read here in your browser:
  nothing in it is sent anywhere, and the app keeps no copy, so choose the file again if you leave this page.
</p>

<div class="field">
  <label for="pack">Download pack</label>
  <p class="hint" id="pack-hint">
    The zip file, whose name starts with gonogo. If your browser unpacked it into a folder, compress the folder again and
    choose that.
  </p>
  {#if problem}
    <p class="error" id="pack-problem" tabindex="-1" bind:this={wrong}>{problem}</p>
  {/if}
  <input
    id="pack"
    type="file"
    accept=".zip,application/zip"
    aria-describedby={problem ? "pack-problem pack-hint" : "pack-hint"}
    aria-invalid={problem ? "true" : undefined}
    aria-busy={reading}
    onchange={(event) => void choose(event)}
  />
</div>

<div role="status" aria-live="polite">
  {#if said}<p>{said}</p>{/if}
</div>

{#if opened !== undefined}
  {@const pack = opened}
  <p class="note">
    From {pack.name}, made {when(pack.briefing.generated, pack.briefing.plan?.window?.time_zone)}. This copy is not
    updated. The app cannot tell whether someone changed a pack after it was made, so rely only on one you downloaded
    yourself or got from someone you trust.
  </p>

  {#if pack.left.length > 0 || pack.unnamed}
    <section class="left" aria-labelledby="left-heading">
      <h2 id="left-heading">Not in this pack</h2>
      <p>
        Some sources do not allow their results to be passed on, so this pack leaves them out, and the summary with them.
        The verdict still counts them. Check each yourself before you go.
      </p>
      {#if pack.left.length > 0}
        <ul>
          {#each pack.left as source, index (index)}
            <li><a href={source.link}>{source.name}</a>: {source.what}</li>
          {/each}
        </ul>
      {/if}
      {#if pack.unnamed}
        <p>The app could not read the whole list of what was left out. See READ-ME.txt in the pack.</p>
      {/if}
    </section>
  {/if}

  {#await briefed()}
    <p>Loading the briefing.</p>
  {:then { default: Briefing }}
    <svelte:boundary>
      <Briefing briefing={pack.briefing} from={pack.map ?? "none"} />
      {#snippet failed()}
        <p class="error" role="alert">{PROBLEM_WORDS["not-a-briefing"]}</p>
      {/snippet}
    </svelte:boundary>
  {:catch}
    <p class="error" role="alert">The briefing could not be shown. Reload the page.</p>
  {/await}
{/if}

<style>
  .field {
    margin: var(--space-4) 0;
  }

  .note {
    color: var(--color-text-muted);
    overflow-wrap: anywhere;
  }

  .left {
    margin: var(--space-4) 0;
    padding: var(--space-3) var(--space-4);
    border: 2px solid var(--color-caution);
    border-radius: var(--radius);
    background: var(--color-caution-surface);
  }

  .left h2 {
    margin-top: 0;
  }
</style>
