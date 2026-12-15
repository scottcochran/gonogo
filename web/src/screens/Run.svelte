<!--
  Run: a run this device started, followed as it goes (ADR 0008, 0009,
  0018). The events say which stages have finished; when the stream ends the
  run is waiting or has ended, and the thread says what it asks or how it
  ended. A plan question opens the Confirm screen; the answer resumes the
  run, and following picks up after the last event seen.
-->
<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import Progress from "../components/Progress.svelte";
  import Result from "../components/Result.svelte";
  import { Api, tokenFor, Unreachable, Refused, Unexpected, type Ended } from "../lib/api";
  import { follow, STEP } from "../lib/events";
  import type { Plan } from "../generated/plan";
  import type { Question } from "../lib/plan";
  // The map is large, so Confirm and the map load only when a run asks.
  const confirming = () => import("./Confirm.svelte");

  let { run, api = new Api(), retry = 3000 }: { run: string; api?: Api; retry?: number } = $props();

  type Phase = "following" | "asking" | "ended" | "lost" | "unreachable" | "unreadable" | "elsewhere";
  let phase: Phase = $state("following");
  let finished: string[] = $state([]);
  let question: Question | undefined = $state();
  let asked = $state(0);
  let ended: Ended | undefined = $state();
  let answerFailed = $state("");
  let last: string | undefined;
  let stopped = false;
  const controller = new AbortController();

  function isQuestion(value: unknown): value is Question {
    return value !== null && typeof value === "object" && (value as { ask?: unknown }).ask === "plan";
  }

  async function read(token: string): Promise<boolean> {
    const thread = await api.thread(run, token);
    const asking = thread.asking?.find(isQuestion);
    if (thread.state === "waiting" && asking !== undefined) {
      question = asking;
      asked += 1;
      phase = "asking";
      return true;
    }
    if (thread.state === "ended") {
      ended = thread.ended ?? { kind: "failed" };
      phase = "ended";
      return true;
    }
    return false;
  }

  // Follow until the run waits or ends. A stream that stops early, as one
  // does when the connection drops, is picked up after the last event.
  async function go(): Promise<void> {
    const token = tokenFor(localStorage, run);
    if (token === undefined) {
      phase = "elsewhere";
      return;
    }
    phase = "following";
    while (!stopped) {
      try {
        last = await follow(
          api.eventsUrl(run),
          token,
          last,
          (event) => {
            if (event.type === STEP && typeof event.data.step === "string") finished.push(event.data.step);
          },
          { signal: controller.signal },
        );
        if (await read(token)) return;
      } catch (error) {
        if (stopped) return;
        if (error instanceof Refused && (error.status === 404 || error.status === 401 || error.status === 403)) {
          phase = "lost";
          return;
        }
        if (error instanceof Unexpected) {
          phase = "unreadable";
          return;
        }
        if (error instanceof Unreachable || error instanceof TypeError) {
          phase = "unreachable";
          return;
        }
      }
      await new Promise((resolve) => setTimeout(resolve, retry));
    }
  }

  async function confirm(plan: Plan): Promise<void> {
    const token = tokenFor(localStorage, run);
    if (token === undefined) return;
    answerFailed = "";
    try {
      await api.answer(run, token, { plan });
    } catch (error) {
      answerFailed =
        error instanceof Unreachable
          ? "The service could not be reached. Check your connection and confirm again."
          : "The service did not take the answer. Try again in a few minutes.";
      return;
    }
    question = undefined;
    void go();
  }

  onMount(() => {
    void go();
  });

  onDestroy(() => {
    stopped = true;
    controller.abort();
  });

  const going = $derived(phase === "following");
</script>

<h1 tabindex="-1">Your briefing</h1>

{#if phase === "elsewhere"}
  <p>This briefing was not started on this device, so it cannot be read here.</p>
{:else if phase === "lost"}
  <p>This briefing could not be found. It may have been deleted.</p>
{:else}
  <Progress {finished} {going} over={phase === "ended"} folded={phase === "asking"} />

  {#if phase === "unreadable"}
    <p class="error" role="alert">
      The service gave an answer this app cannot read, so the briefing cannot be followed here. If you are running the
      app yourself, check that the api is running.
    </p>
  {:else if phase === "unreachable"}
    <p class="error" role="alert">The service could not be reached. Check your connection and try again.</p>
    <button type="button" class="secondary" onclick={() => void go()}>Try again</button>
  {:else if phase === "asking" && question !== undefined}
    {#if answerFailed}
      <p class="error" role="alert">{answerFailed}</p>
    {/if}
    {#key asked}
      {#await confirming()}
        <p>Loading the map.</p>
      {:then { default: Confirm }}
        <Confirm {question} onconfirm={confirm} />
      {:catch}
        <p class="error" role="alert">The map could not be loaded. Check your connection and reload the page.</p>
      {/await}
    {/key}
  {:else if phase === "ended" && ended !== undefined}
    <Result {ended} />
  {/if}
{/if}
