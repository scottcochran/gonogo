// session.ts: the session token (ADR 0034). A random string kept on this
// device, used by the api only to count requests. It names no person.

export const KEY = "gonogo.session";

// The api accepts 16 to 128 of these characters (app/src/agents/runs/api.py).
export const PATTERN = /^[A-Za-z0-9_-]{16,128}$/;

export function fresh(
  random: (bytes: Uint8Array<ArrayBuffer>) => Uint8Array<ArrayBuffer> = (b) => crypto.getRandomValues(b),
): string {
  const bytes = random(new Uint8Array(24));
  let text = "";
  for (const byte of bytes) text += String.fromCharCode(byte);
  return btoa(text).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
}

export function session(storage: Pick<Storage, "getItem" | "setItem">): string {
  const kept = storage.getItem(KEY);
  if (kept !== null && PATTERN.test(kept)) return kept;
  const made = fresh();
  storage.setItem(KEY, made);
  return made;
}
