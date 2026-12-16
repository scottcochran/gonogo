<!--
  Confirm: the user answers the run's plan question (ADR 0017, 0036, 0044).
  The map stays in view, beside the plan on a wide screen and above it on a
  narrow one, with one button under it that marks the place chosen in the
  itinerary. The itinerary lists the plan in order: the start, the points
  the way passes through, the destination, the way back, then the times.
  Every mark is also written in text, any place can be typed as
  coordinates, and nothing needs a drag (WCAG 2.5.7).
-->
<script lang="ts">
  import MapView, { type Marked, type Routed } from "../components/MapView.svelte";
  import type { Plan, Position } from "../generated/plan";
  import { fromDraft, MODES, PROFILES, toPlan, typed, written, type Form, type Mark, type Question } from "../lib/plan";
  import { deviceZone, knownZone, zones } from "../lib/time";

  let { question, onconfirm }: { question: Question; onconfirm: (plan: Plan) => Promise<void> } = $props();

  // The form starts from the draft the run asked with, and is the user's from then on.
  const draft = (): Form => fromDraft(question.draft, deviceZone());
  let form: Form = $state(draft());
  let problems: string[] = $state([]);
  let sending = $state(false);
  let map: MapView | undefined = $state();
  let summary: HTMLDivElement | undefined = $state();
  let said = $state("");

  type Key = "destination" | "start" | "end";
  const ROLES: Record<Key, string> = { start: "Start", destination: "Destination", end: "Where you go afterwards" };
  let coordinates: Record<Key, string> = $state({ destination: "", start: "", end: "" });
  let wrong: Record<Key, boolean> = $state({ destination: false, start: false, end: false });

  // The places in the order they are marked.
  const order = $derived<Key[]>(form.sameWayBack ? ["start", "destination"] : ["start", "destination", "end"]);
  const MARKING: Record<Key, string> = {
    start: "the start",
    destination: "the destination",
    end: "where you go afterwards",
  };
  let target: Key = $state(form.start.at === undefined || form.destination.at !== undefined ? "start" : "destination");

  const allZones = zones();

  function called(key: Key): string {
    return form[key].name.trim() || ROLES[key].toLowerCase();
  }

  const marks: Marked[] = $derived(
    order.flatMap((key) => {
      const at = form[key].at;
      return at === undefined ? [] : [{ id: key, label: form[key].name.trim() || ROLES[key], at }];
    }),
  );

  function line(points: (Position | undefined)[]): Position[] {
    return points.filter((each): each is Position => each !== undefined);
  }

  const there = $derived(line([form.start.at, ...form.pointsThere, form.destination.at]));
  const back = $derived(
    form.sameWayBack ? [...there].reverse() : line([form.destination.at, ...form.pointsBack, form.end.at]),
  );
  const routes: Routed[] = $derived([
    { id: "there", label: "The way there", coordinates: there },
    ...(form.sameWayBack ? [] : [{ id: "back", label: "The way back", coordinates: back }]),
  ]);

  // The way back appears and goes with the box. The place it adds is the one
  // to mark next, and one no longer shown must not be marked.
  function turned(): void {
    if (form.sameWayBack) {
      if (target === "end") target = "start";
      said = "You come back the same way, to the start.";
    } else {
      if (form.end.at === undefined) target = "end";
      said = "The way back is listed next. Mark where you go afterwards.";
    }
  }

  // After a place is marked, the next place not yet marked is chosen.
  function marked(key: Key, at: Position): void {
    form[key].at = at;
    said = `${ROLES[key]}, ${called(key)}, marked at ${written(at)}.`;
    const next = order.find((each) => form[each].at === undefined);
    if (next !== undefined) target = next;
  }

  function markHere(): void {
    if (map !== undefined) marked(target, map.centre());
  }

  function useTyped(key: Key): void {
    const at = typed(coordinates[key]);
    wrong[key] = at === undefined;
    if (at === undefined) return;
    map?.show(at);
    marked(key, at);
  }

  function addPoint(points: Position[], way: string): void {
    if (map === undefined) return;
    const at = map.centre();
    points.push(at);
    said = `Point ${points.length} added to ${way} at ${written(at)}.`;
  }

  function removePoint(points: Position[], index: number, way: string): void {
    points.splice(index, 1);
    said = `Point ${index + 1} removed from ${way}.`;
  }

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const found = toPlan(form);
    if (!knownZone(form.zone)) {
      problems = ["Choose the destination's time zone from the list.", ...("problems" in found ? found.problems : [])];
    } else if ("problems" in found) {
      problems = found.problems;
    } else {
      problems = [];
      sending = true;
      try {
        await onconfirm(found.plan);
      } finally {
        sending = false;
      }
      return;
    }
    await Promise.resolve();
    summary?.focus();
  }
</script>

{#snippet stop(key: Key, mark: Mark)}
  <li class="stop" class:chosen={target === key}>
    <label class="pick">
      <input type="radio" name="target" value={key} bind:group={target} aria-describedby={`${key}-where`} />
      <span><span class="role">{ROLES[key]}</span> <span class="name">{mark.name.trim() || "No name given"}</span></span>
    </label>
    <p class="where" id={`${key}-where`}>
      {mark.at === undefined ? "Not marked yet" : written(mark.at)}
    </p>
    <details class="change">
      <summary>Change the name, or type coordinates<span class="visually-hidden">: {ROLES[key]}</span></summary>
      <label for={`${key}-name`}>Name</label>
      <input id={`${key}-name`} type="text" bind:value={mark.name} autocomplete="off" />
      <label for={`${key}-typed`}>Latitude and longitude</label>
      <p class="hint" id={`${key}-typed-hint`}>For example: 39.2508, -106.2925</p>
      {#if wrong[key]}
        <p class="error" id={`${key}-typed-problem`}>Type a latitude and a longitude, separated by a comma.</p>
      {/if}
      <div class="typed">
        <input
          id={`${key}-typed`}
          type="text"
          inputmode="decimal"
          autocomplete="off"
          bind:value={coordinates[key]}
          aria-invalid={wrong[key] ? "true" : undefined}
          aria-describedby={wrong[key] ? `${key}-typed-problem ${key}-typed-hint` : `${key}-typed-hint`}
        />
        <button type="button" class="secondary" onclick={() => useTyped(key)}>
          Use these<span class="visually-hidden"> for the {ROLES[key].toLowerCase()}</span>
        </button>
      </div>
    </details>
  </li>
{/snippet}

{#snippet points(list: Position[], way: string)}
  {#each list as point, index (index)}
    <li class="point">
      <span>Point {index + 1}: {written(point)}</span>
      <button type="button" class="link" onclick={() => removePoint(list, index, way)}>
        Remove<span class="visually-hidden"> point {index + 1} on {way}</span>
      </button>
    </li>
  {/each}
  <li class="point add">
    <button type="button" class="link" onclick={() => addPoint(list, way)}>Add a point on {way} at the cross</button>
  </li>
{/snippet}

<form class="confirm" onsubmit={submit} novalidate aria-labelledby="confirm-heading">
  <div class="map">
    <MapView bind:this={map} label="Map for marking your plan" {marks} {routes} />
    <button type="button" class="mark" onclick={markHere}>
      Mark {MARKING[target]} here{#if form[target].name.trim()}<span class="name">: {form[target].name.trim()}</span>{/if}
    </button>
  </div>

  <div class="plan">
    <h2 id="confirm-heading">Confirm your plan</h2>
    <p class="hint" id="map-hint">
      Choose a place below, move the map until the cross is over it, and press the button under the map. With the map
      focused, the arrow keys move it.
    </p>
    {#if question.problem}
      <p class="error">The last answer could not be used: {question.problem}</p>
    {/if}
    {#if problems.length > 0}
      <div class="summary" tabindex="-1" bind:this={summary} role="alert" aria-labelledby="problems-heading">
        <h3 id="problems-heading">Check these before you confirm</h3>
        <ul>
          {#each problems as each (each)}
            <li>{each}</li>
          {/each}
        </ul>
      </div>
    {/if}

    <label for="profile">Kind of plan</label>
    <select id="profile" bind:value={form.profile}>
      {#if form.profile === undefined}
        <option value={undefined}>Choose one</option>
      {/if}
      {#each Object.entries(PROFILES) as [value, words] (value)}
        <option {value}>{words}</option>
      {/each}
    </select>

    <div role="radiogroup" aria-label="The place to mark">
      <section aria-labelledby="there-heading">
        <div class="way">
          <h3 id="there-heading">The way there</h3>
          <label class="inline" for="mode-there">
            <span class="visually-hidden">How you travel there</span>
            <select id="mode-there" bind:value={form.modeThere}>
              {#each Object.entries(MODES) as [value, words] (value)}
                <option {value}>{words}</option>
              {/each}
            </select>
          </label>
        </div>
        <ol class="itinerary">
          {@render stop("start", form.start)}
          {@render points(form.pointsThere, "the way there")}
          {@render stop("destination", form.destination)}
        </ol>
      </section>

      <label class="choice">
        <input type="checkbox" bind:checked={form.sameWayBack} onchange={turned} aria-describedby="same-way-hint" />
        Come back the same way, to the start
      </label>
      <p class="hint" id="same-way-hint">
        To come back another way, or to go on to somewhere else, clear this box. The way back is then listed here to mark.
      </p>

      {#if !form.sameWayBack}
        <section aria-labelledby="back-heading">
          <div class="way">
            <h3 id="back-heading">The way back</h3>
            <label class="inline" for="mode-back">
              <span class="visually-hidden">How you travel back</span>
              <select id="mode-back" bind:value={form.modeBack}>
                {#each Object.entries(MODES) as [value, words] (value)}
                  <option {value}>{words}</option>
                {/each}
              </select>
            </label>
          </div>
          <ol class="itinerary">
            <li class="point">From the destination</li>
            {@render points(form.pointsBack, "the way back")}
            {@render stop("end", form.end)}
          </ol>
        </section>
      {/if}
    </div>

    <section aria-labelledby="when-heading">
      <h3 id="when-heading">When</h3>
      <div class="times">
        <div>
          <label for="arrive">You arrive</label>
          <input id="arrive" type="datetime-local" bind:value={form.arrive} />
        </div>
        <div>
          <label for="depart">You leave</label>
          <input id="depart" type="datetime-local" bind:value={form.depart} />
        </div>
      </div>
      <label for="zone">Time zone at the destination</label>
      <input id="zone" type="text" list="zones" autocomplete="off" bind:value={form.zone} />
      <datalist id="zones">
        {#each allZones as zone (zone)}
          <option value={zone}></option>
        {/each}
      </datalist>
    </section>

    <button type="submit" class="confirm-button" disabled={sending}>{sending ? "Sending" : "Confirm the plan"}</button>
  </div>
</form>
<p class="visually-hidden" role="status" aria-live="polite">{said}</p>

<style>
  /* The map's height on a narrow screen, where it stays at the top. */
  .confirm {
    --map-height: clamp(12rem, 40vh, 20rem);
    display: grid;
    gap: var(--space-4);
    margin-bottom: var(--space-4);
  }

  .map {
    display: grid;
    gap: var(--space-2);
    padding-bottom: var(--space-2);
    background: var(--color-background);
  }

  .map :global(.frame) {
    height: var(--map-height);
  }

  .mark {
    width: 100%;
  }

  .mark .name {
    font-weight: 400;
  }

  /* On a narrow screen tall enough for it, the map stays at the top while
     the plan scrolls under it. Focus is kept clear of it (WCAG 2.4.11). */
  @media (max-width: 59.99rem) and (min-height: 34rem) {
    .map {
      position: sticky;
      top: 0;
      z-index: 2;
    }

    :global(html:has(.confirm)) {
      /* The map, its button and the space between. */
      scroll-padding-top: calc(clamp(12rem, 40vh, 20rem) + 5rem);
    }
  }

  @media (min-width: 60rem) {
    .confirm {
      grid-template-columns: minmax(0, 1fr) minmax(0, 26rem);
      align-items: start;
    }

    .map {
      position: sticky;
      top: var(--space-3);
    }

    .confirm {
      --map-height: calc(100vh - 8rem);
    }
  }

  h2 {
    margin-top: 0;
  }

  select {
    display: block;
    margin-bottom: var(--space-3);
  }

  .way {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: var(--space-2);
    border-bottom: var(--border-width) solid var(--color-border);
    margin-top: var(--space-4);
  }

  .way h3 {
    margin: 0;
  }

  .inline select {
    margin: var(--space-1) 0;
  }

  .itinerary {
    list-style: none;
    margin: 0;
    padding: 0;
  }

  .itinerary li {
    position: relative;
    padding: var(--space-2) 0 var(--space-2) var(--space-4);
    border-left: 3px solid var(--color-border);
    margin-left: var(--space-2);
  }

  .stop.chosen {
    border-left-color: var(--color-accent);
    background: var(--color-surface);
  }

  .pick {
    display: flex;
    gap: var(--space-2);
    align-items: center;
    min-height: var(--target-size);
    margin: 0;
  }

  .role {
    display: block;
    font-size: var(--font-size-small);
    font-weight: 400;
    color: var(--color-text-muted);
  }

  .name {
    font-weight: 700;
  }

  .where {
    margin: 0 0 var(--space-1) calc(1.25rem + var(--space-2));
    font-variant-numeric: tabular-nums;
  }

  .change {
    margin-left: calc(1.25rem + var(--space-2));
  }

  .change summary {
    display: list-item;
    min-height: 1.5rem;
    color: var(--color-accent);
    cursor: pointer;
  }

  .change[open] {
    padding-bottom: var(--space-2);
  }

  .point {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
    align-items: center;
    color: var(--color-text-muted);
  }

  .typed {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }

  .typed input {
    flex: 1 1 10rem;
  }

  button.link {
    min-height: 1.5rem;
    padding: 0;
    border: 0;
    background: none;
    color: var(--color-accent);
    font-weight: 400;
    text-decoration: underline;
  }

  .choice {
    display: flex;
    gap: var(--space-2);
    align-items: center;
    min-height: var(--target-size);
    margin-top: var(--space-3);
    font-weight: 400;
  }

  .times {
    display: flex;
    flex-wrap: wrap;
    gap: 0 var(--space-4);
  }

  .times input {
    display: block;
    margin-bottom: var(--space-3);
  }

  .confirm-button {
    margin-top: var(--space-4);
  }

  .summary {
    padding: var(--space-3) var(--space-4);
    margin-bottom: var(--space-4);
    border: 2px solid var(--color-danger);
    border-radius: var(--radius);
  }

  .summary h3 {
    margin-top: 0;
  }
</style>
