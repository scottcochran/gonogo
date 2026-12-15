// examples.ts: the briefing schema's own valid examples, for the tests, so
// the app is tested on what the contract allows. Outside the tree, set
// GONOGO_SCHEMAS to app/schemas.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Briefing } from "../lib/briefing";

export const SCHEMAS = process.env.GONOGO_SCHEMAS ?? join(import.meta.dirname, "../../../app/schemas");

export type Example = "assessed-proceed" | "assessed-do-not-proceed" | "emergency" | "not-assessed";

export function example(name: Example): Briefing {
  return JSON.parse(readFileSync(join(SCHEMAS, "briefing/examples/v1/valid", `${name}.json`), "utf8")) as Briefing;
}
