<!--
  Progress: the stages of a run as they finish (ADR 0018, 0032). Each stage
  says in words whether it is done, in hand or to come, so nothing depends
  on colour or an icon alone. A short message is announced as each stage
  finishes, without moving focus (WCAG 4.1.3). Once the run has ended,
  the stages it did not reach say they were not needed. While the run waits
  for the user, or once its briefing is shown, the list folds to one line, so
  the question or the briefing comes first.
-->
<script lang="ts">
  import { GROUPS, progress } from "../lib/stages";

  let {
    finished,
    going,
    over = false,
    folded = false,
  }: { finished: string[]; going: boolean; over?: boolean; folded?: boolean } = $props();

  const states = $derived(progress(finished, going));
  // A run that has ended does not reach what is left: an emergency, or a
  // plan that cannot be assessed, ends it early.
  const words = $derived({ done: "Done", now: "In progress", "to come": over ? "Not needed" : "To come" } as const);
  const at = $derived(Math.max(0, states.indexOf("to come")));
  const done = $derived(states.filter((each) => each === "done").length);
  const latest = $derived.by(() => {
    const done = states.lastIndexOf("done");
    return done >= 0 ? `${GROUPS[done]?.label ?? ""}: done.` : "";
  });
</script>

{#snippet stages()}
<ol class="stages">
  {#each GROUPS as group, index (group.key)}
    {@const state = states[index] ?? "to come"}
    <li class={state.replace(" ", "-")} aria-current={state === "now" ? "step" : undefined}>
      <span class="mark" aria-hidden="true">{state === "done" ? "✓" : state === "now" ? "…" : ""}</span>
      <span class="label">{group.label}</span>
      <span class="state">{words[state]}</span>
    </li>
  {/each}
</ol>
{/snippet}

{#if folded}
  <details class="folded">
    <summary>
      {#if over}
        The run has finished: {done} of {GROUPS.length} steps done
      {:else}
        Step {at + 1} of {GROUPS.length}: {GROUPS[at]?.label}
      {/if}
    </summary>
    {@render stages()}
  </details>
{:else}
  {@render stages()}
{/if}
<p class="visually-hidden" role="status" aria-live="polite">{latest}</p>

<style>
  .folded {
    margin-bottom: var(--space-3);
  }

  .folded summary {
    min-height: var(--target-size);
    display: list-item;
    padding: var(--space-1) 0;
    font-weight: 600;
    cursor: pointer;
  }

  .stages {
    list-style: none;
    padding: 0;
    margin: 0 0 var(--space-4);
    max-width: var(--measure);
  }

  li {
    display: grid;
    grid-template-columns: 1.75rem 1fr auto;
    align-items: center;
    gap: var(--space-2);
    padding: var(--space-2) 0;
    border-bottom: var(--border-width) solid var(--color-border);
  }

  .mark {
    display: inline-grid;
    place-items: center;
    width: 1.5rem;
    height: 1.5rem;
    border: 2px solid var(--color-border);
    border-radius: 50%;
    font-weight: 700;
    line-height: 1;
  }

  .done .mark,
  .now .mark {
    border-color: var(--color-accent);
    color: var(--color-accent);
  }

  .now .label {
    font-weight: 700;
  }

  .state {
    color: var(--color-text-muted);
    font-size: var(--font-size-small);
  }

  .to-come .label {
    color: var(--color-text-muted);
  }
</style>
