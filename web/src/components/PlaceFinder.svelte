<!--
  PlaceFinder: looks a place up by its name and lists what matches, for the
  user to pick one (ADR 0024, 0054). It looks only when asked, never as the
  user types, and picks nothing itself, even when one place matches. Each
  candidate says what it is and where, because one name is many places. What
  was found goes when the name changes.
-->
<script lang="ts">
  import { Refused, type Candidate, type Found, type Names } from "../lib/api";
  import { distance } from "../lib/briefing";
  import { written } from "../lib/plan";

  let {
    name,
    role,
    names,
    onlook,
    onpick,
    onsay,
  }: {
    name: string;
    role: string;
    names: Names;
    onlook: (name: string) => Promise<Found>;
    onpick: (place: Candidate) => void;
    onsay: (words: string) => void;
  } = $props();

  const wanted = $derived(name.trim());
  let held: { name: string; found?: Found; trouble?: string } | undefined = $state();
  let looking = $state(false);
  let button: HTMLButtonElement | undefined = $state();
  const shown = $derived(held?.name === wanted ? held : undefined);

  function sentence(found: Found): string {
    if (found.total === 0) {
      return `No place in ${names.covers} has this name. Check the spelling, or mark it on the map.`;
    }
    if (found.total > found.places.length) {
      return `${found.places.length} of ${found.total} places are shown. To see others, add the county to the name.`;
    }
    return found.total === 1 ? "1 place was found. Pick it if it is yours." : `${found.total} places were found. Pick yours.`;
  }

  async function look(): Promise<void> {
    if (looking) return;
    const asked = wanted;
    looking = true;
    onsay("Looking up the name.");
    try {
      const found = await onlook(asked);
      held = { name: asked, found };
      onsay(sentence(found));
    } catch (error) {
      const trouble =
        error instanceof Refused && error.status === 422
          ? "This name is too long to look up."
          : "The service could not look up the name. Try again, or mark the place on the map.";
      held = { name: asked, trouble };
      onsay(trouble);
    } finally {
      looking = false;
    }
  }

  // The list goes once one is picked, so focus goes back to the button that
  // opened it.
  function pick(place: Candidate): void {
    held = undefined;
    onpick(place);
    button?.focus();
  }

  function day(date: string): string {
    return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone: "UTC" }).format(new Date(date));
  }
</script>

{#if wanted !== ""}
  <div class="places">
    <button type="button" class="secondary" bind:this={button} onclick={() => void look()}>
      {looking ? "Looking up" : "Look up"} “{wanted}”<span class="visually-hidden"> for the {role}</span>
    </button>
    {#if shown?.trouble !== undefined}
      <p class="error">{shown.trouble}</p>
    {:else if shown?.found !== undefined}
      <p>{sentence(shown.found)}</p>
      {#if shown.found.places.length > 0}
        <ul>
          {#each shown.found.places as place, index (index)}
            <li>
              <button type="button" class="place" onclick={() => pick(place)}>
                <strong>{place.name}</strong>{#if place.also !== undefined}<span>, also called {place.also}</span>{/if}
                <span class="what">{place.kind}, {place.area}</span>
                <span class="what">
                  {#if place.near !== undefined}{distance(place.near.distance_m)} from {place.near.name}, at{:else}At{/if}
                  {written(place.at)}
                </span>
              </button>
            </li>
          {/each}
        </ul>
        <p class="hint">
          A name gives one point, near the middle of a lake or a park and at the mouth of a stream. Move it to where you
          will be. Names in {names.covers}: {names.sources
            .map((source) => `${source.name}, as of ${day(source.data_date)}`)
            .join("; ")}.
        </p>
      {/if}
    {/if}
  </div>
{/if}

<style>
  .places {
    margin: var(--space-2) 0 var(--space-1) calc(1.25rem + var(--space-2));
  }

  .places p {
    margin: var(--space-2) 0;
  }

  ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }

  .place {
    width: 100%;
    margin-bottom: var(--space-1);
    padding: var(--space-2);
    border: var(--border-width) solid var(--color-border);
    background: var(--color-background);
    color: var(--color-text);
    font-weight: 400;
    text-align: left;
  }

  .what {
    display: block;
    font-size: var(--font-size-small);
    color: var(--color-text-muted);
  }
</style>
