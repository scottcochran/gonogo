<!--
  MapView: the map (ADR 0036). MapLibre draws the OpenStreetMap basemap from
  a PMTiles file, in the light or dark Protomaps style to match the theme,
  with marks, routes and areas from the plan or the briefing on top. The file
  is the one the api serves, or the extract in a download pack opened from
  the device, which needs no connection (ADR 0037). On the Confirm screen a crosshair sits at the centre: the user moves
  the map, by keyboard, touch or mouse, and the screen reads the centre to
  mark a place. Nothing needs a drag (WCAG 2.5.7).

  Severity is drawn by line pattern and label as well as colour, and each
  kind of route has its own pattern (ADR 0036, 0038). The map is never the
  only way to learn something: the screen that uses it lists every mark,
  route and area in text. With no basemap they are drawn on a plain
  background, and the map says so.
-->
<script lang="ts" module>
  import * as maplibregl from "maplibre-gl";
  import { PMTiles, Protocol, type RangeResponse, type Source } from "pmtiles";
  // MapLibre looks for its worker beside its own module, which a bundle
  // moves; Vite builds the worker as its own file, from this origin.
  import worker from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
  import type { Geometry } from "geojson";
  import type { Position } from "../generated/plan";
  import { COLOURS, EDGES, LINES, type Line, type Tone } from "../lib/drawing";
  export type { Tone };

  export interface Marked {
    id: string;
    label: string;
    at: Position;
    // A place in the plan, or an emergency point.
    tone?: "plan" | "facility";
  }

  export interface Routed {
    id: string;
    label: string;
    coordinates: Position[];
    tone?: Line;
  }

  export interface Shaded {
    id: string;
    label: string;
    geometry: Geometry;
    // The area assessed, a gap in phone coverage, or a finding's severity.
    tone: Tone;
  }

  // One handler for pmtiles:// addresses, for every map on the page.
  let protocol: Protocol | undefined;
  function register(): Protocol {
    if (protocol !== undefined) return protocol;
    protocol = new Protocol();
    maplibregl.setWorkerUrl(worker);
    maplibregl.addProtocol("pmtiles", protocol.tile);
    return protocol;
  }

  // A basemap file on the device, read a piece at a time. Each has a name of
  // its own, because what was read is remembered by name.
  let packs = 0;
  function held(file: Blob): Source {
    packs += 1;
    const name = `pack-${packs}`;
    return {
      getKey: () => name,
      getBytes: async (offset, length): Promise<RangeResponse> => ({
        data: await file.slice(offset, offset + length).arrayBuffer(),
      }),
    };
  }
</script>

<script lang="ts">
  import { layers, namedFlavor } from "@protomaps/basemaps";
  import type { FeatureCollection } from "geojson";
  import "maplibre-gl/dist/maplibre-gl.css";
  import { onDestroy, onMount } from "svelte";

  let {
    label,
    marks = [],
    routes = [],
    areas = [],
    start,
    bounds,
    zoom = 12,
    crosshair = true,
    from = "service",
  }: {
    label: string;
    marks?: Marked[];
    routes?: Routed[];
    areas?: Shaded[];
    start?: Position;
    // Where to open, when the screen knows what it shows.
    bounds?: [Position, Position] | undefined;
    zoom?: number;
    crosshair?: boolean;
    // Where the basemap is: the service, a file on the device, or nowhere.
    from?: Blob | "service" | "none";
  } = $props();

  // With no place to start from, the map shows the region the basemap
  // covers, or with none, the contiguous United States.
  const NOWHERE: [Position, Position] = [
    [-125, 24],
    [-66, 50],
  ];

  const BASEMAP = "/tiles/basemap.pmtiles";
  // The basemap, once it is known to be there.
  let archive: PMTiles | undefined;
  let container: HTMLDivElement | undefined = $state();
  let map: maplibregl.Map | undefined;
  // Whether the current style has loaded. isStyleLoaded() is false too
  // while tiles or the sprite load, which is most of the time a map moves.
  let ready = false;
  // How many of the plan's marks and routes were last drawn, for the tests.
  let drawn = $state(0);
  let basemap = $state<"checking" | "shown" | "missing">("checking");
  let observer: MutationObserver | undefined;
  let scheme: MediaQueryList | undefined;

  export function centre(): Position {
    const at = map?.getCenter() ?? { lng: start?.[0] ?? 0, lat: start?.[1] ?? 0 };
    return [Math.round(at.lng * 1e6) / 1e6, Math.round(at.lat * 1e6) / 1e6];
  }

  export function show(at: Position): void {
    map?.easeTo({ center: at, zoom: Math.max(map.getZoom(), 12), duration: 0 });
  }

  // Shows a whole line.
  export function frame(line: readonly Position[]): void {
    const [first] = line;
    if (first === undefined) return;
    const box = line.reduce((all, at) => all.extend(at), new maplibregl.LngLatBounds(first, first));
    map?.fitBounds(box, { padding: 48, maxZoom: 14, duration: 0 });
  }

  function dark(): boolean {
    const chosen = document.documentElement.dataset.theme;
    return chosen === "dark" || (chosen !== "light" && matchMedia("(prefers-color-scheme: dark)").matches);
  }

  // A token's colour in the current theme, as MapLibre needs it.
  function token(name: string): string {
    const probe = document.createElement("span");
    probe.style.color = `var(${name})`;
    probe.hidden = true;
    document.body.append(probe);
    const colour = getComputedStyle(probe).color;
    probe.remove();
    return colour;
  }

  function style(): maplibregl.StyleSpecification {
    const flavour = dark() ? "dark" : "light";
    const origin = location.origin;
    const base: maplibregl.StyleSpecification = {
      version: 8,
      glyphs: `${origin}/map/fonts/{fontstack}/{range}.pbf`,
      sources: {},
      layers: [{ id: "background", type: "background", paint: { "background-color": token("--color-surface") } }],
    };
    if (basemap !== "shown" || archive === undefined) return base;
    return {
      ...base,
      sprite: `${origin}/map/sprites/${flavour}`,
      sources: {
        protomaps: {
          type: "vector",
          url: `pmtiles://${archive.source.getKey()}`,
          attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        },
      },
      layers: layers("protomaps", namedFlavor(flavour), { lang: "en" }),
    };
  }

  // The colour each tone is drawn in, from the theme's tokens.
  function colours(): Record<keyof typeof COLOURS, string> {
    return Object.fromEntries(Object.entries(COLOURS).map(([name, each]) => [name, token(each)])) as Record<
      keyof typeof COLOURS,
      string
    >;
  }

  function collection(features: FeatureCollection["features"]): FeatureCollection {
    return { type: "FeatureCollection", features };
  }

  // Sets a source's data, or adds the source when the style is new.
  function put(id: string, data: FeatureCollection): boolean {
    const source = map?.getSource(id) as maplibregl.GeoJSONSource | undefined;
    if (source === undefined) {
      map?.addSource(id, { type: "geojson", data });
      return false;
    }
    source.setData(data);
    return true;
  }

  function overlay(): void {
    if (map === undefined || !ready) return;
    const tint = colours();
    const ground = token("--color-background");
    const text = token("--color-text");
    const shapes = collection(
      areas.map((each) => ({
        type: "Feature",
        properties: { id: each.id, label: each.label, tone: each.tone },
        geometry: each.geometry,
      })),
    );
    const lines = collection(
      routes
        .filter((each) => each.coordinates.length >= 2)
        .map((each) => ({
          type: "Feature",
          properties: { id: each.id, label: each.label, tone: each.tone ?? "plan" },
          geometry: { type: "LineString", coordinates: each.coordinates },
        })),
    );
    const points = collection(
      marks.map((each) => ({
        type: "Feature",
        properties: { id: each.id, label: each.label, tone: each.tone ?? "plan" },
        geometry: { type: "Point", coordinates: each.at },
      })),
    );
    drawn = shapes.features.length + lines.features.length + points.features.length;
    const had = put("plan-areas", shapes);
    put("plan-routes", lines);
    put("plan-marks", points);
    if (had) return;

    const tone = ["get", "tone"] as maplibregl.ExpressionSpecification;
    const by = (fallback: string): maplibregl.ExpressionSpecification =>
      ["match", tone, ...Object.entries(tint).flat(), fallback] as unknown as maplibregl.ExpressionSpecification;
    // A Multi* geometry may be reported by either name.
    const kind = (...names: string[]): maplibregl.ExpressionSpecification => [
      "in",
      ["geometry-type"],
      ["literal", names],
    ];
    const polygon = kind("Polygon", "MultiPolygon");
    const line = kind("LineString", "MultiLineString");
    const point = kind("Point", "MultiPoint");
    // The map's own names are placed before the basemap's, which give way to
    // them. Where two of its own would overlap, the later one is left out
    // rather than drawn over the first: every name is in the text as well.
    const labelled = (more: maplibregl.SymbolLayerSpecification["layout"] = {}) => ({
      "text-field": ["get", "label"] as maplibregl.ExpressionSpecification,
      "text-font": ["Noto Sans Medium"],
      "text-size": 12,
      "text-max-width": 9,
      ...more,
    });
    const halo = { "text-color": text, "text-halo-color": ground, "text-halo-width": 2 };

    map.addLayer({
      id: "plan-area-fill",
      type: "fill",
      source: "plan-areas",
      filter: polygon,
      paint: { "fill-color": by(tint.Unknown), "fill-opacity": ["match", tone, "envelope", 0.04, 0.1] },
    });
    // One layer for each edge, since a dash pattern is set per layer.
    for (const [name, edge] of Object.entries(EDGES)) {
      map.addLayer({
        id: `plan-area-edge-${name}`,
        type: "line",
        source: "plan-areas",
        filter: ["all", ["==", tone, name], ["any", polygon, line]],
        paint: {
          "line-color": tint[name as Tone],
          "line-width": edge.width,
          ...(edge.dash === undefined ? {} : { "line-dasharray": edge.dash }),
        },
      });
    }
    map.addLayer({
      id: "plan-area-point",
      type: "circle",
      source: "plan-areas",
      filter: point,
      paint: { "circle-radius": 6, "circle-color": by(tint.Unknown), "circle-stroke-color": ground, "circle-stroke-width": 2 },
    });
    map.addLayer({
      id: "plan-route-casing",
      type: "line",
      source: "plan-routes",
      paint: { "line-color": ground, "line-width": 7 },
      layout: { "line-cap": "round", "line-join": "round" },
    });
    for (const [name, style] of Object.entries(LINES)) {
      map.addLayer({
        id: `plan-route-${name}`,
        type: "line",
        source: "plan-routes",
        filter: ["==", tone, name],
        paint: {
          "line-color": tint[name as keyof typeof LINES],
          "line-width": 4,
          ...(style.dash === undefined ? {} : { "line-dasharray": style.dash }),
        },
        layout: { "line-cap": "round", "line-join": "round" },
      });
    }
    map.addLayer({
      id: "plan-mark",
      type: "circle",
      source: "plan-marks",
      paint: { "circle-radius": 7, "circle-color": by(tint.plan), "circle-stroke-color": ground, "circle-stroke-width": 3 },
    });
    map.addLayer({
      id: "plan-area-label",
      type: "symbol",
      source: "plan-areas",
      filter: ["any", polygon, point],
      layout: labelled(),
      paint: halo,
    });
    map.addLayer({
      id: "plan-line-label",
      type: "symbol",
      source: "plan-areas",
      filter: line,
      layout: labelled({ "symbol-placement": "line-center" }),
      paint: halo,
    });
    map.addLayer({
      id: "plan-route-label",
      type: "symbol",
      source: "plan-routes",
      layout: labelled({ "symbol-placement": "line-center", "text-offset": [0, -1] }),
      paint: halo,
    });
    map.addLayer({
      id: "plan-mark-label",
      type: "symbol",
      source: "plan-marks",
      layout: labelled({ "text-size": 13, "text-offset": [0, 1.2], "text-anchor": "top" }),
      paint: halo,
    });
  }

  function restyle(): void {
    if (map === undefined) return;
    ready = false;
    // A whole new style, not a diff: a diff drops the plan's own sources
    // without a style.load to draw them again.
    map.setStyle(style(), { diff: false });
  }

  // Looks for the basemap. The service is asked for two bytes first, since it
  // may have no basemap; a file on the device is there to be read.
  async function look(): Promise<PMTiles | undefined> {
    if (from === "none") return undefined;
    if (from !== "service") return new PMTiles(held(from));
    try {
      const probe = await fetch(BASEMAP, { headers: { Range: "bytes=0-1" } });
      return probe.ok ? new PMTiles(`${location.origin}${BASEMAP}`) : undefined;
    } catch {
      return undefined;
    }
  }

  onMount(async () => {
    const handler = register();
    let region: [Position, Position] = NOWHERE;
    const found = await look();
    if (found !== undefined) {
      try {
        // The region the basemap covers, from its header.
        const header = await found.getHeader();
        region = [
          [header.minLon, header.minLat],
          [header.maxLon, header.maxLat],
        ];
        handler.add(found);
        archive = found;
      } catch {
        archive = undefined;
      }
    }
    basemap = archive === undefined ? "missing" : "shown";
    if (container === undefined) return;
    const where =
      start !== undefined
        ? { center: start, zoom }
        : { bounds: bounds ?? region, fitBoundsOptions: { padding: 32, maxZoom: 14 } };
    map = new maplibregl.Map({
      container,
      style: style(),
      ...where,
      attributionControl: { compact: false },
      locale: { "Map.Title": label },
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
    map.on("style.load", () => {
      ready = true;
      overlay();
    });
    // A failed tile or glyph range is handled here, not written to the
    // console: a name outside the Latin ranges draws its letters as gaps.
    map.on("error", () => undefined);
    observer = new MutationObserver(restyle);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    scheme = matchMedia("(prefers-color-scheme: dark)");
    scheme.addEventListener("change", restyle);
  });

  onDestroy(() => {
    observer?.disconnect();
    scheme?.removeEventListener("change", restyle);
    map?.remove();
    // A pack's map is let go with the screen that showed it.
    if (from !== "service" && archive !== undefined) protocol?.tiles.delete(archive.source.getKey());
  });

  $effect(() => {
    // Read both, so the overlay follows any change to them.
    void marks.length;
    void areas.length;
    void routes.map((each) => each.coordinates.length);
    overlay();
  });
</script>

<div class="frame" data-drawn={drawn}>
  <div class="map" bind:this={container}></div>
  {#if crosshair}
    <div class="crosshair" aria-hidden="true"></div>
  {/if}
</div>
{#if basemap === "missing"}
  <p class="hint">
    {from === "service" ? "The base map is not available" : "This pack has no base map that can be read"}, so what the map
    shows is drawn on a plain background.
  </p>
{/if}

<style>
  .frame {
    position: relative;
    width: 100%;
    height: clamp(16rem, 55vh, 30rem);
    border: var(--border-width) solid var(--color-border);
    border-radius: var(--radius);
    overflow: hidden;
  }

  .map {
    position: absolute;
    inset: 0;
  }

  .crosshair {
    position: absolute;
    left: 50%;
    top: 50%;
    width: 2.5rem;
    height: 2.5rem;
    margin: -1.25rem 0 0 -1.25rem;
    pointer-events: none;
    background:
      linear-gradient(var(--color-focus), var(--color-focus)) center / 3px 100% no-repeat,
      linear-gradient(var(--color-focus), var(--color-focus)) center / 100% 3px no-repeat;
    border-radius: 50%;
    outline: 2px solid var(--color-background);
    outline-offset: -1.1rem;
  }

  @media (forced-colors: active) {
    .crosshair {
      background:
        linear-gradient(CanvasText, CanvasText) center / 3px 100% no-repeat,
        linear-gradient(CanvasText, CanvasText) center / 100% 3px no-repeat;
    }
  }

  .frame :global(.maplibregl-canvas:focus-visible) {
    outline: var(--focus-width) solid var(--color-focus);
    outline-offset: calc(-1 * var(--focus-width));
  }

  .frame :global(.maplibregl-ctrl button) {
    width: var(--target-size);
    height: var(--target-size);
    min-height: 0;
    min-width: 0;
    padding: 0;
    border: 0;
    border-radius: 0;
  }
</style>
