# 0034. Anonymous sessions, quotas and abuse controls

- Status: Accepted
- Date: 2026-12-10

## Context

The app is public and needs no sign-in. Anyone can ask.

That has three consequences the rest of the design did not have to face:

- **Cost.** Every briefing spends model tokens and, where voice is used, processor time ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md)). Each cloud has a budget of $25 a month. Without a limit, one script could spend it in an afternoon.
- **Privacy between users.** [0009](0009-langgraph-app-shape.md)'s read model lets each cloud list runs from all three. With no accounts, nothing says which run belongs to whom.
- **Abuse.** A public text box attached to a model will be probed.

[0012](0012-identity-and-secrets.md) covers identities for workloads, people who operate the system, and CI. It says nothing about end users, because there were none.

## Decision

**No accounts. A run belongs to whoever holds its token.**

| Thing | Rule |
| --- | --- |
| Run token | Random and unguessable, returned once when a run is created. The api stores only its hash |
| Reading a run | Its briefing, events and downloads need the token |
| Listing runs | Not offered to users. The cross-cloud list in 0009 is for operators only |
| Session | A second random token the web app keeps in the device's local storage, used only to count requests. It names no person |
| Deleting | The token holder can delete a run at any time ([0039](0039-privacy-and-retention.md)) |

**Quotas are policy data,** in the profile part of the bundle ([0027](0027-policy-bundle-as-a-second-image.md)), enforced at admission ([0026](0026-policy-engine-opa-sidecar.md)). OPA keeps no state: the api counts in Postgres and passes the counts in. Admission is asked at three stages in a run: on the request, on the plan once it exists, and on the envelope once it is built. It is asked at a fourth, `export`, for each download pack. Each limit below is checked at the first stage that knows the number.

| Limit | Applies to |
| --- | --- |
| Briefings per period | A session, and a network address |
| Runs in progress at once | A session |
| Request size and audio seconds | A request |
| Envelope area and duration ([0017](0017-plan-model-and-assessment-envelope.md)) | A plan |
| Model tokens per run | A run ([0014](0014-observability-baseline.md)) |
| Model tokens per day | A whole cloud |
| Download packs per day ([0037](0037-downloads-and-offline-pack.md)) | A session, counted apart from its briefings, because a pack costs no model call. Admission is asked at a fourth stage, `export`, for each pack |

**The daily budget is a hard stop.** When a cloud's daily token budget is spent, that cloud refuses new briefings until the next day and says why. Operators can also stop it by hand. The same stop exists for speech.

**Refusal is never silence.** A refused request gets a plain reason, the time to try again where there is one, and the fixed emergency guidance ([0031](0031-emergency-planning-policy.md)). The emergency path itself is exempt from the briefing quota: its first response costs no model call.

**Network addresses are used only to count.** They are stored as a keyed hash, for a day, in the cloud that saw them. They never appear in events, traces or logs ([0039](0039-privacy-and-retention.md)).

**Limits by address are generous.** Many people share one address. The session limit does the fine work; the address limit and the gateway's rate limit ([0033](0033-public-entry-and-client-side-cloud-selection.md)) stop floods.

## Consequences

- Nothing to sign up for, and nothing personal held beyond the plan itself.
- Spending is bounded per cloud per day, whatever happens.
- A determined abuser can discard sessions and rotate addresses. The daily budget still holds; the cost is that honest users are refused once it is spent. On a busy or attacked day the app is simply unavailable for briefings.
- A user who loses a run's token loses the run. There is no recovery, because there is no identity to recover it to.
- Each cloud counts by itself. A user can use each cloud's quota in turn. Three times a small number is still small.

## Decided against

- **Sign-in.** It would give real per-person limits and saved history. The choice made for this project is public and anonymous. Revisit if abuse makes the app unusable, or if users ask to keep briefings.
- **Limits by network address alone.** Unfair to shared addresses and trivial to evade.
- **A cloud firewall product as the only control.** Three products, and none knows what a briefing costs.
- **A shared quota across the three clouds.** It needs a counter all three can reach, which is the cross-cloud dependency the platform avoids ([0009](0009-langgraph-app-shape.md)).
- **No limit, trusting the monthly budget alert.** The alert arrives after the money is spent.

## Open questions

- A challenge before the first request: proof of work in the browser, or a third-party CAPTCHA. The first costs honest phone users battery; the second adds a vendor and an accessibility problem ([0038](0038-accessible-themed-responsive-interface.md)). None is built on one machine; the question stays open for the clouds.
- The actual numbers, set with the cost estimate once a briefing's token use is measured. The first values are in the policy bundle's limits table, marked provisional.
- Whether a refreshed briefing ([0016](0016-the-application-plan-risk-briefings.md)) counts as a full one.

## References

- [0009](0009-langgraph-app-shape.md), [0012](0012-identity-and-secrets.md), [0014](0014-observability-baseline.md), [0026](0026-policy-engine-opa-sidecar.md), [0033](0033-public-entry-and-client-side-cloud-selection.md), [0039](0039-privacy-and-retention.md)
- [docs/cost-estimate.md](../cost-estimate.md)
