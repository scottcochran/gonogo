# 0039. Privacy and retention: plans stay in the home cloud

- Status: Accepted
- Date: 2026-12-10

## Context

A plan says where a person will be, when, and by which road. A spoken request is a recording of their voice. Users are anonymous ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)), but a plan can identify a person without a name.

The platform was designed to make agent activity visible in every cloud:

- `shared.*` topics are mirrored into all three clouds ([0006](0006-three-way-active-active-mm2-mesh.md)) and kept for the topic's retention. Kafka cannot delete one record.
- [0009](0009-langgraph-app-shape.md) publishes `agent.step.completed.v1` for every graph node on `shared.agent.run-events.v1`.
- [0008](0008-event-envelope-cloudevents-json.md) left open whether event `data` carries full agent outputs.
- [0014](0014-observability-baseline.md) puts a span on every node and model call, and leaves LangSmith as a per-environment choice.
- [0010](0010-agent-state-per-cloud-checkpointer.md) keeps every checkpoint and leaves retention open.

Taken as written, one plan would be copied into three clouds, into traces and into backups, with no way to remove it.

## Decision

**Plans, locations, transcripts and briefings stay in the home cloud.** The home cloud is the one named in the thread id ([0010](0010-agent-state-per-cloud-checkpointer.md)).

| Data | Where it may be | Kept for |
| --- | --- | --- |
| Plan, envelope, findings matched to it, briefing | Home cloud: Postgres and the download bucket | The retention period, then deleted |
| Checkpoints of the thread | Home cloud Postgres | The same period |
| Audio | Memory of the speech service only | Never stored ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md)) |
| Transcript | Part of the plan | As the plan |
| Policy decision logs | Home cloud's log service, with inputs masked ([0026](0026-policy-engine-opa-sidecar.md)) | The log service's retention |
| Raw source responses ([0022](0022-source-access-cache-and-evidence.md)) | Each cloud's evidence bucket. They hold no user data | Longer; set with the bucket |
| Postgres backups | Home cloud's backup bucket | No longer than the retention period |

**What may cross clouds.** An event on a `shared.*` topic carries only:

- the thread id and run lifecycle (started, step completed, interrupted, completed, failed);
- the step name, its duration, token counts and the model role;
- the verdict class, the profile, the policy digest ([0027](0027-policy-bundle-as-a-second-image.md)) and the ids of the sources asked.

It never carries user text, a transcript, a place name, a coordinate, a geometry, a session id or a network address. The event schemas ([0008](0008-event-envelope-cloudevents-json.md)) allow no free-text field on shared types, so the rule is checked by `scripts/check.sh`.

**Traces and logs** follow the same rule: spans and log lines carry ids, names, counts and timings, not content.

**LangSmith stays off** wherever user content flows. It may be turned on only for runs over recorded fixtures ([0040](0040-evaluation-scenarios-and-policy-tests.md)).

**Deletion.** A job in each cloud deletes threads, briefings, checkpoints and download files older than the retention period. The holder of a run's token ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)) can delete it sooner. The web app says what is kept and for how long before the first request is sent.

**This amends three Proposed ADRs for this application.** [0008](0008-event-envelope-cloudevents-json.md): event data is small and never a full output. [0009](0009-langgraph-app-shape.md): step events carry no step output. [0014](0014-observability-baseline.md): LangSmith is off for user content.

## Consequences

- Another cloud can show that a run happened, how long it took and how it ended. It cannot show what was asked. That is still the "global view of agent activity" the platform promises.
- Debugging a bad briefing means going to its home cloud.
- The download pack must be complete in itself, because the home cloud may be gone when it is read ([0037](0037-downloads-and-offline-pack.md)).
- Checkpoint retention, open in 0010, is settled for this app: the retention period.

## Decided against

- **Full step outputs on shared topics, as 0009 first implied.** Three copies of every itinerary that cannot be deleted. Revisit never for user content; it remains fine for content with no user data.
- **Encrypting user content on shared topics.** The copies still exist, and key handling across three clouds is a new problem.
- **Coarsening locations to a region on shared events.** A region plus a time and a profile can still single out a person in a quiet place. Revisit if a cross-cloud map of activity is wanted.
- **Keeping everything for debugging.** The debugging value is real, but fixtures give it without user data.

## Open questions

- The retention period. Seven days is the starting point: long enough to return to a briefing during a trip's planning, short enough to explain.
- Whether evidence buckets need their own expiry, given that source content can itself be time-limited by licence ([0021](0021-source-registry.md)).

## References

- [0006](0006-three-way-active-active-mm2-mesh.md), [0008](0008-event-envelope-cloudevents-json.md), [0009](0009-langgraph-app-shape.md), [0010](0010-agent-state-per-cloud-checkpointer.md), [0011](0011-model-access-claude-per-cloud.md), [0014](0014-observability-baseline.md)
