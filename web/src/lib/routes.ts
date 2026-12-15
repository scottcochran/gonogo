// routes.ts: which screen the address names. The app routes by the part of
// the address after #, so any path the api serves opens it, and a saved copy
// works with no server (ADR 0032).

export type Route =
  | { screen: "ask" }
  | { screen: "run"; run: string }
  | { screen: "saved"; run?: string }
  | { screen: "open" }
  | { screen: "accessibility" }
  | { screen: "missing" };

// A thread id is the cloud alias and a UUID (ADR 0010, 0045).
const RUN = /^(aws|gcp|azure|local)-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export function route(hash: string): Route {
  const path = hash.replace(/^#/, "") || "/";
  if (path === "/") return { screen: "ask" };
  if (path === "/accessibility") return { screen: "accessibility" };
  if (path === "/open") return { screen: "open" };
  if (path === "/saved") return { screen: "saved" };
  const saved = /^\/saved\/([^/]+)$/.exec(path)?.[1];
  if (saved !== undefined && RUN.test(saved)) return { screen: "saved", run: saved };
  const run = /^\/runs\/([^/]+)$/.exec(path)?.[1];
  if (run !== undefined && RUN.test(run)) return { screen: "run", run };
  return { screen: "missing" };
}

export function href(target: Route): string {
  switch (target.screen) {
    case "ask":
      return "#/";
    case "open":
      return "#/open";
    case "accessibility":
      return "#/accessibility";
    case "run":
      return `#/runs/${target.run}`;
    case "saved":
      return target.run === undefined ? "#/saved" : `#/saved/${target.run}`;
    case "missing":
      return "#/";
  }
}
