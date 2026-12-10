# 0022. Source access: adapters, cache, evidence and shared source status

- Status: Proposed
- Date: 2026-12-10

## Context

The registry ([0021](0021-source-registry.md)) says which sources exist. Something has to call them, and several facts constrain how:

- Sources publish in a few common shapes: CAP or Atom feeds, GeoJSON, ArcGIS feature services, plain JSON.
- Many are free public services with stated rate limits and a required identifying header.
- Every call from a cloud leaves through that cloud's one fixed egress address ([0007](0007-cross-cloud-connectivity.md)). A source can throttle or block one cloud and not the others.
- A briefing must be able to show, later, exactly what a source said ([0020](0020-briefing-contract.md)).
- Shared topics carry events, not bulk data ([0006](0006-three-way-active-active-mm2-mesh.md)), and nothing about a user ([0039](0039-privacy-and-retention.md)).

## Decision

**One adapter per access pattern, not per source.** An adapter knows a protocol. The registry entry supplies the address, the query shape and the mapping. Adding a source of a known pattern needs no code.

**Fetch on demand, cache per cloud.** A source is called when a run needs it. Results are cached in Postgres ([0010](0010-agent-state-per-cloud-checkpointer.md)) by source, area and time, and a cached result keeps its original `fetched` time. A result older than the entry's `max_age` is not thrown away at once. It is returned with its age, and policy marks it `stale`: it can still support a negative verdict, and never a positive one ([0029](0029-source-requirements-policy.md)).

**Be a good client.**

- One rate limiter per source per cloud, set below the source's stated limit.
- A circuit breaker per source: after repeated failures the source is marked `unreachable` for a period and not called.
- A time budget per source and one for the whole fan-out, so a slow source cannot hold a run.
- An identifying header naming the project and a contact address. The address comes from the secret store, not from the repository.
- Keys, where a source needs one, come through External Secrets ([0012](0012-identity-and-secrets.md)).

**Every result carries the facts that policy turns into a status** ([0029](0029-source-requirements-policy.md)): whether the source covers the envelope, whether it was reached, when the result was fetched, and whether it reported findings or positively reported none. Policy names the status: `answered`, `empty`, `stale`, `unreachable` or `not-covered`. A source is reported as having nothing only when its response says so. A failed call never is.

**Raw responses are kept as evidence.** Each response is written to object storage with its hash, and each finding points to it ([0019](0019-findings-in-cap-vocabulary.md)).

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Evidence store | S3 bucket | Cloud Storage bucket | Blob Storage container |
| Access | The worker's workload identity ([0012](0012-identity-and-secrets.md)) | The same | The same |

**Each cloud publishes source health, not source content.**

| Topic | Producer | Consumer |
| --- | --- | --- |
| `shared.source.status.v1` | worker | api in every cloud (group `<cloud>.agents.source-status`) |

A `source.status.changed.v1` event carries the source id, the new state, and the time of the last success. It carries no query and no result. With the other clouds' copies, each cloud can tell "this source is down" from "this source is refusing us", and the web app can say so.

**There is no cross-cloud fetching.** A cloud that cannot reach a source does not ask another cloud to fetch for it. That would be the cross-cloud request routing [0009](0009-langgraph-app-shape.md) rules out.

## Consequences

- Most new sources are a registry file and a mapping table.
- Verdicts can differ by cloud when a source blocks one address. The status events make that visible instead of mysterious, and the briefing names the cloud ([0020](0020-briefing-contract.md)).
- The evidence buckets grow. They hold public data only, so retention is a cost question.
- The worker's identity gains write access to one bucket per cloud ([0012](0012-identity-and-secrets.md)).
- This settles [0008](0008-event-envelope-cloudevents-json.md)'s open question for this domain: events carry references and states, never payloads.

## Decided against

- **Scheduled ingestion of every feed into a local store.** Fresh data without waiting, but it calls every source all day for an app that may serve a few runs, and a torn-down sandbox would start empty anyway. Revisit for the few feeds that are small, global and slow to query.
- **Sharing fetched results across clouds on a topic.** Bulk data on the mesh, and one cloud's stale copy could be served by another as its own.
- **One adapter per source.** Dozens of near-identical clients.
- **Keeping only the parsed finding.** There would be nothing to check a disputed mapping against.

## Open questions

- Whether a source that blocks one cloud's address should make that cloud refuse the profile, or only report the gap.
- The cache key's spatial part: exact envelope, or a tile, which hits more often ([0017](0017-plan-model-and-assessment-envelope.md)).
- How long past its `max_age` a cached result is kept.
- Evidence bucket retention ([0039](0039-privacy-and-retention.md)).

## References

- [0005](0005-topic-classes-local-and-shared.md), [0006](0006-three-way-active-active-mm2-mesh.md), [0007](0007-cross-cloud-connectivity.md), [0012](0012-identity-and-secrets.md), [0021](0021-source-registry.md), [0029](0029-source-requirements-policy.md)
