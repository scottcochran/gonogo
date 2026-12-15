<!--
  Keeping: how long the service keeps this briefing, and the two things the
  user can do about it (ADR 0032, 0039, 0046). The service deletes the plan
  and briefing a fixed number of days after the run started; the date is
  read from the run's id. The user can delete them sooner, or save the
  briefing on this device, where it opens with no connection. Deleting asks
  once more, because it cannot be undone. Saving past the limit asks which
  saved briefing to drop, and drops nothing until the user says.
-->
<script lang="ts">
  import { forget, tokenFor, type Api, type Ended } from "../lib/api";
  import type { Briefing } from "../lib/briefing";
  import { retentionDays } from "../lib/policy";
  import { day, deletedAt } from "../lib/retention";
  import { Full, LIMIT, label, Shelf, type Saved } from "../lib/saved";

  let {
    run,
    briefing,
    ended,
    api,
    shelf = new Shelf(),
    days = retentionDays,
    ondeleted = () => undefined,
  }: {
    run: string;
    briefing: Briefing;
    ended?: Ended | undefined;
    api?: Api | undefined;
    shelf?: Shelf;
    days?: number;
    ondeleted?: () => void;
  } = $props();

  type Service = "kept" | "asking" | "deleting" | "deleted";
  type Device = "checking" | "unsaved" | "saving" | "saved" | "full" | "unavailable";
  let service: Service = $state("kept");
  let device: Device = $state("checking");
  let held: Saved[] = $state([]);
  let dropping = $state("");
  let said = $state("");
  let problem = $state("");

  const until = $derived(deletedAt(run, days));

  $effect(() => {
    shelf.get(run).then(
      (found) => (device = found === undefined ? "unsaved" : "saved"),
      () => (device = "unavailable"),
    );
  });

  async function save(drop?: string): Promise<void> {
    problem = "";
    device = "saving";
    try {
      await shelf.save({ run, saved: new Date().toISOString(), briefing: $state.snapshot(briefing) as Briefing, ended: $state.snapshot(ended) as Ended | undefined }, drop);
      device = "saved";
      held = [];
      said = "Saved on this device.";
    } catch (error) {
      if (error instanceof Full) {
        held = error.held;
        dropping = "";
        device = "full";
      } else {
        device = "unavailable";
      }
    }
  }

  async function remove(): Promise<void> {
    const token = tokenFor(localStorage, run);
    if (api === undefined || token === undefined) return;
    problem = "";
    service = "deleting";
    try {
      await api.delete(run, token);
    } catch {
      service = "kept";
      problem = "The service could not delete the briefing. Check your connection and try again.";
      return;
    }
    forget(localStorage, run);
    service = "deleted";
    said = "Deleted from the service.";
    ondeleted();
  }
</script>

<section class="keeping" aria-labelledby="keeping-heading">
  <h2 id="keeping-heading">Keeping this briefing</h2>

  {#if service === "deleted"}
    <p>
      You deleted this briefing and your plan from the service.
      {#if device === "saved"}
        The copy saved on this device stays until you delete it.
      {:else}
        It stays on this page until you leave it.
      {/if}
    </p>
  {:else}
    <p>
      The service keeps this briefing and your plan for {days} days, then deletes them{#if until !== undefined}, on
        {day(until)}{/if}. You can delete them sooner.
    </p>
    {#if service === "asking" || service === "deleting"}
      <p id="delete-warning"><strong>Delete this briefing and your plan from the service?</strong> This cannot be undone.</p>
      <div class="actions">
        <button type="button" aria-describedby="delete-warning" disabled={service === "deleting"} onclick={() => void remove()}>
          {service === "deleting" ? "Deleting" : "Delete them now"}
        </button>
        <button type="button" class="secondary" disabled={service === "deleting"} onclick={() => (service = "kept")}>Keep them</button>
      </div>
    {:else if api !== undefined && tokenFor(localStorage, run) !== undefined}
      <button type="button" class="secondary" onclick={() => (service = "asking")}>Delete from the service now</button>
    {/if}
  {/if}

  {#if device === "saved"}
    <p>A copy is saved on this device. Open it any time from <a href="#/saved">Saved briefings</a>, with no connection.</p>
  {:else if device === "unsaved" || device === "saving"}
    <p>Save a copy on this device to read it with no connection, and after the service has deleted its own.</p>
    <button type="button" disabled={device === "saving"} onclick={() => void save()}>
      {device === "saving" ? "Saving" : "Save on this device"}
    </button>
  {:else if device === "full"}
    <form
      onsubmit={(event) => {
        event.preventDefault();
        if (dropping !== "") void save(dropping);
      }}
    >
      <fieldset>
        <legend>This device holds {LIMIT} saved briefings, which is as many as it keeps. Choose one to delete to make room.</legend>
        {#each held as each (each.run)}
          <label class="choice">
            <input type="radio" name="dropping" value={each.run} bind:group={dropping} />
            {label(each.briefing)}, saved {day(new Date(each.saved))}
          </label>
        {/each}
      </fieldset>
      <div class="actions">
        <button type="submit" disabled={dropping === ""}>Delete it and save this one</button>
        <button type="button" class="secondary" onclick={() => (device = "unsaved")}>Cancel</button>
      </div>
    </form>
  {:else if device === "unavailable"}
    <p>This browser does not let the app save briefings on this device.</p>
  {/if}

  <div role="status" aria-live="polite" class="status">
    {#if said}<p>{said}</p>{/if}
  </div>
  {#if problem}
    <p class="error" role="alert">{problem}</p>
  {/if}
</section>

<style>
  .keeping {
    margin-top: var(--space-6);
    padding-top: var(--space-4);
    border-top: var(--border-width) solid var(--color-border);
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-3);
  }

  fieldset {
    margin: 0 0 var(--space-3);
    padding: 0;
    border: 0;
  }

  legend {
    margin-bottom: var(--space-2);
  }

  .choice {
    display: flex;
    gap: var(--space-2);
    align-items: center;
    min-height: var(--target-size);
    font-weight: normal;
  }

  .status:empty {
    display: none;
  }
</style>
