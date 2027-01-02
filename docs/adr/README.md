# Architecture decision records

Each significant decision is one file here. Why and how: [0001](0001-record-architecture-decisions.md).

| # | Decision | Status |
| --- | --- | --- |
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-follow-the-multi-cloud-structure.md) | Follow the multi-cloud structure | Accepted; GCP Region superseded by 0015 |
| [0003](0003-run-on-managed-kubernetes-in-each-cloud.md) | Run on managed Kubernetes in each cloud | Accepted; node pool list extended by 0035 |
| [0004](0004-kafka-per-cloud-with-strimzi-kraft.md) | Kafka per cloud with Strimzi in KRaft mode | Accepted |
| [0005](0005-topic-classes-local-and-shared.md) | Topic classes: local and shared, from one spec | Accepted |
| [0006](0006-three-way-active-active-mm2-mesh.md) | Three-way active/active MirrorMaker 2 mesh | Accepted; heartbeats superseded by 0060 |
| [0007](0007-cross-cloud-connectivity.md) | Cross-cloud connectivity: public TLS listeners, mTLS and allowlists | Accepted; load balancer addresses superseded by 0058, heartbeat grants by 0060 |
| [0008](0008-event-envelope-cloudevents-json.md) | Event envelope: CloudEvents JSON, no schema registry in v1 | Accepted |
| [0009](0009-langgraph-app-shape.md) | LangGraph app shape: one image, api and worker roles | Accepted |
| [0010](0010-agent-state-per-cloud-checkpointer.md) | Agent state: a Postgres checkpointer per cloud, threads homed in one cloud | Proposed |
| [0011](0011-model-access-claude-per-cloud.md) | Model access: Claude through each cloud's own endpoint | Proposed |
| [0012](0012-identity-and-secrets.md) | Identity and secrets | Accepted; where the operators' identities live narrowed by 0059 |
| [0013](0013-delivery-one-image-one-chart-manual-helm.md) | Delivery: one image, one chart per concern, Helm applied by hand | Accepted |
| [0014](0014-observability-baseline.md) | Observability baseline | Proposed |
| [0015](0015-gcp-in-us-east1.md) | Run the GCP infrastructure in us-east1 | Accepted |
| [0016](0016-the-application-plan-risk-briefings.md) | The application: plan risk briefings | Accepted |
| [0017](0017-plan-model-and-assessment-envelope.md) | Plan model and the assessment envelope | Accepted |
| [0018](0018-assessment-graph.md) | Assessment graph: a fixed pipeline around specialist agents | Accepted |
| [0019](0019-findings-in-cap-vocabulary.md) | Findings: one record shape, CAP vocabulary | Accepted |
| [0020](0020-briefing-contract.md) | The briefing: one document, every surface renders from it | Accepted |
| [0021](0021-source-registry.md) | Source registry: one spec per source | Accepted; placing on a weather zone narrowed by 0043 |
| [0022](0022-source-access-cache-and-evidence.md) | Source access: adapters, cache, evidence and shared source status | Accepted |
| [0023](0023-fetched-text-is-untrusted-data.md) | Fetched text is untrusted data | Accepted |
| [0024](0024-geocoding-and-routes-on-open-data.md) | Geocoding and routes on open data, self-hosted in each cluster | Accepted |
| [0025](0025-seasonal-and-historical-baselines.md) | Seasonal and historical baselines | Accepted |
| [0026](0026-policy-engine-opa-sidecar.md) | Policy engine: an OPA sidecar asked at fixed decision points | Accepted |
| [0027](0027-policy-bundle-as-a-second-image.md) | Policy bundle: one versioned bundle, shipped as a second image | Accepted |
| [0028](0028-prompts-and-guardrails-as-policy.md) | Prompts and guardrails as policy | Accepted |
| [0029](0029-source-requirements-policy.md) | Source requirements: which sources must answer, and how fresh | Accepted |
| [0030](0030-verdict-thresholds.md) | Verdict thresholds: positive, insufficient information, negative | Accepted |
| [0031](0031-emergency-planning-policy.md) | Emergency planning policy | Accepted |
| [0032](0032-web-app-served-by-the-api.md) | Web app: a static progressive web app served by the api | Accepted |
| [0033](0033-public-entry-and-client-side-cloud-selection.md) | Public entry in each cloud; the client picks a cloud | Proposed; its client part built in phase 11 |
| [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md) | Anonymous sessions, quotas and abuse controls | Accepted |
| [0035](0035-speech-whisper-and-kokoro-in-each-cluster.md) | Speech: Whisper and Kokoro, self-hosted in each cluster | Proposed; deferred to phase 13 by 0044 |
| [0036](0036-maps-maplibre-and-pmtiles.md) | Maps: MapLibre with OpenStreetMap PMTiles | Accepted |
| [0037](0037-downloads-and-offline-pack.md) | Downloads and the offline pack | Accepted |
| [0038](0038-accessible-themed-responsive-interface.md) | Interface standard: WCAG 2.2 AA, light and dark themes, responsive layout | Accepted |
| [0039](0039-privacy-and-retention.md) | Privacy and retention: plans stay in the home cloud | Accepted; retention period settled by 0046 |
| [0040](0040-evaluation-scenarios-and-policy-tests.md) | Evaluation: policy tests, recorded scenarios and interface checks | Accepted |
| [0041](0041-licence-apache-2-and-cc-by-4.md) | Licence: Apache-2.0 for code, CC BY 4.0 for documentation | Accepted |
| [0042](0042-the-project-is-named-gonogo.md) | The project is named gonogo | Accepted |
| [0043](0043-weather-zone-outlines-kept-in-the-repository.md) | Weather zone outlines kept in the repository | Accepted |
| [0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md) | Build the app locally before the rest of the sources | Accepted; sources on a local run narrowed by 0045 |
| [0045](0045-a-local-run-may-ask-the-live-sources.md) | A local run may ask the live sources | Accepted |
| [0046](0046-briefings-are-kept-seven-days.md) | Plans and briefings are kept seven days | Accepted |
| [0047](0047-forecasts-asked-at-points-on-a-fixed-grid.md) | A forecast is asked at points on a fixed grid | Accepted |
| [0048](0048-records-that-give-no-level.md) | Records that give no level | Accepted |
| [0049](0049-a-source-that-speaks-only-for-sites.md) | A source that speaks only for sites | Accepted |
| [0050](0050-facilities-from-the-national-structures-data.md) | Facilities from the national structures data | Accepted |
| [0051](0051-counting-past-years-from-uneven-records.md) | Counting past years from uneven records | Accepted |
| [0052](0052-a-second-way-out-that-stands-apart.md) | A second way out that stands apart from the first | Accepted |
| [0053](0053-a-closure-on-the-road-and-the-way-round-it.md) | A closure on the road, and the way round it | Accepted |
| [0054](0054-a-place-looked-up-by-name.md) | A place looked up by name is picked by the user | Accepted |
| [0055](0055-a-plan-far-ahead-says-to-check-again.md) | A plan more than two weeks away says to check again | Accepted |
| [0056](0056-cdc-health-alerts-are-a-link.md) | The CDC's health alerts are a link, and air quality is required for health | Accepted |
| [0057](0057-what-is-happening-now-is-required-as-far-as-it-lasts.md) | What is happening now is required only as far ahead as it lasts | Accepted |
| [0058](0058-kafka-load-balancer-addresses-are-assigned.md) | Kafka's load balancer addresses are assigned by each cloud | Accepted |
| [0059](0059-operator-identities-live-in-bootstrap.md) | The platform operators' identities live in bootstrap | Accepted |
| [0060](0060-no-heartbeat-connector.md) | No heartbeat flows in the mesh | Accepted |

## How the decisions fit together

- **Platform.** 0002, 0003 and 0015 decide where things run.
- **Data plane.** 0004 to 0008: Kafka in each cloud, which topics cross clouds, how they cross, over what network, and in what format. 0058: the addresses of Kafka's load balancers. 0060: no heartbeat flows.
- **Application.** 0009 to 0011: the app, its state and its model.
- **Operations.** 0012 to 0014: identity, delivery and monitoring. 0059: where the operators' identities are made. 0039 and 0040 add privacy and evaluation. 0046 sets how long a plan and its briefing are kept.
- **Advisory application.** 0016 to 0020: what the app does, the plan and its envelope, the graph, and the two data contracts (findings and the briefing).
- **Sources.** 0021 to 0025: which sources exist, how they are read, why their text is not trusted, routes, and history. 0043: where the weather zones' outlines come from. 0047: where a forecast is asked about, for a plan that is an area. 0049: a source that speaks for some places and nowhere else. 0050: where the hospitals, shelters and stations of the emergency plan come from. 0051: how past years are counted, from records with gaps. 0052: how a second way out is found, and when it counts. 0053: when a closure is on a road, and which way round it counts. 0054: how a place is looked up by its name. 0048: what becomes of a record that gives no level.
- **Policy.** 0026 to 0031: the engine and its bundle, then one decision each for prompts and guardrails, required sources, verdict thresholds and emergency planning. 0055: what a verdict says of a plan more than two weeks away. 0056: which source health requires. 0057: how far ahead each domain's live sources are required.
- **Web.** 0032 to 0038: the web app, how it is reached in three clouds, anonymous use, speech, maps, downloads and the interface standard.
- **Order of work.** 0044: the graph and the web app are built on one machine before the rest of the sources, and speech is built last. 0045: such a run may ask the live sources, by a switch.
- **Repository.** 0041: the licences the work is offered under. 0042: its name, and every place the name is written.

A reader new to the application should start with 0016, then 0018, 0030 and 0039.

Accepted decisions were confirmed when the design was agreed, or before the phase that builds on them. Proposed decisions are the recommended default and are confirmed, changed or replaced before their phase starts (see [PLAN.md](../../PLAN.md)).

## Adding a decision

1. Copy [template.md](template.md) to `NNNN-short-title.md` with the next free number.
2. Write it with status `Proposed`.
3. Add a row to the table above in the same change.
4. When it is agreed, set the status to `Accepted`. To change an Accepted decision, write a new ADR and mark the old one `Superseded by NNNN`.
