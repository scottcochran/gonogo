<!--
  Ask: the user describes a plan in words (ADR 0032). The request goes to
  the api of the app's current cloud, which queues a run and returns its id
  and token. If that cloud does not answer, the next one is offered (ADR
  0033). Nothing is judged here: admission is policy's, in the run.
-->
<script lang="ts">
  import { untrack } from "svelte";
  import EmergencyGuidance from "../components/EmergencyGuidance.svelte";
  import { Api, keep, Refused, type Started } from "../lib/api";
  import { CLOUDS, current, next, WHERE, type Cloud } from "../lib/clouds";
  import { bytes, maxRequestBytes, retentionDays } from "../lib/policy";
  import { href } from "../lib/routes";
  import { session } from "../lib/session";

  let {
    clouds = CLOUDS,
    connect = (cloud: Cloud) => new Api(cloud.base),
    onstarted,
  }: { clouds?: readonly Cloud[]; connect?: (cloud: Cloud) => Api; onstarted?: (started: Started) => void } = $props();

  let request = $state("");
  let problem = $state("");
  let failed = $state("");
  let sending = $state(false);
  let field: HTMLTextAreaElement | undefined = $state();
  let form: HTMLFormElement | undefined = $state();
  // The cloud a run starts in, and the one to offer when it did not answer.
  // The list is fixed when the app is built, so it is read once.
  let cloud: Cloud = $state(untrack(() => current(clouds)));
  let offer: Cloud | undefined = $state();

  const used = $derived(bytes(request));
  const over = $derived(used > maxRequestBytes);

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    failed = "";
    offer = undefined;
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
      const started = await connect(cloud).start(request.trim(), session(localStorage));
      keep(localStorage, started);
      onstarted?.(started);
      location.hash = href({ screen: "run", run: started.run });
    } catch (error) {
      const answered = error instanceof Refused && error.status < 500 && error.status !== 429;
      failed = answered
        ? "The service did not take the request. Try again in a few minutes."
        : "The service could not be reached. Check your connection and try again.";
      if (!answered) offer = next(cloud, clouds);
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

<p id="kept">
  The service keeps your plan and its briefing for {retentionDays} days after you ask, then deletes them. You can delete them
  sooner from the briefing, or save the briefing on this device.
</p>

<form onsubmit={submit} novalidate bind:this={form}>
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

{#if offer !== undefined}
  {@const other = offer}
  <button
    type="button"
    class="secondary"
    onclick={() => {
      cloud = other;
      form?.requestSubmit();
    }}>Send it to the service {WHERE[other.alias]} instead</button
  >
{/if}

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
