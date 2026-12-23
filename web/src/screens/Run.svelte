<!--
  Run: a run this device started, followed as it goes (ADR 0008, 0009,
  0018). The events say which stages have finished; when the stream ends the
  run is waiting or has ended, and the thread says what it asks or how it
  ended. A plan question opens the Confirm screen; the answer resumes the
  run, and following picks up after the last event seen. A run that ends with
  a briefing shows it; one that ends without says how it ended.

  A run lives in one cloud, named in its id, and only that cloud can continue
  it or give its briefing (ADR 0010, 0033). The app goes straight there, and
  says plainly when that cloud cannot be reached. A copy saved on this device
  is offered then, and when the service no longer has the run (ADR 0032).
-->
<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import Download from "../components/Download.svelte";
  import Keeping from "../components/Keeping.svelte";
  import Progress from "../components/Progress.svelte";
  import Result from "../components/Result.svelte";
  import { Api, tokenFor, Unreachable, Refused, Unexpected, type Ended, type Found, type Names, type Roads, type Way } from "../lib/api";
  import type { Briefing } from "../lib/briefing";
  import { CLOUDS, cloudOf, home, WHERE, type Cloud } from "../lib/clouds";
  import { follow, STEP } from "../lib/events";
  import type { Plan, Position } from "../generated/plan";
  import type { Mode, Question } from "../lib/plan";
  import { href } from "../lib/routes";
  import { Shelf } from "../lib/saved";
  // The map is large, so Confirm and the map load only when a run asks, and
  // the briefing when there is one.
  const confirming = () => import("./Confirm.svelte");
  const briefed = () => import("../components/Briefing.svelte");

  let {
    run,
    api,
    clouds = CLOUDS,
    retry = 3000,
    shelf = new Shelf(),
  }: { run: string; api?: Api; clouds?: readonly Cloud[]; retry?: number; shelf?: Shelf } = $props();

  type Phase =
    | "following"
    | "asking"
    | "ended"
    | "lost"
    | "unreachable"
    | "unreadable"
    | "elsewhere"
    | "unknown-cloud";
  let phase: Phase = $state("following");
  let finished: string[] = $state([]);
  let question: Question | undefined = $state();
  // The roads the service can find a way on, when it has a router.
  let roads: Roads | undefined = $state();
  // The place names it can look a place up in, when it has a list.
  let names: Names | undefined = $state();
  let asked = $state(0);
  let ended: Ended | undefined = $state();
  let briefing: Briefing | undefined = $state();
  // The run's home cloud, from its id, and the api there.
  const where = $derived(WHERE[home(run) ?? "local"]);
  const service = $derived.by(() => {
    if (api !== undefined) return api;
    const cloud = cloudOf(run, clouds);
    return cloud === undefined ? undefined : new Api(cloud.base);
  });
  let answerFailed = $state("");
  // Whether this device holds a saved copy, to offer when the service cannot
  // give the briefing.
  let savedCopy = $state(false);
  // Deleted from the service on this page, and its download pack with it.
  let deleted = $state(false);
  let last: string | undefined;
  let stopped = false;
  const controller = new AbortController();

  function isQuestion(value: unknown): value is Question {
    return value !== null && typeof value === "object" && (value as { ask?: unknown }).ask === "plan";
  }

  async function read(service: Api, token: string): Promise<boolean> {
    const thread = await service.thread(run, token);
    const asking = thread.asking?.find(isQuestion);
    if (thread.state === "waiting" && asking !== undefined) {
      question = asking;
      roads = thread.router;
      names = thread.names;
      asked += 1;
      phase = "asking";
      return true;
    }
    if (thread.state === "ended") {
      ended = thread.ended ?? { kind: "failed" };
      briefing = thread.briefing as Briefing | undefined;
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
    if (service === undefined) {
      phase = "unknown-cloud";
      return;
    }
    phase = "following";
    while (!stopped) {
      try {
        last = await follow(
          service.eventsUrl(run),
          token,
          last,
          (event) => {
            if (event.type === STEP && typeof event.data.step === "string") finished.push(event.data.step);
          },
          { signal: controller.signal },
        );
        if (await read(service, token)) return;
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
    if (token === undefined || service === undefined) return;
    answerFailed = "";
    try {
      await service.answer(run, token, { plan });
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

  async function find(places: Position[], mode: Mode): Promise<Way> {
    const token = tokenFor(localStorage, run);
    if (token === undefined || service === undefined) throw new Unreachable("this device cannot ask for the run");
    return service.way(run, token, places, mode);
  }

  async function look(name: string): Promise<Found> {
    const token = tokenFor(localStorage, run);
    if (token === undefined || service === undefined) throw new Unreachable("this device cannot ask for the run");
    return service.places(run, token, name);
  }

  onMount(() => {
    void go();
    shelf.get(run).then(
      (found) => (savedCopy = found !== undefined),
      () => undefined,
    );
  });

  onDestroy(() => {
    stopped = true;
    controller.abort();
  });

  const going = $derived(phase === "following");
</script>

<h1 tabindex="-1">Your briefing</h1>

{#snippet copy()}
  {#if savedCopy}
    <p>A copy is saved on this device: <a href={href({ screen: "saved", run })}>open the saved copy</a>.</p>
  {/if}
{/snippet}

{#if phase === "elsewhere"}
  <p>This briefing was not started on this device, or was deleted from the service from here, so it cannot be read from the service.</p>
  {@render copy()}
{:else if phase === "unknown-cloud"}
  <p>
    This briefing is kept {where}, which this copy of the app cannot reach. A briefing can only be read in the cloud that
    made it. <a href="#/">Start a new briefing</a> here instead.
  </p>
{:else if phase === "lost"}
  <p>This briefing could not be found. The service deletes a briefing after a few days, or it may have been deleted sooner.</p>
  {@render copy()}
{:else}
  <Progress {finished} {going} over={phase === "ended"} folded={phase === "asking" || briefing !== undefined} />

  {#if phase === "unreadable"}
    <p class="error" role="alert">
      The service gave an answer this app cannot read, so the briefing cannot be followed here. If you are running the
      app yourself, check that the api is running.
    </p>
  {:else if phase === "unreachable"}
    <p class="error" role="alert">
      The service {where}, where this briefing is kept, could not be reached. A briefing can only be read in the cloud
      that made it. Check your connection and try again, or <a href="#/">start a new briefing</a>.
    </p>
    {@render copy()}
    <button type="button" class="secondary" onclick={() => void go()}>Try again</button>
  {:else if phase === "asking" && question !== undefined}
    {#if answerFailed}
      <p class="error" role="alert">{answerFailed}</p>
    {/if}
    {#key asked}
      {#await confirming()}
        <p>Loading the map.</p>
      {:then { default: Confirm }}
        <Confirm {question} {roads} {names} onfind={find} onlook={look} onconfirm={confirm} />
      {:catch}
        <p class="error" role="alert">The map could not be loaded. Check your connection and reload the page.</p>
      {/await}
    {/key}
  {:else if phase === "ended" && briefing !== undefined}
    {#await briefed()}
      <p>Loading the briefing.</p>
    {:then { default: Briefing }}
      <Briefing {briefing} {ended} />
      {#if service !== undefined && !deleted}
        <Download {run} api={service} />
      {/if}
      <Keeping {run} {briefing} {ended} api={service} {shelf} ondeleted={() => (deleted = true)} />
    {:catch}
      <p class="error" role="alert">The briefing could not be shown. Check your connection and reload the page.</p>
    {/await}
  {:else if phase === "ended" && ended !== undefined}
    <Result {ended} />
  {/if}
{/if}
