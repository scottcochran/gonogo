# 0055. A plan more than two weeks away says to check again

- Status: Accepted
- Date: 2026-12-21

## Context

A second way out made `proceed` possible ([0052](0052-a-second-way-out-that-stands-apart.md)). The first plan to get it was six months away: the scenario `a-clear-positive`, a trip in Minnesota.

Far ahead, policy requires less, because a forecast means nothing yet ([0029](0029-source-requirements-policy.md)). For that trip it required the terrorism advisories, one record of past years and a whole emergency plan. The weather, the wildfires and the earthquakes did not answer, and the verdict was still `proceed`.

The rule was followed, and the briefing did not say what it meant. It listed those sources as unreachable. A standing notice said to check again before going. Nothing said that the plan is too far off for anyone to know its weather.

## Decision

**The verdict stands.** `proceed` far ahead still says that no source reported a reason not to go. That is true, and it helps a person decide whether to keep planning.

**A plan that starts more than two weeks after the decision carries one more notice, and it comes first.** It is fixed text from the policy bundle, like every other notice ([0020](0020-briefing-contract.md)):

> This plan is more than two weeks away. Forecasts and most warnings for its dates do not exist yet, and this briefing cannot speak for them. Ask for a new briefing within two weeks of leaving, and again just before you go.

**It comes with every class of verdict,** not only `proceed`. A road closed today may be open in June.

**The two weeks are policy data,** `lead_time.check_again_hours`, at 336. They are counted to the start of the envelope's window, as every lead time is. At two weeks exactly the notice is gone. It is the horizon for health and security, so a plan that carries the notice is one for which those are not yet judged as near.

**The verdict decision adds it.** The app shows every notice the decision returns and chooses none.

## Consequences

- The web app, the saved copy and the download pack all show it under the verdict, with no change to them.
- Release already checks that a briefing holds every notice the verdict returned ([0028](0028-prompts-and-guardrails-as-policy.md)), so it cannot be dropped.
- The decision's answer keeps its shape, so the policy contract stays at version 7.
- **Checking again will often give less.** Within two weeks every profile requires `us-cdc-health-alerts`, which has no access. The same trip then gets `insufficient-information`. That is the truth about what is known, and it lasts until the source is found or the requirement changes.

## Decided against

- **Holding a plan far ahead at `insufficient-information`.** Every plan made early would get the same answer, and a real shortfall would look like the usual one.
- **A fourth class of verdict.** The date is a fact about the plan and not a judgement of its risk.
- **Naming the sources that cannot speak yet.** The ledger does that. A sentence built from a list is no longer fixed text.

## Open questions

- A plan three to fourteen days away. Weather is required only within seven days and hazards within three, so such a plan can meet its requirements for them with no forecast, and it carries only the standing notice. The horizons are the project owner's to set.

## References

- [0016](0016-the-application-plan-risk-briefings.md), [0020](0020-briefing-contract.md), [0025](0025-seasonal-and-historical-baselines.md), [0029](0029-source-requirements-policy.md), [0030](0030-verdict-thresholds.md), [0052](0052-a-second-way-out-that-stands-apart.md)
- `app/tests/scenarios/a-clear-positive.json`
