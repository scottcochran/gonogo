<!--
  EmergencyGuidance: the fixed emergency text, word for word from policy
  (ADR 0031). It is part of the app, so it shows with no connection and
  whenever the service refuses (ADR 0032, 0034). The numbers are for a place
  that is not known.
-->
<script lang="ts">
  import { sentence, unknownPlaceNumbers } from "../lib/policy";

  let { first = "call-first", headingLevel = 2 }: { first?: "call-first" | "act-now"; headingLevel?: 2 | 3 } =
    $props();
</script>

<section class="emergency" aria-labelledby="emergency-heading">
  <svelte:element this={`h${headingLevel}`} id="emergency-heading">In an emergency</svelte:element>
  <p>{sentence(first)}</p>
  <p>{sentence("place-unknown")}</p>
  <ul>
    {#each unknownPlaceNumbers as entry (entry.number)}
      <li>{entry.service}: <a href={`tel:${entry.number}`}>{entry.number}</a></li>
    {/each}
  </ul>
</section>

<style>
  .emergency {
    padding: var(--space-3) var(--space-4);
    border: 2px solid var(--color-danger);
    border-radius: var(--radius);
    background: var(--color-danger-surface);
  }

  .emergency :global(h2),
  .emergency :global(h3) {
    margin-top: 0;
    color: var(--color-danger);
  }

  ul {
    margin-bottom: 0;
  }

  a {
    display: inline-block;
    min-height: 1.5rem;
    font-weight: 700;
  }
</style>
