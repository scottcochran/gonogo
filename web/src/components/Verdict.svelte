<!--
  Verdict: the recommendation by word, icon and colour, never colour alone
  (ADR 0030, 0038). The word heads it; the sentence under it is policy's,
  word for word, or the app's own when policy failed (ADR 0020). Every class
  is shown as plainly as the others: the same size, the same place.
-->
<script lang="ts">
  import { FAILURE, VERDICT_WORDS, when, type VerdictClass } from "../lib/briefing";

  let {
    verdict,
    sentence,
    failed = false,
    generated,
    validUntil,
    zone,
  }: {
    verdict: VerdictClass;
    sentence: string;
    failed?: boolean;
    generated: string;
    validUntil?: string | undefined;
    zone?: string | undefined;
  } = $props();

  const word = $derived(failed ? FAILURE.word : VERDICT_WORDS[verdict]);
</script>

<section class="verdict {verdict}" aria-labelledby="verdict-word">
  <svg class="icon" viewBox="0 0 48 48" width="48" height="48" aria-hidden="true" focusable="false">
    {#if verdict === "proceed"}
      <circle cx="24" cy="24" r="21" />
      <path d="M14 25 l7 7 l13 -15" />
    {:else if verdict === "insufficient-information"}
      <circle cx="24" cy="24" r="21" />
      <path d="M18 18 a6 6 0 1 1 9 5.2 c-2 1.2 -3 2.4 -3 4.8 v2" />
      <circle class="dot" cx="24" cy="35.5" r="2" />
    {:else}
      <path d="M16 3 h16 l13 13 v16 l-13 13 h-16 l-13 -13 v-16 z" />
      <path d="M13 24 h22" />
    {/if}
  </svg>
  <div class="words">
    <h2 id="verdict-word">{word}</h2>
    <p class="sentence">{sentence}</p>
    <p class="times">
      Made {when(generated, zone)}.
      {#if validUntil !== undefined}
        Reliable until {when(validUntil, zone)}.
      {:else}
        It gives no time it is reliable until.
      {/if}
    </p>
  </div>
</section>

<style>
  .verdict {
    --tone: var(--color-caution);
    --tone-surface: var(--color-caution-surface);
    display: flex;
    gap: var(--space-4);
    align-items: flex-start;
    padding: var(--space-4);
    border: 2px solid var(--tone);
    border-left-width: 0.5rem;
    border-radius: var(--radius);
    background: var(--tone-surface);
  }

  .proceed {
    --tone: var(--color-proceed);
    --tone-surface: var(--color-proceed-surface);
  }

  .do-not-proceed {
    --tone: var(--color-danger);
    --tone-surface: var(--color-danger-surface);
  }

  /* The words may shrink below their longest word, which then breaks, so
     nothing scrolls sideways at 320 pixels or with text enlarged. */
  .words {
    min-width: 0;
    overflow-wrap: break-word;
    hyphens: auto;
  }

  .icon {
    flex: none;
    width: clamp(2.25rem, 1rem + 4vw, 3rem);
    height: auto;
    fill: none;
    stroke: var(--tone);
    stroke-width: 4;
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  .icon .dot {
    fill: var(--tone);
    stroke: none;
  }

  h2 {
    margin: 0;
    color: var(--tone);
    font-size: clamp(var(--font-size-large), 1rem + 2.5vw, var(--font-size-title));
    line-height: 1.2;
  }

  .sentence {
    margin: var(--space-2) 0;
    font-size: var(--font-size-large);
  }

  .times {
    margin: 0;
    color: var(--color-text-muted);
  }

  @media (forced-colors: active) {
    .verdict {
      border-color: CanvasText;
    }

    .icon {
      stroke: CanvasText;
    }

    .icon .dot {
      fill: CanvasText;
    }

    h2 {
      color: CanvasText;
    }
  }
</style>
