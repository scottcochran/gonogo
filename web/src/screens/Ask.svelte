<!--
  Ask: the user describes a plan in words (ADR 0032). The request goes to
  the api, which queues a run and returns its id and token. Nothing is
  judged here: admission is policy's, in the run.
-->
<script lang="ts">
  import EmergencyGuidance from "../components/EmergencyGuidance.svelte";
  import { Api, keep, Refused, type Started } from "../lib/api";
  import { bytes, maxRequestBytes } from "../lib/policy";
  import { href } from "../lib/routes";
  import { session } from "../lib/session";

  let { api = new Api(), onstarted }: { api?: Api; onstarted?: (started: Started) => void } = $props();

  let request = $state("");
  let problem = $state("");
  let failed = $state("");
  let sending = $state(false);
  let field: HTMLTextAreaElement | undefined = $state();

  const used = $derived(bytes(request));
  const over = $derived(used > maxRequestBytes);

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    failed = "";
    if (request.trim() === "") {
      problem = "Describe your plan first.";
    } else if (over) {
      problem = "The description is too long. Shorten it and try again.";
    } else {
      problem = "";
    }
    if (problem !== "") {
      field?.focus();
      return;
    }
    sending = true;
    try {
      const started = await api.start(request.trim(), session(localStorage));
      keep(localStorage, started);
      onstarted?.(started);
      location.hash = href({ screen: "run", run: started.run });
    } catch (error) {
      failed =
        error instanceof Refused
          ? "The service did not take the request. Try again in a few minutes."
          : "The service could not be reached. Check your connection and try again.";
    } finally {
      sending = false;
    }
  }
</script>

<h1 tabindex="-1">Check a plan</h1>
<p>
  Describe where you are going, how you will get there and back, and when. The app checks the plan against official
  sources and says what they report.
</p>

<form onsubmit={submit} novalidate>
  <label for="request">Your plan</label>
  <p class="hint" id="request-hint">
    For example: camping at Turquoise Lake near Leadville, Colorado, from 14 to 16 August, driving in from Denver.
  </p>
  {#if problem}
    <p class="error" id="request-problem">{problem}</p>
  {/if}
  <textarea
    id="request"
    name="request"
    rows="6"
    bind:this={field}
    bind:value={request}
    aria-describedby={problem ? "request-problem request-hint request-size" : "request-hint request-size"}
    aria-invalid={problem ? "true" : undefined}
  ></textarea>
  <p class="hint" id="request-size" class:error={over}>
    {used} of {maxRequestBytes} characters used.
  </p>
  <button type="submit" disabled={sending}>{sending ? "Sending" : "Get a briefing"}</button>
</form>

<div role="status" aria-live="polite" class="status">
  {#if failed}
    <p class="error">{failed}</p>
  {/if}
</div>

{#if failed}
  <EmergencyGuidance />
{/if}

<style>
  form {
    margin-bottom: var(--space-4);
  }

  textarea {
    margin-bottom: var(--space-1);
    resize: vertical;
  }

  .status:empty {
    display: none;
  }
</style>
