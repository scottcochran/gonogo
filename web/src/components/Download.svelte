<!--
  Download: the briefing's download pack (ADR 0037). Two steps, because the
  size is said before anything is downloaded: the service makes the pack when
  it is asked to, and then the pack is fetched. It names each source whose
  results the pack leaves out, and says why a pack was refused and when to
  try again.

  One button does both steps, so the keyboard stays where it was while the
  pack is made. It is marked as busy and not disabled, which would drop the
  focus.
-->
<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import { Refused, tokenFor, Unreachable, type Api, type PackStatus } from "../lib/api";
  import { save as saveFile, size } from "../lib/pack";
  import { session } from "../lib/session";

  let {
    run,
    api,
    every = 1000,
    save = saveFile,
  }: { run: string; api: Api; every?: number; save?: (file: Blob, name: string) => void } = $props();

  const NOTHING: PackStatus = { run: "", state: "none" };
  let pack: PackStatus = $state(NOTHING);
  let fetching = $state(false);
  let said = $state("");
  let problem = $state("");
  let stopped = false;

  const token = $derived(tokenFor(localStorage, run));
  const busy = $derived(pack.state === "building" || fetching);
  const button = $derived.by(() => {
    if (fetching) return "Downloading";
    if (pack.state === "building") return "Making the pack";
    if (pack.state === "ready") return `Download the pack (${size(pack.bytes ?? 0)})`;
    return "Make the download pack";
  });

  // Why a call failed, in words. The pack is asked for again by the button.
  function failed(error: unknown): string {
    if (error instanceof Unreachable) return "The service could not be reached. Check your connection and try again.";
    if (error instanceof Refused && error.status === 404) return "The service no longer has this briefing, so it cannot make a pack.";
    return "The service did not give the pack. Try again in a few minutes.";
  }

  // Asks until the pack is made, refused or failed.
  async function wait(held: string): Promise<void> {
    while (!stopped && pack.state === "building") {
      await new Promise((resolve) => setTimeout(resolve, every));
      if (stopped) return;
      pack = await api.pack(run, held);
    }
    if (pack.state === "ready") said = `The pack is ready: ${size(pack.bytes ?? 0)}.`;
    if (pack.state === "refused") said = "The service did not make the pack.";
    if (pack.state === "failed") {
      said = "";
      problem = "The pack could not be made. Try again in a few minutes.";
    }
  }

  async function make(held: string): Promise<void> {
    pack = { run, state: "building" };
    said = "Making the pack.";
    try {
      pack = await api.askForPack(run, held, session(localStorage));
      await wait(held);
    } catch (error) {
      pack = NOTHING;
      said = "";
      problem = failed(error);
    }
  }

  async function download(held: string): Promise<void> {
    fetching = true;
    said = "Downloading the pack.";
    try {
      save(await api.packFile(run, held), pack.name ?? "gonogo.zip");
      said = "The pack was handed to your browser to save.";
    } catch (error) {
      said = "";
      problem = failed(error);
      // The service may have lost the pack and still hold the briefing.
      if (error instanceof Refused) pack = NOTHING;
    }
    fetching = false;
  }

  function press(): void {
    if (busy || token === undefined) return;
    problem = "";
    void (pack.state === "ready" ? download(token) : make(token));
  }

  // A pack made before this page was opened is offered at once. A service
  // that does not say is asked again by the button.
  onMount(async () => {
    if (token === undefined) return;
    try {
      const found = await api.pack(run, token);
      if (pack.state !== "none" || stopped) return;
      if (found.state === "building" || found.state === "ready") pack = found;
      if (found.state === "building") await wait(token);
    } catch {
      return;
    }
  });

  onDestroy(() => (stopped = true));

  function when(retry: string): string {
    return new Date(retry).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  }
</script>

{#if token !== undefined}
  <section class="download" aria-labelledby="download-heading">
    <h2 id="download-heading">Taking it with you</h2>
    <p>
      The download pack is one zip file that needs no connection: the briefing as a PDF, with the emergency plan on a page
      to print and carry, the routes for a GPS device, and a map of the area. <a href="#/open">Open a pack</a> reads it
      here with no connection. It holds your plan, so keep it somewhere private.
    </p>

    {#if pack.state === "refused"}
      <ul class="refusals">
        {#each pack.refusals ?? [] as refusal (refusal.rule)}
          <li>
            {refusal.text}
            {#if refusal.retry_at}You can try again after {when(refusal.retry_at)}.{/if}
          </li>
        {:else}
          <li>The service did not make the pack. Try again later.</li>
        {/each}
      </ul>
    {/if}

    {#if pack.state === "ready"}
      {#if pack.map === false}
        <p>This pack has no map to zoom, because the service has no base map of this area. The PDF has a drawing of the plan.</p>
      {/if}
      {#if pack.left?.length}
        <p>
          <strong>Not in the pack.</strong> These sources do not allow their results to be passed on, so the pack leaves
          them out, and the summary with them. Check each yourself before you go.
        </p>
        <ul class="left">
          {#each pack.left as source (source.name)}
            <li><a href={source.link}>{source.name}</a></li>
          {/each}
        </ul>
      {/if}
    {/if}

    <button type="button" aria-disabled={busy} onclick={press}>{button}</button>

    <div role="status" aria-live="polite" class="status">
      {#if said}<p>{said}</p>{/if}
    </div>
    {#if problem}
      <p class="error" role="alert">{problem}</p>
    {/if}
  </section>
{/if}

<style>
  .download {
    margin-top: var(--space-6);
    padding-top: var(--space-4);
    border-top: var(--border-width) solid var(--color-border);
  }

  .status:empty {
    display: none;
  }
</style>
