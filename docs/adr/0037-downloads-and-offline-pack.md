# 0037. Downloads and the offline pack

- Status: Accepted
- Date: 2026-12-10

## Context

The web app must offer "maps and relevant information for download".

The reason is practical. A briefing is read at home and needed again where there is no signal. The saved copy in the browser ([0032](0032-web-app-served-by-the-api.md)) can be cleared without warning. The cloud that made the briefing may have been torn down by then, and its copy is deleted on a schedule in any case ([0039](0039-privacy-and-retention.md)).

A downloaded file outlives everything else in the system. It will be opened days later by someone who cannot check whether it is still true.

Three earlier decisions make a full download possible. Routes and the basemap are open data, so they may be saved and passed on with attribution ([0024](0024-geocoding-and-routes-on-open-data.md), [0036](0036-maps-maplibre-and-pmtiles.md)). The briefing is one document that everything renders from ([0020](0020-briefing-contract.md)). Bulk data stays off Kafka ([0006](0006-three-way-active-active-mm2-mesh.md)).

## Decision

**One pack per briefing, built when the user asks for it.**

| File | Holds | Format |
| --- | --- | --- |
| Briefing | The verdict and conditions, findings, sources and their states. The emergency plan on a page of its own, to be printed and carried | PDF, tagged for screen readers (PDF/UA), light theme |
| Routes | Ingress, egress, alternates, and the emergency plan's points | GPX and GeoJSON |
| Map extract | The basemap for the envelope ([0017](0017-plan-model-and-assessment-envelope.md)) | PMTiles |
| Briefing data | The briefing document itself, with its schema version | JSON |
| Read me | What the pack holds, when it was made, when it stops being valid, and the attributions | Plain text |

**The pack is complete in itself.** Nothing in it needs the service. The installed web app can open a pack from the device and show the briefing and map with no connection.

**Every file says when it stops being reliable.** The generated time, the valid-until time ([0020](0020-briefing-contract.md)) and the policy digest are on every page of the PDF and in every file's metadata. The first line a reader sees is: check again before you go.

**A worker builds the pack.**

| Step | How |
| --- | --- |
| Request | The web app asks the api, with the run's token ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)) |
| Queue | The api publishes to `local.briefing.export-requests.v1`. A worker consumes it (group `<cloud>.agents.export`) |
| Build | The worker renders the files from the stored briefing and cuts the map extract |
| Store | The pack goes to the home cloud's download bucket, with an expiry no longer than the retention period ([0039](0039-privacy-and-retention.md)) |
| Fetch | The api checks the token and streams the pack from the bucket |

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Download bucket | S3 | Cloud Storage | Blob Storage |
| Written by | The worker's workload identity ([0012](0012-identity-and-secrets.md)) | The same | The same |
| Read by | The api's workload identity | The same | The same |

**Size is bounded by policy.** Admission is asked at its `export` stage for each pack ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)). It counts the session's packs, and returns the highest zoom and the most tiles an extract may hold. The extract covers the tiles that touch the envelope, and code cuts the highest zoom that keeps within the count of tiles. A large plan gets a less detailed map; a pack is never refused for its size. The web app states the size before the download starts.

**The pack is one zip file.**

**The PDF is made by WeasyPrint, as PDF/UA-1.** Its map is a drawing of the briefing's own layers, the envelope, routes, areas of findings and emergency points, with a scale and no basemap, because a server cannot draw the basemap without a browser. The zoomable map is the extract. The tests check the PDF's tags, language, title and structure; a PDF/UA checker (veraPDF) is run by hand before each release.

**On one machine** ([0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)) a queue in memory stands in for `local.briefing.export-requests.v1`, and a folder outside the repository, with the same expiry, for the download bucket. The map extract is cut from the local basemap.

**Attribution travels with the data.** OpenStreetMap's attribution is in the map extract, the PDF and the route files. Each source's required attribution ([0021](0021-source-registry.md)) is in the read-me. A source whose terms forbid redistribution appears in the pack as a link only.

## Consequences

- A user can carry the whole briefing, the emergency plan on paper, and a working map, with no dependence on this system.
- The pack holds the plan. Once downloaded, it is the user's to protect; the system's copy still expires.
- Old packs will be relied on past their date. The stamp on every page is the only defence, so it must be impossible to miss.
- Building a pack costs worker time and storage. Its quota is separate from the briefing's.
- The api streams large files. At sandbox scale that is fine; at real scale it is a reason to revisit the fetch step.

## Decided against

- **Signed links straight to the bucket.** Each cloud signs differently (presigned URLs, signed URLs, shared access signatures), and a link works for anyone who has it, without the token check. Revisit if streaming through the api becomes the bottleneck.
- **Building the pack in the browser.** A browser cannot cut the map extract, and tagged PDFs made in the browser are unreliable.
- **Building a pack for every briefing in advance.** Most are never downloaded.
- **A picture of the map only.** It cannot be zoomed or searched, and it shows one scale. Kept as an image inside the PDF, not as the map.
- **Sending the pack by email.** It needs an address, which the app does not ask for ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)).

## Open questions

- Which generator produces a tagged PDF that passes a PDF/UA checker, and how the map image inside it is drawn on the server. WeasyPrint, and a drawing of the layers without the basemap, settled in phase 11.
- The caps on extract area and detail, and so the largest pack. A count of tiles and a highest zoom, in policy, settled in phase 11. The first values are provisional.
- Whether a pack should carry a signature, so a reader can tell it has not been altered.
- KML and other formats that particular devices expect.

## References

- OpenStreetMap: copyright and licence; ISO 14289 (PDF/UA)
- [0006](0006-three-way-active-active-mm2-mesh.md), [0012](0012-identity-and-secrets.md), [0020](0020-briefing-contract.md), [0024](0024-geocoding-and-routes-on-open-data.md), [0032](0032-web-app-served-by-the-api.md), [0036](0036-maps-maplibre-and-pmtiles.md), [0038](0038-accessible-themed-responsive-interface.md), [0039](0039-privacy-and-retention.md)
