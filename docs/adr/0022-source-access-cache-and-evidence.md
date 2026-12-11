# 0022. Source access: adapters, cache, evidence and shared source status

- Status: Accepted
- Date: 2026-12-10

## Context

The registry ([0021](0021-source-registry.md)) says which sources exist. Something has to call them, and several facts constrain how:

- Sources publish in a few common shapes: CAP or Atom feeds, GeoJSON, ArcGIS feature services, plain JSON.
- Many are free public services with stated rate limits and a required identifying header.
- Every call from a cloud leaves through that cloud's one fixed egress address ([0007](0007-cross-cloud-connectivity.md)). A source can throttle or block one cloud and not the others.
- A briefing must be able to show, later, exactly what a source said ([0020](0020-briefing-contract.md)).
- Shared topics carry events, not bulk data ([0006](0006-three-way-active-active-mm2-mesh.md)), and nothing about a user ([0039](0039-privacy-and-retention.md)).

Before this ADR was accepted, the candidate sources were each asked once, on 2026-12-10. Four things they showed are written into the decision:

- An answer with nothing in it is a real answer, and each source gives it its own way: a collection with no features, a list with no storms, a count of zero, an element with no children.
- A failure can arrive with a success status. One service answered a bad query with HTTP 200 and an error in the body.
- Levels are often numbers, or sit inside text: a magnitude, an area burned, "Level 3" in a title.
- One answer is often not the whole answer: a second page, a second request for the forecast, a zone whose outline is a separate fetch.

## Decision

**One adapter per access pattern, not per source.** An adapter knows a protocol. The registry entry supplies the address, the query shape and the mapping.

**The entry maps what it can, and a named mapper maps the rest.** The entry fills each part of a finding in one of four ways:

| Way | Example |
| --- | --- |
| A fixed value | Every record of this source is of kind `closure` |
| A field | The headline is the record's `headline` |
| A field with a table | An alert level of `Orange` is severity `Severe` |
| A field with bands of numbers | A magnitude from 6 to 7 is severity `Severe` |

Times are read in one of a fixed list of formats, and areas in one of the ways [0021](0021-source-registry.md) lists. There is no language of paths, patterns or conditions in an entry. A source whose fields need more than this has a named mapper: one function for that source, tested on a recording of it. The level tables stay in the entry either way ([0019](0019-findings-in-cap-vocabulary.md)), so they can be reviewed like policy. Most sources of a known pattern still need no code.

**A value the table does not have maps to `Unknown`,** and is counted. It is never guessed. A test requires every value in every recording to have a row.

**An adapter is asked about an envelope.** It is given the entry, the envelope's geometry ([0017](0017-plan-model-and-assessment-envelope.md)), a time window and the current time. The entry says how the source is asked about an area: by a box, by a point, by the codes of the states or countries the envelope touches, or not at all, in which case the whole feed is fetched and the records outside are set aside.

**It returns findings that are not yet placed.** Each record becomes a finding ([0019](0019-findings-in-cap-vocabulary.md)) with everything except where it stands against the plan. Placing it in the envelope is done afterwards, by the same code for every source ([0017](0017-plan-model-and-assessment-envelope.md)).

**Fetch on demand, cache per cloud.** A source is called when a run needs it. Results are cached in Postgres ([0010](0010-agent-state-per-cloud-checkpointer.md)), and a cached result keeps its original `fetched` time. The cache key is the source's id and the request in a canonical form. A result older than the entry's maximum age is not thrown away at once. It is returned with its age, and policy marks it `stale`: it can still support a negative verdict, and never a positive one ([0029](0029-source-requirements-policy.md)).

**Be a good client.**

- One rate limiter per source per cloud, set below the source's stated limit.
- A circuit breaker per source: after repeated failures the source is marked `unreachable` for a period and not called.
- A time budget per source and one for the whole fan-out, so a slow source cannot hold a run. Retries are bounded.
- A limit on the size of a response.
- Calls go only to the hosts the entry lists. A redirect to any other host is not followed.
- An identifying header naming the project and a contact address. The address is read from the environment, as `SOURCES_CONTACT`. In a cluster it is filled from the secret store ([0012](0012-identity-and-secrets.md)); on a workstation, from the untracked `.env`. It is never in the repository, and nothing is sent without it.
- Keys, where a source needs one, come through External Secrets ([0012](0012-identity-and-secrets.md)).

**Every result carries the facts that policy turns into a status** ([0029](0029-source-requirements-policy.md)): whether the source covers the envelope, whether it was reached, when the result was fetched, and whether it reported findings or positively reported none. Policy names the status: `answered`, `empty`, `stale`, `unreachable` or `not-covered`.

**Reached means the whole answer arrived and was understood.** The body decides, not the status code. A source is not reached when:

| What happened | Why it is not an answer |
| --- | --- |
| An error, a timeout, a refused connection | Nothing was said |
| A success status with an error in the body | The same |
| A body that does not parse, or was cut off at the size limit | Part of an answer is not an answer |
| A further page, or a second request the answer needs, that failed | The same |
| A record whose area could not be resolved ([0021](0021-source-registry.md)) | A warning that cannot be placed would be lost |

**A source is reported as having nothing only when its response says so.** Each entry states what that looks like for its source. A failed call never is. Code sets this fact from the records alone; nothing a model extracts from text ([0023](0023-fetched-text-is-untrusted-data.md)) can change whether a source answered or what it reported.

**Raw responses are kept as evidence.** Each response is written to object storage under `<source id>/<SHA-256 of the body>`, with an extension for its type, and each finding points to it ([0019](0019-findings-in-cap-vocabulary.md)). A response fetched on the way to an answer, such as the outline of a zone, is evidence too.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Evidence store | S3 bucket | Cloud Storage bucket | Blob Storage container |
| Access | The worker's workload identity ([0012](0012-identity-and-secrets.md)) | The same | The same |

**Recorded responses are the tests' sources** ([0040](0040-evaluation-scenarios-and-policy-tests.md)). The tests never call a source. A recording is committed only where the source's licence allows redistribution ([0021](0021-source-registry.md)); otherwise the test uses a response written by hand in the same shape. A recording holds no request header and no key.

**One script asks every source once** and reports each as reached, blocked or waiting for a key. Run from a cloud, it is the check that the cloud's egress address is not refused.

**Each cloud publishes source health, not source content.**

| Topic | Producer | Consumer |
| --- | --- | --- |
| `shared.source.status.v1` | worker | api in every cloud (group `<cloud>.agents.source-status`) |

A `source.status.changed.v1` event carries the source id, the new state, and the time of the last success. The state is `reachable` or `unreachable`: `stale` and `not-covered` are facts about one run, not about the source. The event carries no query and no result. With the other clouds' copies, each cloud can tell "this source is down" from "this source is refusing us", and the web app can say so.

**There is no cross-cloud fetching.** A cloud that cannot reach a source does not ask another cloud to fetch for it. That would be the cross-cloud request routing [0009](0009-langgraph-app-shape.md) rules out.

## Consequences

- Most new sources are a registry file and a mapping table. Some are a registry file, a table and one function.
- Verdicts can differ by cloud when a source blocks one address. The status events make that visible instead of mysterious, and the briefing names the cloud ([0020](0020-briefing-contract.md)).
- The evidence buckets grow. They hold public data only, so retention is a cost question.
- The worker's identity gains write access to one bucket per cloud ([0012](0012-identity-and-secrets.md)).
- This settles [0008](0008-event-envelope-cloudevents-json.md)'s open question for this domain: events carry references and states, never payloads.
- A source that names its areas makes several calls for one answer, and any of them failing fails the answer. That is stricter than dropping the record, and it is the cautious way round.
- A source whose licence forbids redistribution is tested on a response nobody recorded. A change in its format is then found by the script that asks it, not by a test.

## Decided against

- **Scheduled ingestion of every feed into a local store.** Fresh data without waiting, but it calls every source all day for an app that may serve a few runs, and a torn-down sandbox would start empty anyway. Revisit for the few feeds that are small, global and slow to query.
- **Sharing fetched results across clouds on a topic.** Bulk data on the mesh, and one cloud's stale copy could be served by another as its own.
- **One adapter per source.** Dozens of near-identical clients.
- **Keeping only the parsed finding.** There would be nothing to check a disputed mapping against.
- **A mapping language in the entry.** Paths, patterns and conditions would map every source with no code, but they are code that no test runner or type checker sees. A named function is plainer.
- **A cache keyed by map tile.** It would hit more often than the exact request. [0017](0017-plan-model-and-assessment-envelope.md) leaves cells until lookups are slow.
- **Dropping a record that cannot be placed.** The answer would look whole, and the record dropped might be the warning.

## Open questions

- Whether a source that blocks one cloud's address should make that cloud refuse the profile, or only report the gap.
- How long past its maximum age a cached result is kept.
- Evidence bucket retention ([0039](0039-privacy-and-retention.md)).

## References

- [0005](0005-topic-classes-local-and-shared.md), [0006](0006-three-way-active-active-mm2-mesh.md), [0007](0007-cross-cloud-connectivity.md), [0012](0012-identity-and-secrets.md), [0021](0021-source-registry.md), [0029](0029-source-requirements-policy.md)
