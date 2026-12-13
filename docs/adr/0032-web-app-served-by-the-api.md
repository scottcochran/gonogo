# 0032. Web app: a static progressive web app served by the api

- Status: Accepted
- Date: 2026-12-10

## Context

The app needs a web interface with voice ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md)), maps ([0036](0036-maps-maplibre-and-pmtiles.md)) and downloads ([0037](0037-downloads-and-offline-pack.md)), running in all three clouds ([0033](0033-public-entry-and-client-side-cloud-selection.md)).

The people it serves are often about to lose their connection. A briefing read at home is needed again at a trailhead with no signal.

The platform has decided some things already. There is one app image with `api` and `worker` roles ([0009](0009-langgraph-app-shape.md)), built once and pushed to three registries ([0013](0013-delivery-one-image-one-chart-manual-helm.md)). The api streams run progress as server-sent events. OpenTofu stops at the cluster, so anything that needs per-cloud hosting outside the cluster is three more things to build.

## Decision

**A static progressive web app, in `web/`, written in TypeScript.**

**It is built in a Node stage of the app image and served by the `api` role.** The final image holds the built files. There is still one app image, and a release of the web app is a release of the api it talks to.

| Concern | Decision |
| --- | --- |
| Rendering | In the browser, from the briefing document ([0020](0020-briefing-contract.md)). The server sends data, not pages |
| Talking to the api | The endpoints in [0009](0009-langgraph-app-shape.md), with the run token ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)). Progress by server-sent events |
| Which cloud | The app knows all three addresses and chooses ([0033](0033-public-entry-and-client-side-cloud-selection.md)) |
| Offline | A service worker caches the app itself and any briefing the user saves, with its map extract ([0037](0037-downloads-and-offline-pack.md)) |
| Emergency text | The fixed emergency guidance ([0031](0031-emergency-planning-policy.md)) is part of the app, so it shows with no connection and when the service refuses a request |
| Interface standard | [0038](0038-accessible-themed-responsive-interface.md): WCAG 2.2 AA, light and dark, responsive |
| Voice | An addition. Every action works by keyboard, touch and screen |

**The screens are few.** Ask (type or speak a plan). Confirm (the plan as understood, and the route on a map). Progress (the stages of [0018](0018-assessment-graph.md) as they finish). Briefing (verdict, findings, sources, emergency plan, map). Saved briefings.

**A briefing shows its age.** Every view of a briefing shows when it was generated and when it stops being valid. A saved briefing opened after that time is marked out of date before anything else is shown.

**The component framework is Svelte 5, built by Vite.** It was chosen in phase 11 against two tests: its components can meet [0038](0038-accessible-themed-responsive-interface.md) without being fought, and the built app is small enough to load on a poor connection. Svelte compiles each component to plain DOM code with a small runtime, and its compiler warns of accessibility mistakes as the app is built. SvelteKit is not used, because nothing is rendered on a server. TypeScript is strict. The versions are exact, in `package-lock.json`, installed with `npm ci`. The image's Node stage uses Node 24, the long-term release.

**The design tokens are CSS custom properties, in one file.** No token tool: the tokens are few, and one file is the list.

**Types come from the contract.** The TypeScript types of the plan and the briefing are generated from their JSON Schemas in `app/schemas/`, so the web app cannot drift from the documents it renders.

**The fixed emergency text is generated from the policy bundle when the app is built.** Policy stays its one source ([0031](0031-emergency-planning-policy.md)), and a check fails if the app's copy differs.

**Saved briefings live in IndexedDB on the device, up to 20.** Past that the user is asked which to drop. The briefing screen offers to save it for offline use, and says that the service deletes its own copy on a schedule ([0039](0039-privacy-and-retention.md)).

**The api sends strict security headers with the app.** A Content-Security-Policy with no inline script and nothing from another origin (`worker-src blob:` for the map), no referrer, and no framing.

**On one machine** ([0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)) the api serves the built app from `web/dist`, and the app's list of clouds has one entry, `local`.

## Consequences

- No new hosting: no bucket, content delivery network or second deployment per cloud.
- The web app and the api cannot drift apart, because they ship together.
- The api pods serve static files as well as requests. At sandbox scale this costs nothing. At real scale it is the first thing to move.
- The image build needs Node as well as Python. `scripts/check.sh` gains the web app's build, type check and tests ([0040](0040-evaluation-scenarios-and-policy-tests.md)).
- A saved briefing lives in the browser's storage, which the user or the browser can clear. The download pack is the durable copy.

## Decided against

- **A server-rendered framework.** A second server runtime in every cloud, and pages that need the server to be read. Offline reading is the requirement it fails.
- **A separate `web` image and Deployment.** Two releases to keep in step for no gain at this size. Revisit when static traffic should scale apart from the api.
- **Static files in each cloud's object storage behind its content delivery network.** Fast and cheap at scale, but three hosting setups and three sets of OpenTofu ([0013](0013-delivery-one-image-one-chart-manual-helm.md)). Revisit with the item above.
- **A Python user interface toolkit** (Streamlit, Gradio, Chainlit). Quick to start, but none gives control of markup, offline use and maps to the standard [0038](0038-accessible-themed-responsive-interface.md) sets.
- **Native mobile apps.** Two more codebases and app store review. An installable web app covers the offline need.

## Open questions

- The component framework and the design token tooling. Svelte 5 on Vite, and CSS custom properties in one file, settled in phase 11.
- How much a saved briefing may store in the browser before the user is asked. Twenty briefings, settled in phase 11.
- Whether the app should prompt the user to save a briefing before they leave, given that the home cloud may be torn down ([0039](0039-privacy-and-retention.md)). It offers, on the briefing screen, and does not stop the user leaving.

## References

- [0009](0009-langgraph-app-shape.md), [0013](0013-delivery-one-image-one-chart-manual-helm.md), [0020](0020-briefing-contract.md), [0033](0033-public-entry-and-client-side-cloud-selection.md), [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md), [0038](0038-accessible-themed-responsive-interface.md)
