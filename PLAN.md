# Plan

## Goal

Deploy one LangGraph multi-agent application to AWS, Google Cloud and Azure, from one codebase and one set of charts. Give each cloud its own Kafka cluster, and connect the three with a MirrorMaker 2 mesh that copies shared topics, so that each cloud has the global view of agent activity while running on its own.

The application is a planning aid ([0016](docs/adr/0016-the-application-plan-risk-briefings.md)). It takes a plan for travel, camping, an event, a mission or an emergency response, checks government and NGO sources for the destination, the way in and the way out, and returns a briefing: a verdict set by policy, the findings behind it, an emergency plan, a map and downloads. It has a public web interface, with voice to come, and runs in all three clouds.

## Approach

Reuse what `../multi-cloud` proved: OpenTofu with a bootstrap layer, a module and a stack per cloud, state in each cloud's own storage, CI that checks and plans but never applies, and one identity per workload. Change what this project needs changed: Kubernetes instead of serverless containers, Strimzi for Kafka and MM2, and Helm for everything inside the clusters.

Decisions are recorded as ADRs in [docs/adr/](docs/adr/README.md). This file keeps the current state, a short table of decisions linking to them, risks, phases and open decisions. The phase sections record what was done and found at the time; the rest is kept current.

## Progress

Updated 2026-12-15. Phases are described under [Phases](#phases). A phase is **built** when it works on one machine with a stand-in for each cloud part, and **done** when its test passes in the clouds. Plan numbers are the order of work within a phase; GitHub numbers are the pull requests that carried it.

| Phase | Name | State | GitHub pull requests |
| --- | --- | --- | --- |
| 0 | Design and skeleton | Done | None: committed before pull requests were used |
| 1 | Networks and clusters | Done: applied and verified, then torn down | #1, #2 |
| 2 | Kafka in each cloud | Not started | |
| 3 | The mesh | Not started | |
| 4 | The app in the clouds | Not started | |
| 5 | State and models | Not started | |
| 6 | Observability | Not started | |
| 7 | Contracts and policy, offline | Done, 2026-12-10 | #6 to #12, #14, #15 |
| 8 | Sources | In progress again from 2026-12-16, at plan pull request 7c | #16 to #19, #22 to #26, #29, #47 |
| 9 | The assessment graph | Built on one machine, 2026-12-13. Done waits for phases 2 to 6 | #30 (ADR 0044), #31 to #37 |
| 10 | Routes and storage | Not started | |
| 11 | Web | In progress, on one machine. The manual checklist waits for a redesign of the interface | #39 to #46 |
| 12 | Drills | Not started | |
| 13 | Speech | Not started. Last | |

Order of work from 2026-12-11: 9, then 11; then the project owner chooses among 10, the rest of 8, and 2 to 6; 13 last ([0044](docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md)). The rest of 8 was chosen on 2026-12-16.

**Phase 11 pull requests.**

| Plan | Contains | State | GitHub |
| --- | --- | --- | --- |
| 1 | Confirm the phase 11 ADRs; the export stage of admission | Merged | #39 |
| 2 | The web app's frame: tokens, themes, layout, the Ask screen, the checks | Merged | #40 |
| 3 | Progress and Confirm, with the map | Merged | #41 |
| 4 | The briefing, and the client's choice of cloud | Merged | #42 |
| 5 | Saved briefings and offline; ADR 0046, kept seven days | Merged | #43 |
| 6 | The download pack | Merged | #44 |
| 7 | Opening a pack offline, and the interface checks. Phase 11 built | Merged. Phase 11 is built when the manual checklist has been run | #45, then #46 (what the checklist's first part found) |

**Phase 9 pull requests.**

| Plan | Contains | State | GitHub |
| --- | --- | --- | --- |
| 1 | Confirm the phase 9 ADRs; the run's deadline as policy data; ADR 0045 | Merged | #31 |
| 2 | The policy client | Merged | #32 |
| 3 | The envelope, and placing findings in it | Merged | #33 |
| 4 | Model access and the roles | Merged | #34 |
| 5 | The graph | Merged | #35 |
| 6 | The scenario suite | Merged | #36 |
| 7 | The api and worker in one process. Phase 9 built | Merged | #37 |

**Phase 8 pull requests.**

| Plan | Contains | State | GitHub |
| --- | --- | --- | --- |
| 1 | Confirm the phase 8 ADRs | Merged | #16 |
| 2 | The source schema and the generated registry | Merged | #17 |
| 3 | The first catalogue, with its licence readings | Merged | #18 |
| 4 | The Python project | Merged | #19 |
| 5 | The adapter core and the first source | Merged | #23, after #22 (access and limits) |
| 6 | Feature service and JSON sources | Merged | #24 |
| 7 | Feed sources and named areas | Merged | #25, #26, #29 |
| 7b | Hazard and weather sources: GDACS, NWS forecast, NHC outlooks; ADR 0047 | Merged | #47 |
| 7c | Work zones: Minnesota, Washington, Wisconsin; ADR 0048 | In review | |
| 7d | Sources that need a key: AirNow, NPS alerts | Not started | |
| 8 | Facility sources | Not started | |
| 9 | Baseline numbers in policy | Not started | |
| 10 | Baseline counting | Not started | |
| 11 | Checks on extracted text | Not started | |
| 12 | Close phase 8 | Not started | |

Pull requests outside a phase: #3 (`scripts/check.sh`), #4 and #5 (budget alerts), #13 (the comparison with other tools), #20 (licence), #21 (the rename to gonogo), #27 and #28 (the repository made ready to be public).

## Current state

Status snapshot, 2026-12-11:

- Phase 0 is done: the ADRs and the repository skeleton.
- Phase 1 is done: the three `bootstrap/<cloud>` layers were applied and verified, then torn down.
- Nothing is deployed. Checked on 2026-12-10: no cluster, instance, NAT gateway or reserved address in any of the three clouds. The budgets remain, and in GCP the Workload Identity pool ([bootstrap](bootstrap/README.md)). The budgets were replaced on 2026-12-13 by `gonogo-monthly` in each cloud, at 25 dollars a month, made by `scripts/set-budget.sh`; the GCP pool still carries the project's old name, `langchain-cloud` ([0042](docs/adr/0042-the-project-is-named-gonogo.md)).
- ADRs 0001 to 0009, 0015, 0041 and 0042 are Accepted; 0010 to 0014 are Proposed and are to be confirmed before their phase. 0008 and 0009 were accepted on 2026-12-11, for phase 9.
- ADRs 0016 to 0040, added 2026-12-10, define the advisory application. 0017, 0019, 0020 and 0026 to 0031 were accepted the same day, for phase 7, and 0021, 0022, 0023 and 0025 for phase 8, after each candidate source had been asked once. 0016, 0018, 0039 and 0040 were accepted on 2026-12-11 for phase 9, after the gaps the graph needs were settled in them. 0032, 0034, 0036, 0037 and 0038 were accepted on 2026-12-13 for phase 11, the same way; 0033 stays Proposed until the cloud test, and its client part is built. The rest are Proposed, and are to be confirmed before their phase. 0043, added and accepted 2026-12-11, keeps the weather zones' outlines in the repository and narrows 0021. 0044, added and accepted the same day, builds the graph and the web app on one machine next, pauses the rest of phase 8, and moves speech to a last phase, 13. 0045, added and accepted the same day, lets a local run ask the live sources by a switch, and narrows 0044. 0046, added and accepted 2026-12-15, sets the retention period 0039 left open at seven days.
- Phase 7 is done: the contracts and the policy exist, offline, and `scripts/check.sh` tests them with no cloud credentials. The plan, finding, briefing and suggested-label schemas exist, with examples ([app/schemas](app/schemas/README.md)). All seven decision points exist ([policy/](policy/README.md), [docs/policy.md](docs/policy.md)): admission, the prompt, the source plan, sufficiency, the emergency plan check, the verdict and release, each with its schemas, golden cases and tables. Every cell of every table has a test, and a completeness check fails when one does not. The values in the tables, the wording of the fixed text and the wording of the prompts are provisional. The two responder profiles are held.
- Phase 8 is in progress again, after a pause for phases 9 and 11 ([0044](docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md)). The four source ADRs are accepted. `sources/` holds the registry, one file per source, and the policy bundle's copy is generated from it ([sources](sources/README.md)). The first catalogue is set: 30 sources, 23 asked and 7 link-only, each asked source with its coverage and a licence reading dated 2026-12-10. The requirement tables name them. The app's Python project exists ([app](app/README.md)), checked by the App step of `scripts/check.sh`: a formatter, a linter, a type checker in strict mode and the tests. It follows the Python 3.13 and uv of [0009](docs/adr/0009-langgraph-app-shape.md), which is still Proposed. Its first module reads the registry and refuses one with any fault. The finding schema has the finding that is not yet placed, and holds a baseline to `Possible` at most. 21 of the 23 asked sources say how they are asked: the adapter, each address, the hosts a request may go to, how the source is asked about an area, the name of its key and the rate limit its owner states. Each address was asked once, by hand, on 2026-12-11. Two asked sources have no access: no current feed of the CDC's health alerts was found, and OpenStreetMap's facilities have no interface of the owner's. Two more wait for a key. The app can ask a source and read its answer: a client that keeps the good-client rules, a limiter and a circuit breaker, a cache and an evidence store (both in memory so far), the field map, the first resolver and a recorder. Every access pattern has its adapter: `geojson`, `json`, `xml` and `arcgis`, the last in pages over the layers of a feature service. Thirteen sources are read end to end, each with the parameters of its request and a provisional level mapping: `us-usgs-earthquakes`, `us-nws-river-gauges`, `us-nws-alerts`, `ca-travel-advice`, `uk-fcdo-travel-advice`, `us-nws-forecast` and the work zones of Minnesota, Washington and Wisconsin from recordings, and `us-nifc-wildfires`, `us-dhs-ntas` and `gdacs-alerts` from responses written by hand, since their licences do not allow a recording. `us-nhc-outlooks` is read from both: the recording holds no storm, and the records are written by hand. Ten of them name a mapper, a function for that source, or for the format the three work zone feeds share. The outline of each country is kept in `sources/shapes/`, from Natural Earth, so that a record that names a country can be placed; a source that answers with everything has the records outside the envelope set aside. The United Kingdom's advice names countries in its own words, so a code list beside the outlines says which outlines each name means, and the source is asked once for each country the envelope touches. A terrorism advisory is about the whole country, so it is placed by the source's whole coverage; the feed held no advisory when asked, and nobody has seen one arrive. A forecast is asked at up to eight points spread over the envelope, each standing for a square, and fair weather is not a finding ([0047](docs/adr/0047-forecasts-asked-at-points-on-a-fixed-grid.md)). A disaster alert is placed on the outline its source draws in an answer of its own. The Hurricane Center is asked through its map service, which draws where a storm may form and where one may go; it held neither on 2026-12-16. Most weather alerts name the zones they are about and draw nothing, so the outlines of the Weather Service's 11,651 forecast, fire weather and county zones are kept in `sources/shapes/` too, about 11 MB, built by a script from its own files ([0043](docs/adr/0043-weather-zone-outlines-kept-in-the-repository.md)). The alerts are asked about the states and marine areas whose zones the envelope touches, and a zone that is not kept is fetched. A finding's response can now come from the record, so an alert's order to evacuate reaches policy. A record that can tell nothing about a risk, such as a river gauge with no flood stage, is left out, and the briefing counts it ([0048](docs/adr/0048-records-that-give-no-level.md)). The other 8 with access have neither parameters nor mapping yet: each gets them with the adapter that reads it. The graph of phase 9 asks the sources, from recordings unless a switch says otherwise ([0045](docs/adr/0045-a-local-run-may-ask-the-live-sources.md)).
- Phase 9 is built on one machine. Its ADRs are accepted. The run's deadline is policy data, returned by admission at the plan stage, and the policy contract is at version 2. The app asks policy through one client, which checks each question and answer against the decision schemas, checks the digest and contract at start, and fails closed; its tests ask the pinned OPA with every golden case. `policy/system` erases the input from OPA's decision log and keeps its interface read-only. The envelope is built by code from the plan and policy's margins, and a finding is placed in it as on the plan, in the margin or outside, checked by the geometry suite. A route drawn by hand is timed at a speed policy assumes for its mode, which put the policy contract at version 3. The app reaches Claude through one factory, on the Anthropic API locally; each role has its prompt from policy and answers in a schema of its own, and a refusal, an answer cut short or one out of shape fails the step. The tests use a fake model that answers from recordings. The graph runs the stages in LangGraph from the request to a briefing checked against its schema, stops to ask the user for the plan, and resumes from a SQLite checkpoint; a run on one machine has the cloud `local`. The scenario suite runs nine plans through the real adapters over recorded responses, and checks each briefing exactly; three scenarios wait for sources, and no plan can reach `proceed` yet. `python -m agents serve` runs the api and the worker in one process, with a queue and a read model in memory: a run is started, followed by its events, answered and read with its token, and its events are CloudEvents checked against their schemas, with no room for free text. Done waits for the clouds of phases 2 to 6. Next: phase 11, the web app, the same way ([0044](docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md)).
- Phase 11 is under way, on one machine. Its ADRs are accepted, but for 0033's cloud part. The web app is Svelte 5 on Vite. Admission has a fourth stage, `export`, which counts a session's download packs and says how much map a pack may hold, which put the policy contract at version 4. The web app's frame is built: tokens and both themes, the layout, the Ask screen, the fixed emergency text carried from policy, the accessibility statement, and the api serving the app with a strict Content-Security-Policy. `scripts/check.sh` scans every screen with axe-core in Chromium and WebKit, in both themes, at three widths. The user confirms the plan on a map, follows the run, and reads the briefing with its map; the app and the briefings saved on the device open with no connection. Runs are deleted after seven days, which is policy data and put the contract at version 5 ([0046](docs/adr/0046-briefings-are-kept-seven-days.md)). A briefing's download pack is one zip: a tagged PDF, the routes as GPX and GeoJSON, a map extract, the briefing document and a read-me. It leaves out, and names, each source whose terms do not allow its results to be passed on. The app can be installed, and opens a pack from the device with no connection: it checks the whole briefing against its schema first, shows it with the pack's own map, and names what the pack leaves out. The manual checklist is written ([docs/accessibility-checklist.md](docs/accessibility-checklist.md)). It was run in part on 2026-12-15, and what it found is fixed. The rest waits: the project owner will redesign the interface first, and all of the checklist is run after that. Then phase 11 is built.

## Design decisions

| Decision | Choice | ADR |
| --- | --- | --- |
| Decision records | ADRs in `docs/adr/`, superseded rather than edited | [0001](docs/adr/0001-record-architecture-decisions.md) |
| Structure | multi-cloud's OpenTofu layers, state, CI and naming, prefix `gonogo` | [0002](docs/adr/0002-follow-the-multi-cloud-structure.md) |
| Runtime | EKS, GKE Standard and AKS; supersedes multi-cloud's runtime decision for this project | [0003](docs/adr/0003-run-on-managed-kubernetes-in-each-cloud.md) |
| GCP Region | `us-east1`, after GKE stockouts in `us-east5`; Vertex AI stays on the `global` endpoint | [0015](docs/adr/0015-gcp-in-us-east1.md) |
| Kafka | Strimzi in KRaft mode in each cluster, 3 dual-role nodes, mTLS, no auto-created topics | [0004](docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md) |
| Topics | `local.*` never mirrored, `shared.*` mirrored; one spec rendered into every cluster | [0005](docs/adr/0005-topic-classes-local-and-shared.md) |
| Mirroring | Full mesh, active/active, MM2 at the target, `DefaultReplicationPolicy`, filter `shared\..*` | [0006](docs/adr/0006-three-way-active-active-mm2-mesh.md) |
| Cross-cloud network | Public TLS listeners, mTLS, allowlists of fixed NAT egress IPs | [0007](docs/adr/0007-cross-cloud-connectivity.md) |
| Event format | CloudEvents structured JSON, keyed by thread id, no schema registry | [0008](docs/adr/0008-event-envelope-cloudevents-json.md) |
| App | One image, `api` and `worker` roles, graph runs in one process, Kafka around it | [0009](docs/adr/0009-langgraph-app-shape.md) |
| Agent state | CloudNativePG Postgres checkpointer per cloud; threads homed in one cloud | [0010](docs/adr/0010-agent-state-per-cloud-checkpointer.md) |
| Model | Claude via Bedrock, Vertex AI and Foundry with workload identity; Anthropic API as fallback | [0011](docs/adr/0011-model-access-claude-per-cloud.md) |
| Identity and secrets | Cluster workload identity per service account, External Secrets from each cloud's store | [0012](docs/adr/0012-identity-and-secrets.md) |
| Delivery | One image to three registries; Helm per layer by hand; OpenTofu stops at the cluster | [0013](docs/adr/0013-delivery-one-image-one-chart-manual-helm.md) |
| Observability | Prometheus metrics in each cluster, MM2 lag and certificate expiry alerts, OTel traces | [0014](docs/adr/0014-observability-baseline.md) |
| The application | A plan in, a briefing out; five activity profiles; a planning aid that never says "safe" | [0016](docs/adr/0016-the-application-plan-risk-briefings.md) |
| Plan and envelope | Destination, ingress, egress and window, widened by policy margins; geometry computed by code | [0017](docs/adr/0017-plan-model-and-assessment-envelope.md) |
| Graph | A fixed pipeline; seven domain specialists; the model extracts and explains, policy decides; a deadline from policy; a way out is never assumed open | [0018](docs/adr/0018-assessment-graph.md) |
| Findings | One record shape in CAP vocabulary; ordinal levels; native scales mapped by table | [0019](docs/adr/0019-findings-in-cap-vocabulary.md) |
| Briefing | One structured document; the page, the voice, the map and the files render from it; every outcome, including an emergency and a policy failure, carries its evidence | [0020](docs/adr/0020-briefing-contract.md) |
| Source registry | One YAML file per source under `sources/`, with tier, coverage as outlines, licence and mapping. A source with no interface, no usable terms or no area is link-only | [0021](docs/adr/0021-source-registry.md) |
| Source access | One adapter per access pattern, a named mapper where an entry is not enough, cache per cloud, raw responses kept as evidence, source health on `shared.source.status.v1` | [0022](docs/adr/0022-source-access-cache-and-evidence.md) |
| Untrusted text | Structured fields decide; tool-less extraction with verified quotes; extraction only adds findings, and never decides whether a source answered | [0023](docs/adr/0023-fetched-text-is-untrusted-data.md) |
| Weather zones | The outlines of the Weather Service's zones kept in `sources/shapes/`, built by a script; a zone not kept is fetched; alerts asked by the areas the envelope's zones are in | [0043](docs/adr/0043-weather-zone-outlines-kept-in-the-repository.md) |
| Order of work | The graph, then the web app, built on one machine with stand-ins for each cloud part; the rest of the sources paused; speech last | [0044](docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md) |
| Local sources | A local run asks the live sources when `SOURCES_LIVE=1` and a contact address are set; tests never do | [0045](docs/adr/0045-a-local-run-may-ask-the-live-sources.md) |
| Geocoding and routes | Valhalla and an open gazetteer in each cluster; closures and incidents from government road feeds | [0024](docs/adr/0024-geocoding-and-routes-on-open-data.md) |
| Baselines | Seasonal and historical context from catalogues that can be asked about an area, counted by code with numbers from policy, never from model memory | [0025](docs/adr/0025-seasonal-and-historical-baselines.md) |
| Policy engine | An OPA sidecar asked at seven fixed points; time passed in; only allowlisted built-ins; fail closed: a policy failure is a negative recommendation | [0026](docs/adr/0026-policy-engine-opa-sidecar.md) |
| Policy bundle | `policy/` built into a second image, `agents-policy`, pinned by digest; the digest on every briefing | [0027](docs/adr/0027-policy-bundle-as-a-second-image.md) |
| Prompts and guardrails | Prompts are bundle data; guardrails are rules over signals from code and a classifier; any model may suggest a negative label, and the classifier and policy still decide | [0028](docs/adr/0028-prompts-and-guardrails-as-policy.md) |
| Source requirements | Per profile, domain and lead time; "answered" is strict; the most severe current reading wins | [0029](docs/adr/0029-source-requirements-policy.md) |
| Verdicts | `proceed`, `insufficient-information`, `do-not-proceed`; default insufficient; negative evaluated first; `mission` and `emergency-response` held at insufficient | [0030](docs/adr/0030-verdict-thresholds.md) |
| Emergency planning | A required emergency plan in every briefing; an emergency in progress short-circuits the graph | [0031](docs/adr/0031-emergency-planning-policy.md) |
| Web app | A static TypeScript progressive web app in Svelte 5, built by Vite into the app image and served by the api | [0032](docs/adr/0032-web-app-served-by-the-api.md) |
| Public entry | Each cloud at its own name behind one gateway; the web app picks a healthy cloud | [0033](docs/adr/0033-public-entry-and-client-side-cloud-selection.md) |
| Users | Anonymous; a run belongs to its token; quotas in policy, download packs counted apart; a daily model-token stop per cloud | [0034](docs/adr/0034-anonymous-sessions-quotas-and-abuse-controls.md) |
| Speech | faster-whisper and Kokoro in each cluster on a `services` node pool; audio never stored | [0035](docs/adr/0035-speech-whisper-and-kokoro-in-each-cluster.md) |
| Maps | MapLibre with OpenStreetMap PMTiles from each cloud's object storage, light and dark; places marked without dragging | [0036](docs/adr/0036-maps-maplibre-and-pmtiles.md) |
| Downloads | A self-contained pack per briefing: a PDF/UA briefing, routes, a map extract capped by tiles in policy, and the source ledger | [0037](docs/adr/0037-downloads-and-offline-pack.md) |
| Interface standard | WCAG 2.2 AA as the meaning of "ADA compliant"; light and dark themes; responsive from 320 pixels | [0038](docs/adr/0038-accessible-themed-responsive-interface.md) |
| Privacy | Plans, locations and transcripts stay in the home cloud; shared events carry no user content | [0039](docs/adr/0039-privacy-and-retention.md) |
| Retention | A plan and its briefing are deleted seven days after the run started, by a period held in policy; on one machine too | [0046](docs/adr/0046-briefings-are-kept-seven-days.md) |
| Forecasts | Asked at no more than eight points on a fixed grid over the envelope's land, each standing for its square; fair weather is not a finding | [0047](docs/adr/0047-forecasts-asked-at-points-on-a-fixed-grid.md) |
| Records with no level | `Unknown` only for a record that should tell of a risk and does not; road work with no stated impact is a condition; a record that can tell nothing is left out and counted | [0048](docs/adr/0048-records-that-give-no-level.md) |
| Evaluation | Policy table tests, geometry tests, recorded scenarios, a model suite and interface checks | [0040](docs/adr/0040-evaluation-scenarios-and-policy-tests.md) |
| Licence | Apache-2.0 for code and configuration, CC BY 4.0 for documentation and diagrams; `NOTICE` sorts them | [0041](docs/adr/0041-licence-apache-2-and-cc-by-4.md) |
| Name | `gonogo`, one spelling: the resource prefix, the schema identifiers and the policy root. It was `langchain-cloud` | [0042](docs/adr/0042-the-project-is-named-gonogo.md) |

## Risks and how to handle them

| Risk | Handling |
| --- | --- |
| **Cost.** Three control planes, dedicated Kafka nodes, NAT gateways and twelve load balancers cost several hundred dollars a month per cloud if left running. | Phase 1 records a per-cloud estimate before the first apply ([cost estimate](docs/cost-estimate.md)). Budget alerts in all three clouds. Tear down between sessions; the scripts make a full rebuild routine. |
| **Brokers on the internet.** | IP allowlists, mTLS, read-only ACLs for remote users, no plaintext listener ([0007](docs/adr/0007-cross-cloud-connectivity.md)). |
| **Certificate expiry stops the mesh.** | Expiry metrics and alerts; a rotation runbook in phase 3 ([0014](docs/adr/0014-observability-baseline.md)). |
| **A mirror loop or a multi-hop chain.** | Topic class prefixes enforced by schema, and a fixed full-match filter. A phase 3 test checks that no `<alias>.<alias>.shared.*` topic ever appears. |
| **Duplicate events.** | At-least-once is assumed everywhere; consumers deduplicate by event id ([0008](docs/adr/0008-event-envelope-cloudevents-json.md)). |
| **AWS single-Region rule.** The AWS project is limited to `us-east-2`. | Everything on AWS is in `us-east-2`. Bedrock cross-Region inference profiles are an open question ([0011](docs/adr/0011-model-access-claude-per-cloud.md)). |
| **Shared accounts with multi-cloud.** | Every resource carries the `gonogo` prefix and `project` tag or label; inventory and teardown filter on it. |
| **Three Kubernetes upgrade schedules.** | Pin versions; upgrade one cloud at a time, AWS first. |
| **Advice that touches safety.** A wrong "go" can cost a life. | Policy decides the verdict, not the model. The default is "insufficient information". The app never says "safe" ([0016](docs/adr/0016-the-application-plan-risk-briefings.md), [0030](docs/adr/0030-verdict-thresholds.md)). Every change is held to recorded scenarios ([0040](docs/adr/0040-evaluation-scenarios-and-policy-tests.md)). |
| **Public, anonymous use spends the budget.** | Quotas in policy and a daily model-token stop per cloud ([0034](docs/adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)). |
| **Hostile text in a source or a request.** | Tool-less extraction, verified quotes, and a rule that extraction can only raise a severity ([0023](docs/adr/0023-fetched-text-is-untrusted-data.md)). |
| **A person's plan copied into three clouds.** | Shared events carry no user content; plans stay in the home cloud and are deleted on a schedule ([0039](docs/adr/0039-privacy-and-retention.md)). |
| **A source blocks one cloud's egress address.** | Source health is shared between clouds, and the briefing names the cloud and each source's state ([0022](docs/adr/0022-source-access-cache-and-evidence.md)). |
| **Source and map licence terms.** The three clouds' maps platforms forbid drawing their routes on another map or saving them. | Routes and maps use open data only ([0024](docs/adr/0024-geocoding-and-routes-on-open-data.md), [0036](docs/adr/0036-maps-maplibre-and-pmtiles.md)). Each source's terms are read before it joins the registry ([0021](docs/adr/0021-source-registry.md)). |
| **The `services` node pool.** Speech and routing need a larger node, on the order of $140 a month per cloud if left running. | Scale it to zero between sessions; update the cost estimate before the first apply ([0035](docs/adr/0035-speech-whisper-and-kokoro-in-each-cluster.md)). |
| **Policy differs between clouds after a hand deploy.** | The policy digest is on every briefing and run event; an alert fires when the three differ ([0027](docs/adr/0027-policy-bundle-as-a-second-image.md)). |

## Phases

0. **Design and skeleton.** Done. ADRs 0001 to 0014, the repository layout, and the conventions in CLAUDE.md.
1. **Networks and clusters.** Done. Applied and verified in all three clouds, then torn down. Found on the way: GKE could not start nodes in `us-east5`, so GCP moved to `us-east1` ([0015](docs/adr/0015-gcp-in-us-east1.md)); node types were fitted to what each account can launch; Kubernetes is pinned to 1.36 in all three. `bootstrap/<cloud>` for all three: state, registry, network with a fixed egress IP, cluster with `system`, `kafka` and `apps` node pools, CI identity. Done when `kubectl get nodes` works in all three contexts and each egress IP is an output. Confirm the cost estimate first.
2. **Kafka in each cloud.** Strimzi and a KRaft `Kafka` in each cluster, internal TLS listener, topic spec and schema, `KafkaTopic` rendering. Done when a test client in each cloud produces to and consumes from `shared.test.ping.v1`.
3. **The mesh.** External listeners with allowlists, `KafkaUser mm2-<target>` on each source, `sync-mm2-certs.sh`, `KafkaMirrorMaker2` in each cloud. Done when a record produced to `shared.test.ping.v1` in each cloud appears as `<alias>.shared.test.ping.v1` in the other two, no doubly prefixed topic exists, and the rotation runbook has been run once.
4. **The app.** `app/` with the supervisor graph, api and worker; image push to three registries; `charts/agents`. Confirm 0008 and 0009 first, and 0016, 0018 and 0039, which change what events may carry. Done when a run started in each cloud is visible in the read model of all three.
5. **State and models.** CloudNativePG with backups; model access per cloud through workload identity. Confirm 0010 and 0011 first, including the Bedrock Region question. Done when an interrupted run survives a worker restart, and each cloud calls Claude without an API key.
6. **Observability.** Metrics, alerts and traces. Confirm 0014 first. Done when stopping one MM2 flow raises its alert.

Phases 7 to 13 build the advisory application. Phases 7 to 9 and 11 are built on one machine, with a stand-in for each cloud part, and are done when their test passes in the clouds. From 2026-12-11 the order of work is 9, then 11; the project owner then chooses among 10, the rest of 8, and 2 to 6; 13 comes last ([0044](docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md)).

7. **Contracts and policy, offline.** Done, on 2026-12-10. Schemas for the plan, the finding and the briefing; `policy/` with its seven decision points, and their tests in `scripts/check.sh`. 0017, 0019, 0020 and 0026 to 0031 were confirmed first, after the gaps the build needs were settled in them. Every threshold and requirement table has a passing test for each cell, and a completeness check fails when one does not. The values in the tables are provisional.
8. **Sources.** `sources/` with its schema, the adapters, recorded fixtures and baselines. 0021, 0022, 0023 and 0025 were confirmed first, on 2026-12-10. The order within the phase: how each source is asked (written, for 21 of 23); then, one access pattern at a time, the adapter, the parameters of its requests, the level mappings and a recording of each source it reads; then the baselines; then the script that asks every source once. It is built offline, like phase 7: built when every registered source has its licence read and answers in `scripts/check.sh` from a recording. Done when every registered source also answers from each cloud's egress address or is recorded as blocked. That last check needs the networks of phase 1, so it waits until they are next applied. Paused on 2026-12-11 after seven sources, and taken up again on 2026-12-16. Still to come after the three hazard and weather sources: the other sources, the facility sources, the baselines, the checks on extracted text and the script that asks every source once ([0044](docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md)).
9. **The assessment graph.** Built on one machine on 2026-12-13. The pipeline run locally against fixtures, with the scenario suite, and the api and worker in one process. 0008, 0009, 0016, 0018, 0039 and 0040 were confirmed first, on 2026-12-11. Built when a fixture plan runs end to end on one machine, with OPA local, a fake model in the tests and recordings for sources; the step that extracts findings from free text waits for phase 8's checks on extracted text. Done when one fixture plan gives the same verdict and policy digest in all three clouds, and stopping OPA or blocking a required source gives the fail-closed outcome.
10. **Routes and storage.** The `services` node pool, the router and gazetteer, the evidence, tile and download buckets. Confirm 0024 first, and update the cost estimate. Done when a route with an alternate is returned in each cloud and no shared event carries user content.
11. **Web.** Public entry, anonymous sessions and quotas, maps and downloads. 0032, 0034, 0036, 0037 and 0038 were confirmed first, on 2026-12-13; 0033 waits for the cloud test, with its client part built. Built before phase 10, on one machine against the local graph: the user marks each place on the map and draws each route, and no microphone is offered. Done when every screen passes the interface checks in both themes at phone, tablet and desktop widths, the manual checklist has been run once, and a downloaded pack opens offline.
12. **Drills.** Done when four drills have been run: the injection set, a source outage, a cloud outage and a policy digest mismatch.
13. **Speech.** Built last ([0044](docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md)). Confirm 0035 first. Done when a spoken request yields a briefing in each cloud.

## Open decisions

- Node sizes and the cost estimate per cloud (phase 1). Drafted in [docs/cost-estimate.md](docs/cost-estimate.md); confirm before the first apply.
- A shared custom root CA instead of per-flow certificate copies ([0007](docs/adr/0007-cross-cloud-connectivity.md)).
- Whether Bedrock in AWS can use cross-Region inference profiles, given the single-Region rule ([0011](docs/adr/0011-model-access-claude-per-cloud.md)).
- Where metrics and traces are stored and viewed ([0014](docs/adr/0014-observability-baseline.md)).
- Whether event payloads carry full agent outputs or references to object storage ([0008](docs/adr/0008-event-envelope-cloudevents-json.md)).
- Whether to share code with multi-cloud or keep copying ([0002](docs/adr/0002-follow-the-multi-cloud-structure.md)).
- The name, `gonogo`, is decided ([0042](docs/adr/0042-the-project-is-named-gonogo.md)). The GitHub repository and the local directory are renamed. Still to do by hand: remove the three old budgets and the old Workload Identity pool, and run `scripts/set-budget.sh` again in each cloud. A search of the trademark registers is open, with how the name is written for a person.

For the advisory application:

- The domain name, where its DNS is hosted, and how a first visit finds a healthy cloud ([0033](docs/adr/0033-public-entry-and-client-side-cloud-selection.md)).
- Which phase follows the rest of phase 8: routes or the clouds ([0044](docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md)). Until the sources and facilities come back, no plan can get `proceed`.
- The speed assumed on a route with no travel time: 40 km/h by car, 10 by bicycle, 3 on foot, in every profile. Low on purpose, so the window opens earlier. First values, the project owner's to set ([0017](docs/adr/0017-plan-model-and-assessment-envelope.md)).
- The run's deadline, 120 seconds from the start of the fan-out, and each role's `effort`. First values, the project owner's to set ([0018](docs/adr/0018-assessment-graph.md)).
- A model key for running the app on one machine, held in `.env` and never committed. The tests need none ([0044](docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md)).
- The size and cost of the `services` node pool, against budgets of $25 a month ([0035](docs/adr/0035-speech-whisper-and-kokoro-in-each-cluster.md)).
- The speech server image: the candidate has one maintainer and no stable release in a year ([0035](docs/adr/0035-speech-whisper-and-kokoro-in-each-cluster.md)).
- A challenge for anonymous users, on top of quotas ([0034](docs/adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)).
- Coverage beyond the United States in the first source catalogue ([0021](docs/adr/0021-source-registry.md)).
- How a briefing shows many small conditions from one source. On 2026-12-17 a trip from Madison to Milwaukee met 141 of Wisconsin's road events, 25 of them detours, which are left out. One from Seattle to Leavenworth met 92 of Washington's. Each is a condition with its own turn-back trigger. They could be grouped, or one project counted once ([0048](docs/adr/0048-records-that-give-no-level.md)).
- The levels of road work. A road with all lanes closed is a closure and `Severe`, so it blocks a plan that uses it. A closed ramp and a work zone with no stated impact are `Moderate`, and the rest `Minor`. All are `Likely`. Provisional ([sources](sources/README.md)).
- A plan that crosses a state's border has no work zone feed, though the part in each state could be asked about. A state's feed covers a plan only when the state holds all of it ([0021](docs/adr/0021-source-registry.md)). Duluth, beside Wisconsin, is such a place.
- Whether storm and flood seasons need a summary built from the bulk record, since no catalogue answers about an area ([0025](docs/adr/0025-seasonal-and-historical-baselines.md)).
- The licence readings of the first catalogue, each the project owner's to confirm ([sources](sources/README.md)). Six rest on less than a plain grant: FEMA's data is for statistical research or a reporting record, AirNow asks that its web services not feed a database, GDACS says its alerts are not for decisions without confirmation, and the terms of the wildfire data, of the terrorism advisories and of the open shelters grant nothing in words.
- The Department of State's travel advisories. Its copyright page refuses automated requests, so its terms are unread and the source is link-only. A person reads the page; until then the advisories domain rests on the United Kingdom's and Canada's advice, at tier 2 ([0021](docs/adr/0021-source-registry.md)).
- The CDC's health alerts. Every profile requires `us-cdc-health-alerts` for health when a plan is near its date, and on 2026-12-11 no current feed of it was found: one feed holds nothing, and the other holds nothing later than 2018. Either a person finds the interface, or the source becomes link-only and the health rows of the requirement tables change ([sources](sources/README.md), [0029](docs/adr/0029-source-requirements-policy.md)).
- Where facilities come from. OpenStreetMap's owner offers no interface that answers about an area. The hospital data refused a client under each of three names made for this project, and gives a street address with no position; the national structures data has a layer of hospitals with positions. The open shelters' terms are still in doubt. All are settled when the facility sources are built ([0031](docs/adr/0031-emergency-planning-policy.md)).
- Keys for AirNow and the National Park Service. Each is asked for by a person, and held as `AIRNOW_API_KEY` and `NPS_API_KEY` ([0012](docs/adr/0012-identity-and-secrets.md)). Until then the two sources' answers are unread. AirNow's limit is on pages that need the account.
- The levels of Canada's travel advice. Its four levels are `Minor`, `Moderate`, `Severe` and `Extreme` in order. A country flagged as having a region with advice of its own is put one level higher, because the file gives neither the region nor its level. Urgency is `Immediate` and certainty `Likely`. Provisional ([sources](sources/README.md)).
- The levels of the United Kingdom's travel advice. No warning is `Minor`. A warning against all but essential travel to parts of a country is `Moderate`, and to the whole country `Severe`. A warning against all travel to parts is `Severe`, and to the whole country `Extreme`. All but essential travel to the whole country with all travel to parts is `Extreme`. The page does not say which parts. Urgency is `Immediate` and certainty `Likely`, as for Canada's. Provisional ([sources](sources/README.md)).
- The places the United Kingdom's advice is taken to cover. Its 226 pages are tied to the outlines by hand, a name only where the page names the place. Nineteen outlines have no page of their own and are left out of the source's coverage: home, the Crown Dependencies, and places such as Puerto Rico, Greenland, Svalbard and the Vatican that the advice for another country may speak of. Whether a page covers such a place is a reading of the page, and the project owner's to make ([sources/shapes](sources/shapes/README.md)).
- The levels of a terrorism advisory. An elevated threat is `Severe` and `Expected`, an imminent threat `Extreme` and `Immediate`, both `Likely`, and each is placed on the whole country: the locations an advisory lists in words are not read. The feed held no advisory on 2026-12-11, so the mapping rests on the Department's description of the feed and is tested on a response written by hand. Provisional ([sources](sources/README.md)).
- The levels of a weather alert. Each alert's own severity, urgency, certainty and response are passed on as they are, and the category is fixed at `Met`, which every alert asked for on 2026-12-11 had. A response the entry has no row for leaves the source not reached. Provisional ([sources](sources/README.md)).
- How often the weather zones are rebuilt. The Weather Service changes them a few times a year and announces each set weeks ahead. Until the script is run, each new zone an alert names is a further request. The outlines are simplified to about a kilometre, so a plan near a zone's border may be given that zone's alerts too ([0043](docs/adr/0043-weather-zone-outlines-kept-in-the-repository.md)).
- The outlines of the countries. They are Natural Earth's at 1:50m, rounded to a hundred metres, so a plan within a few kilometres of a border may be given both countries' advice. Somaliland is drawn in Somalia and Northern Cyprus in Cyprus, as the places whose advice applies there. Whether that scale and those two choices stand is the project owner's to say ([sources/shapes](sources/shapes/README.md)).
- The levels of a wildfire. The first mapping is by size alone: below 100 acres `Minor`, below 1,000 `Moderate`, below 10,000 `Severe`, the rest `Extreme`. A prescribed fire is banded like any other, and every fire in the current layers is treated as burning now. A third of the incidents report no size and are `Unknown`. A fire with a perimeter is two findings, a point and an outline. Provisional, and the project owner's to set ([sources](sources/README.md)).
- The levels of a river gauge. `action` and no flooding are `Minor`, minor flooding `Moderate`, moderate `Severe`, major `Extreme`. Only the observed category is read; the forecast is not. A gauge with no flood stage is left out and counted, and one with no current reading is `Unknown` ([0048](docs/adr/0048-records-that-give-no-level.md)).
- The levels of a forecast. Each of the Weather Service's 34 icon codes has a level or is quiet. The codes do not say how much, so only a tornado or a hurricane is `Extreme`, and only a blizzard or a tropical storm `Severe`; snow, ice, thunder, dust, smoke, heat and cold are `Moderate`; rain, wind, fog and haze `Minor`. A chance below 60% is `Possible`, and the rest `Likely`. Wind speed is not read. Provisional ([sources](sources/README.md)).
- How a briefing says that a source answered for part of a plan. A forecast that reaches some of a plan's days says nothing of the rest, and the briefing does not say so ([0047](docs/adr/0047-forecasts-asked-at-points-on-a-fixed-grid.md)).
- The levels of a disaster alert, and which are asked for. GDACS is asked for its orange and red alerts of the last 14 days. Orange is `Severe` and red `Extreme`, a drought one level lower, and all are `Possible`, since the terms call each alert an automatic estimate. Green alerts are left out: there were at least 500 in two weeks. The service is slow, from under a second to over 36 for one answer, so it is sometimes not reached.
- The levels of a tropical storm. A place where one may form, and a depression, are `Moderate`, a tropical storm `Severe` and a hurricane `Extreme`. Being in the cone a storm's centre may take is `Possible`. The types of storm are from common use, since the Center's own pages refused automated requests, and nobody has seen a record arrive.
- The levels of an earthquake, and which ones are asked for. The first mapping asks for magnitude 2.5 and above, calls one below 5 `Minor`, below 6 `Moderate`, below 7 `Severe` and the rest `Extreme`, and places it as a point. How far the shaking reaches is not in it, so a strong earthquake just outside the box around a plan is not found. All of it is provisional, and the project owner's to set ([0019](docs/adr/0019-findings-in-cap-vocabulary.md), [sources](sources/README.md)).
- The numbers the app keeps to as a client, and where they are held: the time limit, the retries, the share of a stated limit it uses, the gap where none is stated, and when it stops asking a source that fails. First values, in code, in `app/src/agents/sources/manners.py`. They should or could move to the policy bundle as data read from OPA, so that a change to one is reviewed as policy, shows in the policy digest and needs no new image: the app is meant to hold no thresholds ([0026](docs/adr/0026-policy-engine-opa-sidecar.md), [0027](docs/adr/0027-policy-bundle-as-a-second-image.md)). The other place is the chart's values ([0013](docs/adr/0013-delivery-one-image-one-chart-manual-helm.md)). A new ADR decides, before the app first asks a source from a cluster ([0022](docs/adr/0022-source-access-cache-and-evidence.md)).
- Roads. No source speaks for the roads of the whole country, so no requirement row relies on one: access and traffic never fails a plan, and the states' road pages are a link. Whether a plan may get `proceed` on that footing is the project owner's to decide ([0029](docs/adr/0029-source-requirements-policy.md)).
- A source that speaks only for sites inside its coverage: park alerts outside a park, river gauges where there is no gauge. Its silence there is not a clean result, and coverage as countries and states cannot say so ([0021](docs/adr/0021-source-registry.md)). It must be settled before the park alerts are read (plan pull request 7d): an answer from any source of access and traffic lets the way out be reported open, and a park's says nothing of the roads outside it.
- What `do-not-proceed` means for the `emergency-response` and `mission` profiles, whose teams go towards hazards. Both are held at `insufficient-information` until a new ADR decides ([0030](docs/adr/0030-verdict-thresholds.md)).
- The retention period for plans and briefings ([0039](docs/adr/0039-privacy-and-retention.md)).
- Whether to commission an outside accessibility audit before the app is opened to the public ([0038](docs/adr/0038-accessible-themed-responsive-interface.md)).
- Who may approve a change to policy, given that the repository cannot enforce review ([0040](docs/adr/0040-evaluation-scenarios-and-policy-tests.md)).
- The values in the policy tables, and the wording of the fixed text and the prompts. All are first drafts from phase 7, and are the project owner's to set before the app is opened to the public ([policy/README.md](policy/README.md)).
- What the app does when a decision returns its default for an input the app believed valid. The cautious reading is to treat it as no answer ([docs/policy.md](docs/policy.md)).
- The smaller models for the extraction and classifier roles are bounded by the same Bedrock Region question ([0011](docs/adr/0011-model-access-claude-per-cloud.md)).
