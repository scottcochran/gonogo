# 0016. The application: plan risk briefings

- Status: Accepted
- Date: 2026-12-10

## Context

[0009](0009-langgraph-app-shape.md) decided how the app is built and left what it does open: "The specialist set is the application's business, not this ADR's."

People planning travel, a camping trip, an event, a mission or an emergency response need to know what official sources say about three things: where they are going, the way in, and the way out, for the time they will be there. The information exists, but it is spread across many agencies and organisations. Each has its own format, its own area and its own scale of severity.

The app gives advice that touches personal safety. A wrong "go" is worse than no answer. Its users are public and anonymous ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)). The system itself is a sandbox that is torn down between sessions ([PLAN.md](../../PLAN.md)).

## Decision

**The app turns a plan into a briefing.**

| | |
| --- | --- |
| Input | A plan: a destination, a way in, a way out, a time window and an activity profile ([0017](0017-plan-model-and-assessment-envelope.md)). Typed or spoken ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md)) |
| Output | A briefing ([0020](0020-briefing-contract.md)): a verdict ([0030](0030-verdict-thresholds.md)), the findings behind it, the sources asked and how each answered, an emergency plan ([0031](0031-emergency-planning-policy.md)), a map and downloads ([0036](0036-maps-maplibre-and-pmtiles.md), [0037](0037-downloads-and-offline-pack.md)) |

**Five activity profiles.** A profile selects policy data: margins, required sources, thresholds and emergency plan contents. It never selects code.

| Profile | For |
| --- | --- |
| `travel` | A trip by road to a town, city or region |
| `camping` | Time outdoors away from services: camping, hiking, backcountry |
| `event` | A gathering at a fixed place and time |
| `mission` | An organised task by a team with a set objective, such as a survey or a delivery |
| `emergency-response` | A team going towards an incident |

The last two are held for now. Their verdict is always `insufficient-information` until their limits are designed ([0030](0030-verdict-thresholds.md)). They still get findings and an emergency plan.

**It is a planning aid.**

- It reports and cites what registered sources say. It does not predict.
- It never overrides an official order. A closure or an evacuation order is repeated as issued.
- It never says a plan is safe. A positive verdict reads: no registered source reported a reason not to go, as of a stated time.
- It is not a dispatch or operations system. A service that is torn down between sessions cannot be relied on during an incident.
- A person in immediate danger is told to contact the emergency services first, before anything else is done ([0031](0031-emergency-planning-policy.md)).

**"All available sources", restated.** No system can check every source that exists: the set is unbounded, and many sources have no interface or forbid reuse. The app checks every source in its registry ([0021](0021-source-registry.md)) that covers the plan. The briefing lists each one and how it answered. A place outside declared coverage gets "insufficient information", not silence.

## Consequences

- The specialist agents in the graph ([0018](0018-assessment-graph.md)) follow from the domains a briefing covers.
- Adding an activity is adding a profile to the policy data ([0027](0027-policy-bundle-as-a-second-image.md)), with tests ([0040](0040-evaluation-scenarios-and-policy-tests.md)).
- The honest wording is less comforting than "you are good to go". That is the point.
- The app's value depends on its registry. A thin registry gives many "insufficient information" verdicts.

## Decided against

- **A general travel assistant that chats.** Open-ended conversation has no fixed output to hold to policy. Revisit as a follow-up mode that answers questions about a finished briefing.
- **One app per activity.** Five copies of the same pipeline. The activities differ in thresholds, not in steps.
- **Live monitoring that alerts a user when conditions change.** It needs accounts, a way to reach the user, and a service that stays up. Revisit if the project leaves the sandbox.
- **An operational tool for responders.** See above: not while the system is torn down between sessions.

## Open questions

- Languages other than English, for input, briefings and speech.
- Whether a user can ask for a briefing to be refreshed shortly before departure, and what that costs ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)).

## References

- [0009](0009-langgraph-app-shape.md), [0017](0017-plan-model-and-assessment-envelope.md), [0018](0018-assessment-graph.md), [0020](0020-briefing-contract.md), [0021](0021-source-registry.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md)
