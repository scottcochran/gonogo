<!--
  MapView: the map (ADR 0036). MapLibre draws the OpenStreetMap basemap from
  a PMTiles file the api serves, in the light or dark Protomaps style to match
  the theme, with the plan's own marks and routes on top. A crosshair sits at
  the centre: the user moves the map, by keyboard, touch or mouse, and the
  screen reads the centre to mark a place. Nothing needs a drag (WCAG 2.5.7).

  The map is never the only way to learn something: the screen that uses it
  lists every mark and route in text beside it. With no basemap the marks and
  routes are drawn on a plain background, and the map says so.
-->
<script lang="ts" module>
  import * as maplibregl from "maplibre-gl";
  import { PMTiles, Protocol } from "pmtiles";
  // MapLibre looks for its worker beside its own module, which a bundle
  // moves; Vite builds the worker as its own file, from this origin.
  import worker from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
  import type { Position } from "../generated/plan";

  export interface Marked {
    id: string;
    label: string;
    at: Position;
  }

  export interface Routed {
    id: string;
    label: string;
    coordinates: Position[];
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
    start,
    zoom = 12,
  }: { label: string; marks?: Marked[]; routes?: Routed[]; start?: Position; zoom?: number } = $props();

  // With no place to start from, the map shows the region the basemap
  // covers, or with none, the contiguous United States.
  const NOWHERE: [Position, Position] = [
    [-125, 24],
    [-66, 50],
  ];

  const BASEMAP = "/tiles/basemap.pmtiles";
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
    if (basemap !== "shown") return base;
    return {
      ...base,
      sprite: `${origin}/map/sprites/${flavour}`,
      sources: {
        protomaps: {
          type: "vector",
          url: `pmtiles://${origin}${BASEMAP}`,
          attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        },
      },
      layers: layers("protomaps", namedFlavor(flavour), { lang: "en" }),
    };
  }

  function overlay(): void {
    if (map === undefined || !ready) return;
    const accent = token("--color-accent");
    const ground = token("--color-background");
    const text = token("--color-text");
    const lines: FeatureCollection = {
      type: "FeatureCollection",
      features: routes
        .filter((each) => each.coordinates.length >= 2)
        .map((each) => ({
          type: "Feature",
          properties: { id: each.id },
          geometry: { type: "LineString", coordinates: each.coordinates },
        })),
    };
    const points: FeatureCollection = {
      type: "FeatureCollection",
      features: marks.map((each) => ({
        type: "Feature",
        properties: { id: each.id, label: each.label },
        geometry: { type: "Point", coordinates: each.at },
      })),
    };
    const routeSource = map.getSource("plan-routes") as maplibregl.GeoJSONSource | undefined;
    const markSource = map.getSource("plan-marks") as maplibregl.GeoJSONSource | undefined;
    drawn = lines.features.length + points.features.length;
    if (routeSource !== undefined && markSource !== undefined) {
      routeSource.setData(lines);
      markSource.setData(points);
      return;
    }
    map.addSource("plan-routes", { type: "geojson", data: lines });
    map.addSource("plan-marks", { type: "geojson", data: points });
    map.addLayer({
      id: "plan-route-casing",
      type: "line",
      source: "plan-routes",
      paint: { "line-color": ground, "line-width": 7 },
      layout: { "line-cap": "round", "line-join": "round" },
    });
    map.addLayer({
      id: "plan-route",
      type: "line",
      source: "plan-routes",
      paint: { "line-color": accent, "line-width": 4, "line-dasharray": [2, 1] },
      layout: { "line-cap": "round", "line-join": "round" },
    });
    map.addLayer({
      id: "plan-mark",
      type: "circle",
      source: "plan-marks",
      paint: { "circle-radius": 7, "circle-color": accent, "circle-stroke-color": ground, "circle-stroke-width": 3 },
    });
    map.addLayer({
      id: "plan-mark-label",
      type: "symbol",
      source: "plan-marks",
      layout: {
        "text-field": ["get", "label"],
        "text-font": ["Noto Sans Medium"],
        "text-size": 13,
        "text-offset": [0, 1.2],
        "text-anchor": "top",
        // The plan's own names are never hidden by the basemap's.
        "text-allow-overlap": true,
        "text-ignore-placement": true,
      },
      paint: { "text-color": text, "text-halo-color": ground, "text-halo-width": 2 },
    });
  }

  function restyle(): void {
    if (map === undefined) return;
    ready = false;
    // A whole new style, not a diff: a diff drops the plan's own sources
    // without a style.load to draw them again.
    map.setStyle(style(), { diff: false });
  }

  // The region the basemap covers, from its header.
  async function covered(handler: Protocol): Promise<[Position, Position] | undefined> {
    try {
      const archive = new PMTiles(`${location.origin}${BASEMAP}`);
      handler.add(archive);
      const header = await archive.getHeader();
      return [
        [header.minLon, header.minLat],
        [header.maxLon, header.maxLat],
      ];
    } catch {
      return undefined;
    }
  }

  onMount(async () => {
    const handler = register();
    let region: [Position, Position] = NOWHERE;
    try {
      const probe = await fetch(BASEMAP, { headers: { Range: "bytes=0-1" } });
      basemap = probe.ok ? "shown" : "missing";
    } catch {
      basemap = "missing";
    }
    if (basemap === "shown") region = (await covered(handler)) ?? NOWHERE;
    if (container === undefined) return;
    const where = start === undefined ? { bounds: region } : { center: start, zoom };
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
  });

  $effect(() => {
    // Read both, so the overlay follows any change to them.
    void marks.length;
    void routes.map((each) => each.coordinates.length);
    overlay();
  });
</script>

<div class="frame" data-drawn={drawn}>
  <div class="map" bind:this={container}></div>
  <div class="crosshair" aria-hidden="true"></div>
</div>
{#if basemap === "missing"}
  <p class="hint">The base map is not available, so the marks and routes are drawn on a plain background.</p>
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
