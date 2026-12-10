# 0029. Source requirements: which sources must answer, and how fresh

- Status: Proposed
- Date: 2026-12-10

## Context

"Nothing found" has two very different causes. Either the sources were asked and reported nothing, or the sources were not reached. Only the first supports a positive verdict.

Sources fail in ordinary ways: a service is down, a cloud's address is throttled ([0022](0022-source-access-cache-and-evidence.md)), a cached result has aged, a place is outside coverage ([0021](0021-source-registry.md)). The app needs a rule, decided ahead of time, for how much of this a verdict can survive.

Sources also disagree. Two agencies can rate the same storm differently, or one can lag the other.

The requirement puts "required source responses/availability" in policy.

## Decision

**Policy data lists, for each profile, domain and lead time, what must answer.** It lives in the bundle ([0027](0027-policy-bundle-as-a-second-image.md)) and is read at two decision points ([0026](0026-policy-engine-opa-sidecar.md)): the source plan, which chooses what to ask, and the sufficiency check, which judges what came back.

| Requirement | Meaning |
| --- | --- |
| `required` | Must answer, or the domain is insufficient |
| `one-of` | At least one of a named group must answer |
| `expected` | Asked and reported. Its absence is shown but does not fail the domain |
| `optional` | Asked if time allows |

Each requirement also sets a minimum authority tier and a maximum age, which may be stricter than the registry's.

**"Answered" has a strict meaning.** A source counts only if all four hold:

| Test | Fails as |
| --- | --- |
| It was reached and returned a valid response | `unreachable` |
| Its coverage includes the envelope ([0017](0017-plan-model-and-assessment-envelope.md)) | `not-covered` |
| The result is within the maximum age | `stale` |
| It returned findings, or positively reported none | `answered` or `empty` |

**Silence is not a clean result.** `empty` is recorded only when the source's response says there is nothing for the area. A timeout, an error or an empty body is `unreachable`.

**Stale results are shown, not counted.** A cached result past its maximum age appears in the briefing with its age. It can support a negative verdict, because an old warning is still a warning. It cannot support a positive one.

**Lead time changes the list** ([0025](0025-seasonal-and-historical-baselines.md)). Near departure, forecasts and live access sources are required. Far ahead, they are not yet meaningful, and baselines and standing advisories are required instead.

**Disagreement is resolved by rule.**

- Among current findings on the same hazard, the most severe from the equal or higher tier wins.
- A lower tier cannot lower a higher tier's finding. It can add one.
- Nothing is averaged, and the model does not reconcile.
- The briefing shows the disagreement.

**The sufficiency decision is per domain.** Its output names each domain as sufficient or not, with the sources that failed and why. The verdict reads that output ([0030](0030-verdict-thresholds.md)).

## Consequences

- A positive verdict always rests on a named set of sources that answered, within a stated age.
- When a required source is down, users get "insufficient information" with the reason and the source's link, so they can check it themselves.
- Strict requirements mean more insufficient verdicts on bad days. That is the intended trade.
- The requirement tables are large: profiles by domains by lead times. They need tests for every cell ([0040](0040-evaluation-scenarios-and-policy-tests.md)).

## Decided against

- **Best effort: use whatever answered.** The verdict would quietly rest on less evidence on exactly the days when sources are under load, which are the days that matter.
- **A quorum by count, such as "three of five sources".** Sources are not interchangeable. One authoritative weather service is not replaced by two travel advisories.
- **Letting the model judge whether it has enough.** Not repeatable, and it will tend to say yes.
- **Retrying until everything answers.** A run would hang on one broken source. Retries are bounded ([0022](0022-source-access-cache-and-evidence.md)).

## Open questions

- Whether a required source that is down in one cloud but healthy in another should prompt the web app to suggest the other cloud ([0033](0033-public-entry-and-client-side-cloud-selection.md)).
- How to express requirements for a plan that crosses several countries.
- The lead-time boundaries, per domain.

## References

- [0019](0019-findings-in-cap-vocabulary.md), [0021](0021-source-registry.md), [0022](0022-source-access-cache-and-evidence.md), [0026](0026-policy-engine-opa-sidecar.md), [0030](0030-verdict-thresholds.md)
