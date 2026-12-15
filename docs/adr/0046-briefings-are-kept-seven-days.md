# 0046. Plans and briefings are kept seven days

- Status: Accepted
- Date: 2026-12-15

## Context

[0039](0039-privacy-and-retention.md) keeps a plan, its envelope, the findings matched to it and its briefing in the home cloud for "the retention period, then deleted". It leaves the period open, with seven days as the starting point. It also says the web app tells the user what is kept and for how long before the first request is sent. [0032](0032-web-app-served-by-the-api.md) has the briefing screen say that the service deletes its own copy on a schedule.

Nothing sets the period yet, and nothing deletes. On one machine the checkpoints stay in SQLite until someone removes the file. The web app cannot state a period that the service does not keep.

The app reads every number that limits a run from policy, by OPA ([0026](0026-policy-engine-opa-sidecar.md)). The web app carries what it must show with no connection from the built bundle, and a check fails if its copy differs ([0032](0032-web-app-served-by-the-api.md)).

## Decision

**The retention period is seven days.** A run's plan, checkpoints, events and briefing, and its download files ([0037](0037-downloads-and-offline-pack.md)), are deleted seven days after the run started.

**The period is policy data:** `limits.retention.days` in the bundle. The app reads it from OPA at start, beside the digest and the contract version, and the web app carries it in `src/generated/policy.json`. The words and the deletion use one number. The app now depends on a value the bundle must hold, so the policy contract is at version 5.

**The api deletes on one machine too.** A sweep runs at start and then every hour. It deletes every run older than the period: its checkpoints, its events, its token and its counts, as a deletion by the holder of the token does. A run's age comes from its id, a UUID version 7, which holds the time it was made ([0010](0010-agent-state-per-cloud-checkpointer.md)).

| | Local | AWS | GCP | Azure |
| --- | --- | --- | --- | --- |
| What deletes | The sweep in the api | A job in the cluster | A job in the cluster | A job in the cluster |
| What it deletes from | SQLite and memory | Postgres and the download bucket | Postgres and the download bucket | Postgres and the download bucket |

The jobs in the clouds wait for the cloud test.

**The web app says so.** Before the first request: the service keeps the plan and its briefing for seven days, then deletes them, and the user can delete them sooner. On the briefing screen: the date the service will delete its copy, a way to delete it now, and a way to save a copy on the device, which the service's deletion does not touch.

## Consequences

- What the app says about retention is true on one machine as well as in the clouds.
- A briefing is gone from the service a week after the run started, whether or not it was read. A user who needs it later saves it or downloads the pack ([0037](0037-downloads-and-offline-pack.md)).
- A run that waits for its plan for more than seven days is deleted with the rest. That is the period, not a fault.
- A sweep that cannot read the period deletes nothing and says so. It does not fall back to a number in code.
- Changing the period is a policy change, reviewed as policy is ([0040](0040-evaluation-scenarios-and-policy-tests.md)), and the web app's copy changes with it.

## Decided against

- **Counting from when the briefing was made.** A run that waits for the user would hold its plan longer. The start of the run is in its id and needs no lookup.
- **Holding the period in code.** The app and the web app would each need their own copy, and the check that keeps policy the one source of fixed numbers would not see it.
- **Stating the period without deleting on one machine.** The app would say something untrue wherever it is run locally.
- **A period chosen by the user.** It adds a setting for little gain, and an anonymous user cannot be held to a longer one ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)).

## Open questions

- Whether evidence kept for a run follows the same period. It stays with [0039](0039-privacy-and-retention.md)'s open question on evidence buckets.

## References

- [0010](0010-agent-state-per-cloud-checkpointer.md), [0026](0026-policy-engine-opa-sidecar.md), [0032](0032-web-app-served-by-the-api.md), [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md), [0037](0037-downloads-and-offline-pack.md), [0039](0039-privacy-and-retention.md), [0040](0040-evaluation-scenarios-and-policy-tests.md)
- RFC 9562: UUID version 7
