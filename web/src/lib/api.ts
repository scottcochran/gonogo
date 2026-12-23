// api.ts: the calls the web app makes to the api (ADR 0009, 0034). Every
// call but the first carries the run's token. A run's token is kept on this
// device with its id; without it the run cannot be read.

import type { Position } from "../generated/plan";
import type { Mode } from "./plan";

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

// The roads the service can find a way on, when it has a router: what they
// cover, and the day of the map data (ADR 0024).
export interface Roads {
  covers: string;
  data_date: string;
}

// The router's answer: a way through the places asked about, or why there is
// none. The gaps are how far each place is from the way, in metres.
export type Way =
  | {
      found: true;
      route: { type: "LineString"; coordinates: Position[] };
      distance_m: number;
      duration_minutes: number;
      gaps_m: number[];
    }
  | { found: false; why: string };

// The place names the service can look a place up in, when it has a list:
// what they cover, and whom to credit (ADR 0054).
export interface Names {
  covers: string;
  sources: { name: string; data_date: string }[];
}

// A place that matches a name: what it is, where, and how far it is from the
// nearest town. The other name is given when that is the one that matched.
export interface Candidate {
  name: string;
  kind: string;
  area: string;
  at: Position;
  near?: { name: string; distance_m: number };
  also?: string;
}

// The first places that match, and how many there are.
export interface Found {
  places: Candidate[];
  total: number;
}

export interface Thread {
  run: string;
  state: State;
  asking?: unknown[];
  router?: Roads;
  names?: Names;
  ended?: Ended;
  briefing?: Record<string, unknown>;
}

// A run's download pack (ADR 0037): whether it is made, how large it is, and
// the sources whose results it leaves out. A refusal says why and when to
// try again (app/src/agents/runs/packs.py).
export interface PackStatus {
  run: string;
  state: "none" | "building" | "ready" | "refused" | "failed";
  bytes?: number;
  name?: string;
  map?: boolean;
  left?: { name: string; link: string }[];
  refusals?: NonNullable<Ended["refusals"]>;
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

  // Asks for a way through the places, in order. The places go in the body:
  // an address may be logged.
  async way(run: string, token: string, places: readonly Position[], mode: Mode): Promise<Way> {
    const response = await this.call(`/runs/${encodeURIComponent(run)}/way`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ places, mode }),
    });
    return this.json<Way>(response);
  }

  // Looks a place up by its name, which goes in the body too.
  async places(run: string, token: string, name: string): Promise<Found> {
    const response = await this.call(`/runs/${encodeURIComponent(run)}/places`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
    return this.json<Found>(response);
  }

  // Deletes the run from the service now: its plan, briefing, events and
  // token (ADR 0039).
  async delete(run: string, token: string): Promise<void> {
    await this.call(`/runs/${encodeURIComponent(run)}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
  }

  // Asks for the run's pack. The session is sent only to be counted.
  async askForPack(run: string, token: string, session: string): Promise<PackStatus> {
    const response = await this.call(`/runs/${encodeURIComponent(run)}/pack`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ session }),
    });
    return this.json<PackStatus>(response);
  }

  async pack(run: string, token: string): Promise<PackStatus> {
    const response = await this.call(`/runs/${encodeURIComponent(run)}/pack`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    return this.json<PackStatus>(response);
  }

  // The pack itself. A link cannot carry the token, so the app fetches the
  // file and hands it to the browser to save.
  async packFile(run: string, token: string): Promise<Blob> {
    const response = await this.call(`/runs/${encodeURIComponent(run)}/pack.zip`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!(response.headers.get("Content-Type") ?? "").includes("application/zip")) {
      throw new Unexpected(`the api answered with ${response.headers.get("Content-Type") ?? "no type"}`);
    }
    try {
      return await response.blob();
    } catch {
      throw new Unreachable("the download stopped part way");
    }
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

// The token of a deleted run is no use, so it is not kept.
export function forget(storage: Pick<Storage, "getItem" | "setItem">, run: string): void {
  const runs = held(storage);
  delete runs[run];
  storage.setItem(RUNS_KEY, JSON.stringify(runs));
}

function held(storage: Pick<Storage, "getItem">): Record<string, string> {
  try {
    const parsed: unknown = JSON.parse(storage.getItem(RUNS_KEY) ?? "{}");
    return parsed !== null && typeof parsed === "object" ? (parsed as Record<string, string>) : {};
  } catch {
    return {};
  }
}
