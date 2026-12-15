// clouds.ts: the clouds this copy of the app can reach (ADR 0033). The web
// app is the load balancer: it starts a run in its current cloud, offers the
// next one when that cloud does not answer, and follows a run in the cloud
// its thread id names, since only that cloud can continue it (ADR 0010).
//
// The list is built into the app. On one machine it has one entry, local,
// at the origin that served the app (ADR 0044). The three clouds' addresses
// are added for the cloud test.

export type Alias = "aws" | "gcp" | "azure" | "local";

export interface Cloud {
  alias: Alias;
  // An address with no path, or "" for the origin that served the app.
  base: string;
}

export const CLOUDS: readonly Cloud[] = [{ alias: "local", base: "" }];

// How each is named in a sentence: "kept in AWS", "kept on this machine".
export const WHERE: Record<Alias, string> = {
  aws: "in AWS",
  gcp: "in Google Cloud",
  azure: "in Azure",
  local: "on this machine",
};

// A thread id starts with its cloud (ADR 0010, 0045).
export function home(run: string): Alias | undefined {
  const alias = /^(aws|gcp|azure|local)-/.exec(run)?.[1];
  return alias as Alias | undefined;
}

// The cloud a run lives in, if this copy of the app knows it.
export function cloudOf(run: string, clouds: readonly Cloud[] = CLOUDS): Cloud | undefined {
  const alias = home(run);
  return clouds.find((each) => each.alias === alias);
}

// The cloud that served the app, or the first in the list.
export function current(clouds: readonly Cloud[] = CLOUDS, origin = globalThis.location?.origin ?? ""): Cloud {
  const served = clouds.find((each) => each.base === "" || each.base === origin);
  const found = served ?? clouds[0];
  if (found === undefined) throw new Error("the app was built with no clouds");
  return found;
}

// The cloud to offer when a start in this one got no answer: the next in
// the list, round to the first, and never the same one.
export function next(after: Cloud, clouds: readonly Cloud[] = CLOUDS): Cloud | undefined {
  const at = clouds.findIndex((each) => each.alias === after.alias);
  if (clouds.length < 2 || at === -1) return undefined;
  return clouds[(at + 1) % clouds.length];
}
