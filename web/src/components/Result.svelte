<!--
  Result: how a run ended, in words (ADR 0020, 0034). A refusal gives each
  reason and the time to try again: refusal is never silence. The fixed
  emergency guidance is at the foot of every page; the service's guidance is
  shown here too when it sent some, for it knows the place's numbers.
-->
<script lang="ts">
  import type { Ended } from "../lib/api";
  import { sentence } from "../lib/policy";

  let { ended }: { ended: Ended } = $props();

  const said: Record<Ended["kind"], string> = {
    assessed: "The briefing is ready.",
    withheld: "The briefing is ready, but its summary was held back because it did not pass its checks.",
    "not-assessed": "The plan could not be assessed. Nothing in this run says it is safe to go.",
    refused: "The request was not taken.",
    emergency: "This looks like an emergency.",
    failed: "Something went wrong and the run stopped. Nothing in this run says it is safe to go.",
  };

  function when(retry: string): string {
    return new Date(retry).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  }
</script>

<p class="said">{said[ended.kind]}</p>
{#if ended.kind === "refused" && ended.refusals}
  <ul>
    {#each ended.refusals as refusal (refusal.rule)}
      <li>
        {refusal.text}
        {#if refusal.retry_at}You can try again after {when(refusal.retry_at)}.{/if}
      </li>
    {/each}
  </ul>
{/if}
{#if ended.guidance?.instructions?.length}
  <section class="guidance" aria-labelledby="guidance-heading">
    <h2 id="guidance-heading">What to do now</h2>
    {#each ended.guidance.instructions as instruction (instruction.key)}
      <p>{instruction.text}</p>
    {/each}
    <ul>
      {#each ended.guidance.numbers ?? [] as entry (entry.number)}
        <li>{entry.service}: <a href={`tel:${entry.number}`}>{entry.number}</a></li>
      {/each}
    </ul>
  </section>
{:else if ended.kind === "emergency"}
  <p class="act">{sentence("act-now")}</p>
{/if}

<style>
  .guidance {
    padding: var(--space-3) var(--space-4);
    border: 2px solid var(--color-danger);
    border-radius: var(--radius);
    background: var(--color-danger-surface);
  }

  .guidance h2 {
    margin-top: 0;
    color: var(--color-danger);
  }

  .act {
    font-weight: 700;
  }

  .guidance a {
    font-weight: 700;
  }

  .said {
    font-size: var(--font-size-large);
    font-weight: 600;
  }
</style>
