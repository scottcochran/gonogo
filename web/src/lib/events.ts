// events.ts: follows a run's events as the api sends them (ADR 0008, 0009).
// The browser's EventSource cannot send the run's token, so the stream is
// read with fetch and parsed here. The api ends the stream when the run waits
// or ends; Last-Event-ID resumes after the last event seen.
import { Refused, Unexpected } from "./api";

export const STARTED = "agent.run.started.v1";
export const STEP = "agent.run.step-completed.v1";
export const INTERRUPTED = "agent.run.interrupted.v1";
export const COMPLETED = "agent.run.completed.v1";
export const FAILED = "agent.run.failed.v1";

export interface RunEvent {
  id: string;
  type: string;
  time: string;
  data: { step?: string; ending?: string; verdict?: string; [key: string]: unknown };
}

// Server-sent events, as the HTML standard frames them: fields on lines, an
// event ended by a blank line. Only data and id are read; the type is in the
// CloudEvent itself.
export class Parser {
  private buffer = "";
  private data: string[] = [];

  push(chunk: string): RunEvent[] {
    this.buffer += chunk;
    const found: RunEvent[] = [];
    let end: number;
    while ((end = this.buffer.search(/\r\n|\r|\n/)) >= 0) {
      const line = this.buffer.slice(0, end);
      const width = this.buffer.startsWith("\r\n", end) ? 2 : 1;
      this.buffer = this.buffer.slice(end + width);
      if (line === "") {
        if (this.data.length > 0) {
          const parsed: unknown = JSON.parse(this.data.join("\n"));
          if (isEvent(parsed)) found.push(parsed);
        }
        this.data = [];
      } else if (line.startsWith("data:")) {
        this.data.push(line.slice(5).replace(/^ /, ""));
      }
    }
    return found;
  }
}

function isEvent(value: unknown): value is RunEvent {
  if (value === null || typeof value !== "object") return false;
  const event = value as Record<string, unknown>;
  return typeof event.id === "string" && typeof event.type === "string" && typeof event.data === "object";
}

export async function follow(
  url: string,
  token: string,
  after: string | undefined,
  each: (event: RunEvent) => void,
  options: { signal?: AbortSignal; send?: typeof fetch } = {},
): Promise<string | undefined> {
  const send = options.send ?? ((input, init) => fetch(input, init));
  const headers: Record<string, string> = { Authorization: `Bearer ${token}`, Accept: "text/event-stream" };
  if (after !== undefined) headers["Last-Event-ID"] = after;
  const init: RequestInit = { headers };
  if (options.signal !== undefined) init.signal = options.signal;
  const response = await send(url, init);
  // A run the service no longer holds answers 404, which the caller must
  // not take for a dropped connection (ADR 0046).
  if (!response.ok) throw new Refused(response.status);
  if (response.body === null) throw new Error("the events could not be read");
  // Anything but an event stream is another server answering in the api's place.
  if (!(response.headers.get("Content-Type") ?? "").includes("text/event-stream")) {
    throw new Unexpected(`the events came as ${response.headers.get("Content-Type") ?? "no type"}`);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  const parser = new Parser();
  let last = after;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    for (const event of parser.push(value)) {
      last = event.id;
      each(event);
    }
  }
  return last;
}
