<!--
  BriefingMap: the briefing's layers on the basemap (ADR 0036): the area
  assessed, the routes in and out with their alternates, the areas of the
  findings by severity, gaps in phone coverage, and the emergency points.
  Everything drawn comes from the briefing. The key under the map shows
  each pattern in words; the text beside the map lists every route, finding
  and point, so the map is never the only way to learn them.
-->
<script lang="ts">
  import type { Geometry } from "geojson";
  import type { Position } from "../generated/plan";
  import MapView, { type Marked, type Routed, type Shaded } from "./MapView.svelte";
  import Swatch from "./Swatch.svelte";
  import { extent, FACILITY_WORDS, routeName, type Briefing } from "../lib/briefing";
  import { COLOURS, EDGES, LINES, type Line, type Tone } from "../lib/drawing";

  let { briefing, from = "service" }: { briefing: Briefing; from?: Blob | "service" | "none" } = $props();

  const areas: Shaded[] = $derived.by(() => {
    const shaded: Shaded[] = [];
    const envelope = briefing.envelope;
    if (envelope !== undefined) {
      for (const part of ["destination", "ingress", "egress"] as const) {
        shaded.push({ id: `envelope-${part}`, label: "", geometry: envelope[part] as Geometry, tone: "envelope" });
      }
    }
    for (const gap of briefing.emergency_plan?.communications.gaps ?? []) {
      shaded.push({ id: `gap-${shaded.length}`, label: "No phone coverage", geometry: gap.area as Geometry, tone: "gap" });
    }
    for (const finding of briefing.findings) {
      shaded.push({
        id: finding.id,
        label: `${finding.severity}: ${finding.area.name ?? finding.headline}`,
        geometry: finding.area.geometry as Geometry,
        tone: finding.severity,
      });
    }
    return shaded;
  });

  const routes: Routed[] = $derived.by(() => {
    const drawn: Routed[] = [];
    for (const leg of ["ingress", "egress"] as const) {
      const legRoutes = briefing.routes?.[leg] ?? [];
      for (const route of legRoutes) {
        const lost = "lost" in route && route.lost === true;
        drawn.push({
          id: route.id,
          label: `${routeName(leg, route, legRoutes)}${lost ? ", lost" : ""}`,
          coordinates: route.geometry.coordinates,
          tone: lost ? "lost" : route.role,
        });
      }
    }
    return drawn;
  });

  const marks: Marked[] = $derived.by(() => {
    const placed: Marked[] = [];
    const plan = briefing.plan;
    for (const [index, place] of (plan?.destination ?? []).entries()) {
      if (place.geometry?.type === "Point") {
        placed.push({ id: `destination-${index}`, label: place.name ?? "Destination", at: place.geometry.coordinates as Position });
      }
    }
    const from = plan?.ingress?.place;
    if (from?.geometry?.type === "Point") {
      placed.push({ id: "start", label: from.name ?? "Start", at: from.geometry.coordinates as Position });
    }
    const place = briefing.place;
    if (place?.geometry?.type === "Point") {
      placed.push({ id: "place", label: place.name ?? "The place", at: place.geometry.coordinates as Position });
    }
    for (const [index, facility] of (briefing.emergency_plan?.facilities ?? []).entries()) {
      placed.push({
        id: `facility-${index}`,
        label: `${FACILITY_WORDS[facility.kind]}: ${facility.name}`,
        at: facility.location.coordinates,
        tone: "facility",
      });
    }
    return placed;
  });

  // A box around one point, as on the emergency path, is widened so the
  // map shows the place among what is around it.
  const WIDEST = 0.05;
  const bounds = $derived.by(() => {
    const found = extent([
      ...areas.filter((each) => each.tone === "envelope").map((each) => each.geometry as { coordinates: unknown }),
      ...routes.map((each) => ({ coordinates: each.coordinates })),
      ...marks.map((each) => ({ coordinates: each.at })),
    ]);
    if (found === undefined) return undefined;
    const [[west, south], [east, north]] = found;
    const x = Math.max(0, WIDEST - (east - west) / 2);
    const y = Math.max(0, WIDEST - (north - south) / 2);
    return [
      [west - x, south - y],
      [east + x, north + y],
    ] as [Position, Position];
  });

  // The key lists only what this map draws.
  const LINE_WORDS: Record<Line, string> = {
    plan: "Route in the plan",
    primary: "Main way in or out",
    alternate: "Alternate way in or out",
    lost: "Way out that is lost: a closure lies on it",
  };
  const TONE_WORDS: Record<Tone, string> = {
    envelope: "Area assessed: the plan with a margin",
    gap: "No phone coverage, as a source reports",
    Extreme: "Finding of extreme severity",
    Severe: "Finding of severe severity",
    Moderate: "Finding of moderate severity",
    Minor: "Finding of minor severity",
    Unknown: "Finding of unknown severity",
  };
  const shownLines = $derived((Object.keys(LINES) as Line[]).filter((tone) => routes.some((each) => each.tone === tone)));
  const shownTones = $derived((Object.keys(EDGES) as Tone[]).filter((tone) => areas.some((each) => each.tone === tone)));
  const label = $derived(
    briefing.outcome.kind === "emergency" ? "Map of the place and what the sources reported there" : "Map of the briefing",
  );
</script>

<MapView {label} {marks} {routes} {areas} {bounds} {from} crosshair={false} />

<h3 class="key-heading" id="map-key">Key</h3>
<ul class="key" aria-labelledby="map-key">
  {#each shownTones as tone (tone)}
    <li><Swatch colour={COLOURS[tone]} dash={EDGES[tone].dash} width={EDGES[tone].width} fill />{TONE_WORDS[tone]}</li>
  {/each}
  {#each shownLines as tone (tone)}
    <li><Swatch colour={COLOURS[tone]} dash={LINES[tone].dash} width={4} />{LINE_WORDS[tone]}</li>
  {/each}
  {#if marks.some((each) => each.tone === "facility")}
    <li>
      <svg viewBox="0 0 40 16" width="40" height="16" aria-hidden="true" focusable="false">
        <circle cx="20" cy="8" r="6" style:fill="var(--color-proceed)" />
      </svg>Emergency point: hospital, shelter or staffed station
    </li>
  {/if}
</ul>
<p class="hint">Each route, finding and emergency point is also listed in words on this page.</p>

<style>
  .key-heading {
    margin-top: var(--space-3);
    font-size: var(--font-size-body);
  }

  .key {
    display: grid;
    gap: var(--space-1);
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: var(--font-size-small);
  }

  .key li {
    display: flex;
    gap: var(--space-2);
    align-items: center;
  }

  .key svg {
    flex: none;
  }
</style>
