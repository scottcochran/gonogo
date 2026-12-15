// api.ts: the calls the web app makes to the api (ADR 0009, 0034). Every
// call but the first carries the run's token. A run's token is kept on this
// device with its id; without it the run cannot be read.

export interface Started {
  run: string;
  token: string;
}

export type State = "queued" | "running" | "waiting" | "ended";

export interface RunStatus {
  run: string;
  state: State;
  events: number;
  ending?: string;
  verdict?: string;
}

// What a run asks, or how it ended, from its checkpoints
// (app/src/agents/runs/api.py).
export interface Ended {
  kind: "assessed" | "emergency" | "not-assessed" | "refused" | "withheld" | "failed";
  refusals?: { rule: string; text: string; limit?: number; retry_at?: string }[];
  // The graph sends {} when policy gave no guidance.
  guidance?: { instructions?: { key: string; text: string }[]; numbers?: { service: string; number: string }[] };
  reason?: string;
}

export interface Thread {
  run: string;
  state: State;
  asking?: unknown[];
  ended?: Ended;
  briefing?: Record<string, unknown>;
}

export class Unreachable extends Error {
  override name = "Unreachable";
}

// The api answered, but not with what the app reads: another server is
// answering in its place. Trying again will not help.
export class Unexpected extends Error {
  override name = "Unexpected";
}

export class Refused extends Error {
  override name = "Refused";
  constructor(readonly status: number) {
    super(`the api answered ${status}`);
  }
}

type Fetch = typeof fetch;

export class Api {
  constructor(
    private readonly base: string = "",
    private readonly send: Fetch = (input, init) => fetch(input, init),
  ) {}

  private async call(path: string, init: RequestInit): Promise<Response> {
    let response: Response;
    try {
      response = await this.send(`${this.base}${path}`, init);
    } catch {
      throw new Unreachable("the api could not be reached");
    }
    if (!response.ok) throw new Refused(response.status);
    return response;
  }

  private async json<T>(response: Response): Promise<T> {
    if (!(response.headers.get("Content-Type") ?? "").includes("application/json")) {
      throw new Unexpected(`the api answered with ${response.headers.get("Content-Type") ?? "no type"}`);
    }
    return (await response.json()) as T;
  }

  async start(request: string, session: string): Promise<Started> {
    const response = await this.call("/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request, session }),
    });
    return (await response.json()) as Started;
  }

  async thread(run: string, token: string): Promise<Thread> {
    const response = await this.call(`/threads/${encodeURIComponent(run)}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    return this.json<Thread>(response);
  }

  async answer(run: string, token: string, answer: Record<string, unknown>): Promise<void> {
    await this.call(`/threads/${encodeURIComponent(run)}/resume`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ answer }),
    });
  }

  eventsUrl(run: string): string {
    return `${this.base}/runs/${encodeURIComponent(run)}/events`;
  }

  async status(run: string, token: string): Promise<RunStatus> {
    const response = await this.call(`/runs/${encodeURIComponent(run)}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    return (await response.json()) as RunStatus;
  }
}

export const RUNS_KEY = "gonogo.runs";

export function keep(storage: Pick<Storage, "getItem" | "setItem">, started: Started): void {
  const runs = held(storage);
  runs[started.run] = started.token;
  storage.setItem(RUNS_KEY, JSON.stringify(runs));
}

export function tokenFor(storage: Pick<Storage, "getItem">, run: string): string | undefined {
  return held(storage)[run];
}

function held(storage: Pick<Storage, "getItem">): Record<string, string> {
  try {
    const parsed: unknown = JSON.parse(storage.getItem(RUNS_KEY) ?? "{}");
    return parsed !== null && typeof parsed === "object" ? (parsed as Record<string, string>) : {};
  } catch {
    return {};
  }
}
