// saved.ts: briefings saved on this device, in IndexedDB (ADR 0032). A saved
// briefing is the document as the service gave it, with how the run ended,
// so it opens with no connection and after the service has deleted its own
// copy. At most LIMIT are kept; past that the user chooses which to drop,
// and nothing is dropped without asking.
import type { Ended } from "./api";
import { FAILURE, shown, VERDICT_WORDS, type Briefing } from "./briefing";

export const LIMIT = 20;
const NAME = "gonogo";
const STORE = "briefings";

export interface Saved {
  run: string;
  saved: string;
  briefing: Briefing;
  ended?: Ended | undefined;
}

// The store is full: `held` is what it holds, for the user to choose from.
export class Full extends Error {
  override name = "Full";
  constructor(readonly held: Saved[]) {
    super(`${LIMIT} briefings are saved already`);
  }
}

function request<T>(asked: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    asked.onsuccess = () => resolve(asked.result);
    asked.onerror = () => reject(asked.error ?? new Error("IndexedDB failed"));
  });
}

function done(transaction: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error("IndexedDB failed"));
    transaction.onabort = () => reject(transaction.error ?? new Error("IndexedDB aborted"));
  });
}

export class Shelf {
  private opened: Promise<IDBDatabase> | undefined;

  constructor(private readonly factory: IDBFactory = indexedDB) {}

  private database(): Promise<IDBDatabase> {
    this.opened ??= new Promise((resolve, reject) => {
      const asked = this.factory.open(NAME, 1);
      asked.onupgradeneeded = () => asked.result.createObjectStore(STORE, { keyPath: "run" });
      asked.onsuccess = () => resolve(asked.result);
      asked.onerror = () => reject(asked.error ?? new Error("IndexedDB could not be opened"));
    });
    return this.opened;
  }

  // Newest first.
  async list(): Promise<Saved[]> {
    const database = await this.database();
    const all = await request(database.transaction(STORE).objectStore(STORE).getAll() as IDBRequest<Saved[]>);
    return all.sort((a, b) => b.saved.localeCompare(a.saved));
  }

  async get(run: string): Promise<Saved | undefined> {
    const database = await this.database();
    return request(database.transaction(STORE).objectStore(STORE).get(run) as IDBRequest<Saved | undefined>);
  }

  // Saves a briefing, replacing an earlier copy of the same run. Throws Full
  // when LIMIT others are saved; `dropping` names one to drop in its place.
  async save(entry: Saved, dropping?: string): Promise<void> {
    const database = await this.database();
    const transaction = database.transaction(STORE, "readwrite");
    const store = transaction.objectStore(STORE);
    const finished = done(transaction);
    const keys = await request(store.getAllKeys());
    const others = keys.filter((key) => key !== entry.run && key !== dropping);
    if (others.length >= LIMIT) {
      transaction.abort();
      await finished.catch(() => undefined);
      throw new Full(await this.list());
    }
    if (dropping !== undefined && dropping !== entry.run) store.delete(dropping);
    store.put(entry);
    await finished;
  }

  async remove(run: string): Promise<void> {
    const database = await this.database();
    const transaction = database.transaction(STORE, "readwrite");
    const finished = done(transaction);
    transaction.objectStore(STORE).delete(run);
    await finished;
  }
}

// A saved briefing named in a list: where, and the verdict in words.
export function label(briefing: Briefing): string {
  const name = briefing.plan?.destination[0]?.name ?? briefing.place?.name ?? "A place not named";
  const verdict = shown(briefing);
  const words =
    verdict.kind === "verdict"
      ? VERDICT_WORDS[verdict.verdict.class]
      : verdict.kind === "failure"
        ? FAILURE.word
        : briefing.outcome.kind === "emergency"
          ? "An emergency"
          : "No verdict";
  return `${name}: ${words}`;
}
