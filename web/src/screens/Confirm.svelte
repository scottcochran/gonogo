<!--
  Confirm: the user answers the run's plan question (ADR 0017, 0036, 0044).
  The map stays in view, beside the plan on a wide screen and above it on a
  narrow one, with one button under it that marks the place chosen in the
  itinerary. The itinerary lists the plan in order: the start, the points
  the way passes through, the destination, the way back, then the times.
  When the service has a router, a button finds the way between the places by
  road (ADR 0024). It is shown on the map and in words, and is part of the
  plan only once the user confirms.
  When it has a list of place names, a button looks each place up by its name
  and the user picks one (ADR 0054).
  Every mark is also written in text, any place can be typed as
  coordinates, and nothing needs a drag (WCAG 2.5.7).
-->
<script lang="ts">
  import MapView, { type Marked, type Routed } from "../components/MapView.svelte";
  import PlaceFinder from "../components/PlaceFinder.svelte";
  import type { Plan, Position } from "../generated/plan";
  import { Refused, type Candidate, type Found, type Names, type Roads, type Way } from "../lib/api";
  import { distance, duration } from "../lib/briefing";
  import {
    asked,
    found,
    fromDraft,
    gaps,
    lineOf,
    modeOf,
    MODES,
    PROFILES,
    stops,
    toPlan,
    typed,
    written,
    type Direction,
    type Form,
    type Mark,
    type Mode,
    type Question,
  } from "../lib/plan";
  import { deviceZone, knownZone, zones } from "../lib/time";

  let {
    question,
    roads,
    names,
    onfind,
    onlook,
    onconfirm,
  }: {
    question: Question;
    roads?: Roads | undefined;
    names?: Names | undefined;
    onfind?: (places: Position[], mode: Mode) => Promise<Way>;
    onlook?: (name: string) => Promise<Found>;
    onconfirm: (plan: Plan) => Promise<void>;
  } = $props();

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

  // The way back has a line of its own when it is another way, or when the
  // router found it: one-way roads can part it from the way there.
  const routes: Routed[] = $derived([
    { id: "there", label: "The way there", coordinates: lineOf(form, "there") },
    ...(form.sameWayBack && found(form, "back") === undefined
      ? []
      : [{ id: "back", label: "The way back", coordinates: lineOf(form, "back") }]),
  ]);

  // Finding a way. What went wrong is kept with what was asked, so it goes
  // when the user moves a place.
  const WAYS: Record<Direction, string> = { there: "The way there", back: "The way back" };
  let trouble: Partial<Record<Direction, { asked: string; words: string }>> = $state({});
  let finding: Promise<void> | undefined = $state();

  function wrongWith(leg: Direction): string | undefined {
    const held = trouble[leg];
    return held?.asked === asked(form, leg) ? held.words : undefined;
  }

  // Whether the form still holds a way found for what it no longer asks.
  function outdated(leg: Direction): boolean {
    const held = leg === "there" ? form.foundThere : form.foundBack;
    return held !== undefined && found(form, leg) === undefined;
  }

  function ends(leg: Direction): [string, string] {
    const name: Record<Key, string> = { ...MARKING };
    if (leg === "there") return [name.start, name.destination];
    return [name.destination, form.sameWayBack ? name.start : name.end];
  }

  async function findOne(leg: Direction): Promise<void> {
    if (onfind === undefined) return;
    const question = asked(form, leg);
    delete trouble[leg];
    // A way found for what is no longer asked is not kept beside the answer.
    if (outdated(leg)) {
      if (leg === "there") form.foundThere = undefined;
      else form.foundBack = undefined;
    }
    try {
      const way = await onfind($state.snapshot(stops(form, leg)), modeOf(form, leg));
      if (!way.found) {
        trouble[leg] = { asked: question, words: `No way was found: ${way.why}. The roads cover ${roads?.covers}.` };
        return;
      }
      const held = {
        asked: question,
        line: way.route.coordinates,
        distance_m: way.distance_m,
        duration_minutes: way.duration_minutes,
        gaps_m: way.gaps_m,
      };
      if (leg === "there") form.foundThere = held;
      else form.foundBack = held;
    } catch (error) {
      const words =
        error instanceof Refused && error.status === 422
          ? "The service can find a way through no more than 20 places. Remove a point and try again."
          : "The service could not look for a way. Try again, or keep the straight lines.";
      trouble[leg] = { asked: question, words };
    }
  }

  function find(leg: Direction): void {
    if (finding !== undefined) return;
    const legs: Direction[] = leg === "there" && form.sameWayBack ? ["there", "back"] : [leg];
    const marks: Key[] = leg === "there" ? ["start", "destination"] : ["destination", "end"];
    const lacking = marks.filter((key) => form[key].at === undefined);
    if (lacking.length > 0) {
      const words = `Mark ${lacking.map((key) => MARKING[key]).join(" and ")} first.`;
      trouble[leg] = { asked: asked(form, leg), words };
      said = words;
      return;
    }
    said = "Finding the way.";
    finding = Promise.all(legs.map(findOne)).then(() => {
      finding = undefined;
      said = legs.map((each) => `${WAYS[each]}: ${wrongWith(each) ?? sentence(each)}`).join(" ");
      if (found(form, leg) !== undefined) map?.frame(lineOf(form, leg));
    });
  }

  function sentence(leg: Direction): string {
    const way = found(form, leg);
    if (way === undefined) return "The places changed while the way was looked for. Find it again.";
    return `${distance(way.distance_m)}, about ${duration(way.duration_minutes)} without traffic.`;
  }

  function day(date: string): string {
    return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone: "UTC" }).format(new Date(date));
  }

  function drawByHand(leg: Direction): void {
    if (leg === "there") form.foundThere = undefined;
    if (leg === "back" || form.sameWayBack) form.foundBack = undefined;
    said = `${WAYS[leg]} is drawn in straight lines.`;
  }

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

  // A place picked by name is marked as if by hand, and shown on the map.
  function picked(key: Key, place: Candidate): void {
    form[key].name = place.name;
    map?.show(place.at);
    marked(key, place.at);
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
    // A way asked for is part of the plan: the plan waits for it.
    await finding;
    const made = toPlan(form);
    if (!knownZone(form.zone)) {
      problems = ["Choose the destination's time zone from the list.", ...("problems" in made ? made.problems : [])];
    } else if ("problems" in made) {
      problems = made.problems;
    } else {
      problems = [];
      sending = true;
      try {
        await onconfirm(made.plan);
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
      <summary>{#if names !== undefined && mark.name.trim() === ""}Type a name to look up, or coordinates{:else}Change the name, or type coordinates{/if}<span class="visually-hidden">: {ROLES[key]}</span></summary>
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
    {#if names !== undefined && onlook !== undefined}
      <PlaceFinder
        name={mark.name}
        role={ROLES[key].toLowerCase()}
        {names}
        {onlook}
        onpick={(place) => picked(key, place)}
        onsay={(words) => (said = words)}
      />
    {/if}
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

{#snippet described(leg: Direction)}
  {@const way = found(form, leg)}
  {@const problem = wrongWith(leg)}
  {#if problem !== undefined}
    <p class="error"><strong>{WAYS[leg]}:</strong> {problem}</p>
  {/if}
  {#if way !== undefined}
    <p><strong>{WAYS[leg]}:</strong> {sentence(leg)}</p>
    {#each gaps(way, ends(leg), distance) as gap (gap)}
      <p class="gap">{gap}</p>
    {/each}
  {:else if outdated(leg)}
    <p>{WAYS[leg]} is drawn in straight lines again, because a place or the way of travelling changed.</p>
  {:else if leg === "back" && problem !== undefined && found(form, "there") !== undefined}
    <p>The way back is drawn as the way there, reversed.</p>
  {/if}
{/snippet}

{#snippet finder(leg: Direction)}
  {#if roads !== undefined && onfind !== undefined}
    <div class="finder" id={`found-${leg}`}>
      {@render described(leg)}
      {#if leg === "there" && form.sameWayBack}
        {@render described("back")}
      {/if}
      <button type="button" class="secondary" onclick={() => find(leg)}>
        {finding === undefined ? `Find ${WAYS[leg].toLowerCase()} by road` : "Finding the way"}
      </button>
      {#if found(form, leg) !== undefined}
        <button type="button" class="link" onclick={() => drawByHand(leg)}>
          Use straight lines instead<span class="visually-hidden"> for {WAYS[leg].toLowerCase()}</span>
        </button>
      {/if}
      <p class="hint">
        {#if found(form, leg) === undefined}
          Until a way is found, straight lines join the places. A second way out is looked for only when the way back was
          found by road.
        {/if}
        Roads: © OpenStreetMap contributors, {roads.covers}, as of {day(roads.data_date)}.
      </p>
    </div>
  {/if}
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
      {#if names !== undefined}A place in {names.covers} can also be looked up by its name.{/if}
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
        {@render finder("there")}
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
          {@render finder("back")}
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

  .finder {
    margin: var(--space-2) 0 var(--space-3);
  }

  .finder p {
    margin: var(--space-2) 0;
  }

  .finder .gap {
    padding-left: var(--space-2);
    border-left: 3px solid var(--color-accent);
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
