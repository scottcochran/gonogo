# 0024. Geocoding and routes on open data, self-hosted in each cluster

- Status: Proposed
- Date: 2026-12-10

## Context

The app assesses a destination, a way in and a way out ([0017](0017-plan-model-and-assessment-envelope.md)). That needs two things the requirement does not name: turning a place name into a position, and finding routes with alternates.

The first design used each cloud's maps platform. Their terms rule it out. The app draws routes on an open map ([0036](0036-maps-maplibre-and-pmtiles.md)) and saves them in a download ([0037](0037-downloads-and-offline-pack.md)):

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Service | Amazon Location Service | Google Maps Platform | Azure Maps |
| Drawing its routes on another map | Not allowed for HERE routes (Service Terms 82.5.b) | Not allowed: no use "with or near a non-Google Map" (Terms 3.2.3(e)) | Route results may not be displayed on a third-party map (Product Terms) |
| Saving a route | 30 days at most (82.4.a) | Export forbidden; positions cached 30 days at most | For latency only, six months at most |
| Other | Not for use "in, or association with, any hazardous environments" (82.7) | | |

OpenStreetMap data carries no such limits. Its licence asks for attribution.

## Decision

**Routes and place names come from open data, served inside each cluster.** Nothing is sent to a maps vendor.

**Routing: Valhalla.** It is MIT-licensed and reads OpenStreetMap data. One `router` Deployment per cluster runs the upstream image, pinned in `platform/versions.yaml` ([0013](0013-delivery-one-image-one-chart-manual-helm.md)), on the `services` node pool ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md)). Only the worker and the api can reach it.

| Need | How Valhalla meets it |
| --- | --- |
| Ingress and egress routes | A route request, by car or on foot |
| Alternates for the envelope | Its `alternates` option |
| An egress that avoids a hazard | Its `exclude_polygons` option, given the area of a blocking finding ([0031](0031-emergency-planning-policy.md)) |
| Travel time | An estimate from speed limits and road class. Not live traffic |

**Routing data is built once and copied.** The routing tiles are built from the United States extract outside the clusters, packed into one file, and copied to a bucket in each cloud. Each router loads the same file, so the same plan gets the same route in every cloud. The briefing records the data's date ([0020](0020-briefing-contract.md)).

**Place names: an open gazetteer in Postgres.** GeoNames (CC BY 4.0) and the USGS Geographic Names Information System (public domain) are loaded into `agents-db` ([0010](0010-agent-state-per-cloud-checkpointer.md)). A lookup returns candidates and the user picks one.

**Street addresses: the Census Bureau's geocoder,** called by the api for United States addresses. This is the one lookup that leaves the cluster, and the web app says so before it is used.

**The user always confirms on the map,** and can instead drop a pin or move the route. A misheard or ambiguous name is caught here ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md)). When the `services` pool is at zero, pins and a hand-drawn route still work.

**"Traffic", restated.** There is no open source of live congestion. Road conditions come from government feeds in the registry ([0021](0021-source-registry.md)): closures, incidents and work zones. They are findings like any other ([0019](0019-findings-in-cap-vocabulary.md)). The briefing labels travel times as estimates without traffic.

## Consequences

- Routes may be drawn on the app's own map, saved, printed and carried, with attribution to OpenStreetMap.
- A user's destination and route never leave the cluster, apart from a street address sent to the Census geocoder.
- Routing is identical in all three clouds.
- No live congestion. A briefing can say a road is closed. It cannot say a road is slow.
- Coverage starts with the United States, matching the first source catalogue. Each new region is a new tile build and gazetteer load.
- The data ages. A road built or closed after the build is wrong until the next one.
- Another service on the `services` node, with the cost noted in 0035.

## Decided against

- **Each cloud's maps platform.** See Context. Revisit only if the terms change, or if the app gives up its own map and downloads.
- **A hosted router built on open data.** Nothing to run, but a fourth vendor, a key in three secret stores, and terms not yet read. Revisit if the routing data proves too large for the node.
- **OpenStreetMap's public Nominatim server.** Its usage policy sets "an absolute maximum of 1 request per second" and rules out heavy use.
- **A full self-hosted geocoder** (Photon, Nominatim, Pelias). Their published needs for a world index are tens of gigabytes of memory. Revisit for street addresses outside the United States.
- **No router: the user draws every route.** Kept as the fallback, not the default. It offers no alternates, and alternates are what the envelope is for.

## Open questions

- **Size.** No figure is published for the disk and memory a United States routing graph needs to serve. Measure it before fixing the node size, and confirm speech and routing fit on one node.
- **Where the tiles are built.** Building needs far more memory than serving.
- The Census geocoder's terms and limits, which are not published where we could find them.
- Whether saved route geometry needs more than attribution under OpenStreetMap's licence. The licence guidance covers maps and directions, not route files.
- Valhalla does not return alternates for a time-dependent route. Whether departure time matters without traffic data.
- Historical speed data, which Valhalla can load, if an open source for it exists.

## References

- AWS Service Terms, section 82; Google Maps Platform Terms of Service and Service Specific Terms; Microsoft Product Terms, Azure Maps
- Valhalla documentation: route API reference, speeds; OpenStreetMap Foundation: Licence and Legal FAQ, Attribution Guidelines
- GeoNames; USGS Domestic Names; Census Geocoder API; Nominatim usage policy
- [0017](0017-plan-model-and-assessment-envelope.md), [0021](0021-source-registry.md), [0031](0031-emergency-planning-policy.md), [0035](0035-speech-whisper-and-kokoro-in-each-cluster.md), [0036](0036-maps-maplibre-and-pmtiles.md), [0037](0037-downloads-and-offline-pack.md)
