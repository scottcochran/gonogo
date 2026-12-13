# 0036. Maps: MapLibre with OpenStreetMap PMTiles

- Status: Accepted
- Date: 2026-12-10

## Context

The web app ([0032](0032-web-app-served-by-the-api.md)) must show maps and let the user take them away ([0037](0037-downloads-and-offline-pack.md)). The map has to show what was assessed: the envelope, the routes, the areas of alerts and the emergency plan's points ([0020](0020-briefing-contract.md)).

It has to be the same in all three clouds, in a light and a dark theme ([0038](0038-accessible-themed-responsive-interface.md)), and usable with no signal.

The cloud maps platforms cannot be used for this. Their terms forbid drawing other data's routes on their maps, or theirs on another, and none allows a map to be saved ([0024](0024-geocoding-and-routes-on-open-data.md)).

Two open projects fit:

- **MapLibre GL JS** (BSD-3-Clause) draws vector maps in the browser.
- **PMTiles** holds a whole tile set in one file, read a piece at a time with HTTP range requests. No tile server is needed. Protomaps publishes daily world builds from OpenStreetMap (about 120 GB at full detail), with ready-made styles in light, dark and other flavours, and a tool that cuts a region out of a larger file.

S3, Cloud Storage and Blob Storage all serve range requests.

## Decision

**The map is MapLibre GL JS, drawing an OpenStreetMap basemap from a PMTiles file.**

**One basemap file, copied to a bucket in each cloud.** It is cut from a Protomaps build for the coverage area, which starts with the United States ([0021](0021-source-registry.md)). The same file goes to all three clouds, so the map is identical.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Tile bucket | S3 | Cloud Storage | Blob Storage |
| Read by | The api's workload identity ([0012](0012-identity-and-secrets.md)) | The same | The same |

**The api serves the tiles.** The browser asks the api for byte ranges and the api reads them from the bucket. The buckets are private. This keeps one behaviour across three storage services, whose handling of ranges, compression and cross-origin requests differs in detail.

**Two map styles, light and dark,** from the Protomaps flavours, following the app's theme ([0038](0038-accessible-themed-responsive-interface.md)). The styles' fonts and icons are built into the web app, so the browser asks no third party for anything.

**A place is marked without dragging.** A crosshair sits at the centre of the map. The user moves the map, by arrow keys, touch or mouse, and presses "Mark here". A route is drawn as a series of such marks. Coordinates can also be typed. No action needs a drag (WCAG 2.5.7).

**Everything drawn on the basemap comes from the briefing,** as GeoJSON layers:

| Layer | From |
| --- | --- |
| The envelope | [0017](0017-plan-model-and-assessment-envelope.md) |
| Ingress and egress routes, with alternates | [0024](0024-geocoding-and-routes-on-open-data.md) |
| Areas of findings, by severity | [0019](0019-findings-in-cap-vocabulary.md) |
| Hospitals, shelters and other emergency points | [0031](0031-emergency-planning-policy.md) |

Severity is shown by pattern and label as well as colour.

**The map is never the only way to learn something.** MapLibre draws to a canvas, and what it draws is not exposed to a screen reader. Every layer has a text equivalent beside the map: the routes as lists of roads and distances, the findings as a table with their places named, the emergency points with addresses. The map itself has a label and keyboard controls for moving and zooming.

**Offline.** The map extract in the download pack ([0037](0037-downloads-and-offline-pack.md)) is the same format, cut to the envelope, and the installed web app reads it from the device.

**Attribution** to OpenStreetMap is shown on the map, as its licence requires.

**On one machine** ([0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)) the api serves byte ranges of a PMTiles file named by `GONOGO_BASEMAP`, the stand-in for the bucket. `scripts/get-basemap.sh` cuts it from a Protomaps daily build for one region, after a dry run reports its size, into a folder outside the repository. The tests use a tiny extract kept in the repository and download nothing.

## Consequences

- One map, one style and one file in every cloud, with no map vendor and no tile server.
- The map can be saved and carried, which no provider's map allows.
- The basemap is a snapshot. A new road appears only when the file is rebuilt and copied again.
- Tiles pass through the api, so map use adds to its load and to each cloud's outbound data charges. At sandbox scale this is small.
- The text equivalents are extra work on every feature that draws.
- The basemap shows roads and places. It has no terrain, which backcountry users will miss.

## Decided against

- **Each cloud's own map** (Amazon Location, Google Maps, Azure Maps). Three maps, none of which may be saved or combined with open routes.
- **OpenStreetMap's public tile servers.** They are run for the project's own use and are not to be depended on by an app.
- **A tile server in each cluster.** A service to run and scale that a static file makes unnecessary.
- **Public buckets read directly by the browser.** Cheapest, and how PMTiles is usually served, but it needs public buckets, cross-origin settings and care with each storage service's quirks. Revisit with a content delivery network if map traffic outgrows the api.
- **Picture tiles instead of vector tiles.** Larger, one fixed style, and no dark theme without a second set.

## Open questions

- The size of a United States extract at full detail. It is not published. Measure it with the cutting tool's dry run before choosing how much detail to keep. `scripts/get-basemap.sh` makes that dry run for any region.
- Terrain: hillshade and contours for backcountry plans, and an open source for them.
- How often the basemap is rebuilt, and whether its date belongs on the map.
- How far the map itself can be made usable by keyboard and screen reader beyond pan and zoom ([0038](0038-accessible-themed-responsive-interface.md)).

## References

- MapLibre GL JS documentation; Protomaps documentation: PMTiles, basemap downloads and flavours, cloud storage
- OpenStreetMap Foundation: Attribution Guidelines
- [0012](0012-identity-and-secrets.md), [0020](0020-briefing-contract.md), [0024](0024-geocoding-and-routes-on-open-data.md), [0032](0032-web-app-served-by-the-api.md), [0037](0037-downloads-and-offline-pack.md), [0038](0038-accessible-themed-responsive-interface.md)
