<!--
  Run: what has become of a run this device started. For now it reads the
  run's state when asked; following its events as they arrive comes with
  the Progress screen.
-->
<script lang="ts">
  import { Api, tokenFor, Unreachable, type RunStatus } from "../lib/api";

  let { run, api = new Api() }: { run: string; api?: Api } = $props();

  const words: Record<RunStatus["state"], string> = {
    queued: "Waiting to start.",
    running: "Being prepared.",
    waiting: "Waiting for your answer.",
    ended: "Finished.",
  };

  let said = $state("Checking.");

  async function check(): Promise<void> {
    const token = tokenFor(localStorage, run);
    if (token === undefined) {
      said = "This briefing was not started on this device, so it cannot be read here.";
      return;
    }
    said = "Checking.";
    try {
      said = words[(await api.status(run, token)).state];
    } catch (error) {
      said =
        error instanceof Unreachable
          ? "The service could not be reached. Check your connection and try again."
          : "This briefing could not be found. It may have been deleted.";
    }
  }

  $effect(() => {
    void check();
  });
</script>

<h1 tabindex="-1">Your briefing</h1>
<p role="status" aria-live="polite">{said}</p>
<button type="button" class="secondary" onclick={check}>Check again</button>
