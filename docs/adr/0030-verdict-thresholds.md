# 0030. Verdict thresholds: positive, insufficient information, negative

- Status: Accepted
- Date: 2026-12-10

## Context

The briefing ends in a recommendation ([0016](0016-the-application-plan-risk-briefings.md)). The requirement names three outcomes and puts their thresholds in policy: a positive response, insufficient information, and a negative recommendation.

Two properties of the tools shape how this is written:

- A model asked to weigh findings gives a plausible answer that can differ between runs and can be argued out of its position.
- In Rego, a rule whose conditions do not match is undefined. It does not fail; it is simply absent. A verdict built from rules that each "allow" can end up with no answer at all, and code that reads no answer as "no objection" would be a disaster.

The errors are not equal. Wrongly saying "do not go" costs a trip. Wrongly saying "go" can cost a life.

## Decision

**Three verdicts.**

| Class | Shown as | Means |
| --- | --- | --- |
| `proceed` | No reason found not to go | Every required source answered, and nothing reached a blocking threshold. May carry conditions |
| `insufficient-information` | Not enough information | Something required did not answer, or the plan is outside coverage |
| `do-not-proceed` | Not recommended | At least one blocking finding, or policy could not be asked ([0026](0026-policy-engine-opa-sidecar.md)) |

**The default is `insufficient-information`.** The policy declares it as the default value of the verdict. If no other rule produces a result, that is the answer.

**A policy failure is `do-not-proceed`.** When policy cannot be asked, does not answer, or answers with something that is not a decision ([0026](0026-policy-engine-opa-sidecar.md)), the app returns `do-not-proceed` with the reason `policy-unavailable`. It is the one verdict not set by a rule in the bundle, and it can only ever be negative. It is shown as not recommended because the assessment could not be completed, and it says that no source is behind it. It still carries the evidence the run had gathered ([0020](0020-briefing-contract.md)).

**Rules are evaluated in a fixed order.**

1. **Negative first.** One current, authoritative, blocking finding is enough, even if other sources are missing.
2. **Then insufficient.** Any domain the sufficiency check failed ([0029](0029-source-requirements-policy.md)), a missing required part of the emergency plan ([0031](0031-emergency-planning-policy.md)), a finding that cannot be settled, or a profile with no thresholds yet. The last two are described below.
3. **Then positive.** Only when every required source answered and nothing blocks.

**Nothing falls through to positive.** The positive rule states every one of its own conditions: the profile has thresholds, nothing blocks, nothing is short, every finding was placed in exactly one class, sufficiency holds, and the emergency plan is complete. It does not rely on the rules above it having stayed silent.

**What blocks is policy data per profile.** A table over ordinal levels ([0019](0019-findings-in-cap-vocabulary.md)), not a score:

| Dimension | Values |
| --- | --- |
| Severity | At or above the profile's level |
| Certainty | At or above the profile's level |
| Place and time | `on-plan` blocks; `in-margin` becomes a condition. The relation already says whether the finding's area and period meet the plan ([0017](0017-plan-model-and-assessment-envelope.md)) |
| Current | Not expired at the time of the decision |
| Tier | From a tier the profile accepts as blocking. A finding from a lower authority becomes a condition |
| Method | Whether a finding extracted from prose may block ([0019](0019-findings-in-cap-vocabulary.md), [0023](0023-fetched-text-is-untrusted-data.md)). Where it may not, it becomes a condition |

**A level of `Unknown` settles nothing** ([0019](0019-findings-in-cap-vocabulary.md)).

| Severity down, certainty across | Below the profile's level | At or above it | `Unknown` |
| --- | --- | --- | --- |
| Below the profile's level | Condition | Condition | Condition |
| At or above it | Condition | Blocks | Unsettled |
| `Unknown` | Unsettled | Unsettled | Unsettled |

An unsettled finding gives `insufficient-information`. It is shown with its source's link, so the user can settle it by reading the source.

**Some things always block the civilian profiles** (`travel`, `camping`, `event`): an official closure or an evacuation order covering the plan, a "do not travel" advisory for the destination, and the loss of every egress route. The first three are recognised from the finding's own fields: its `kind`, its `response`, what it `meets` and its tier ([0019](0019-findings-in-cap-vocabulary.md)), by a table in policy data. The last comes from the emergency decision ([0031](0031-emergency-planning-policy.md)).

**The `mission` and `emergency-response` profiles have no thresholds yet.** Their teams go towards hazards, so the civilian tables are wrong for them. Users are anonymous ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)), so a laxer table would be open to anyone who picked the profile. Until their limits are designed, their verdict is always `insufficient-information`, with the reason `profile-limits-not-defined`. They never get `proceed` or `do-not-proceed`. The briefing still carries every finding, the source ledger and the emergency plan.

**Every verdict carries all the evidence.** The class changes the recommendation, never what is shown. Whatever the class, the decision returns every blocking finding, every shortfall, every unsettled finding and every condition. The briefing carries every finding in the envelope, the source ledger and the emergency plan ([0020](0020-briefing-contract.md), [0031](0031-emergency-planning-policy.md)). A `do-not-proceed` still lists what was short. An `insufficient-information` still lists what would block.

**Conditions belong to every class.** Findings in the margin, baseline findings ([0025](0025-seasonal-and-historical-baselines.md)) and sub-threshold findings on the plan become conditions and turn-back triggers, under all three classes, because people go anyway. A `proceed` with conditions is still `proceed`; the conditions are part of the verdict, not a footnote.

**Every verdict names the rules that produced it** and carries the time it expires ([0020](0020-briefing-contract.md)).

**The model has no say.** It receives the verdict and explains it. If its explanation disagrees, the briefing is not released ([0028](0028-prompts-and-guardrails-as-policy.md)).

## Consequences

- The same findings and the same policy always give the same verdict. It can be tested exactly ([0040](0040-evaluation-scenarios-and-policy-tests.md)).
- The app errs towards "not enough information" and "not recommended". Some users will find it too cautious.
- Thresholds are visible and arguable. A disputed verdict is settled by reading a table.
- `do-not-proceed` has two causes: a source's warning, or a failure of our own. The reason tells them apart and the briefing says which. An outage of policy in one cloud makes every run there negative for as long as it lasts.
- Whoever sets the tables carries real responsibility. They are reviewed as carefully as code, and the repository cannot enforce that review ([0040](0040-evaluation-scenarios-and-policy-tests.md)).

## Decided against

- **A numeric risk score with cut-offs.** It hides which finding drove the result and invites averaging a hurricane with a quiet road.
- **A fourth class, "proceed with conditions".** The requirement names three. Conditions attach to `proceed`, so a reader cannot take the positive without them. Revisit if users read `proceed` and skip the conditions.
- **Letting the model decide and policy check.** A check after the fact can only reject. It cannot make the decision repeatable.
- **Defaulting to positive when nothing is found.** The failure this whole ADR exists to prevent.
- **Treating a policy failure as "not enough information", or as no recommendation at all.** Both read as "we could not tell", which invites going ahead. When the part that decides is broken, the answer is no. Revisit if users learn to discount "not recommended" because of outages.

## Open questions

- **The `emergency-response` and `mission` profiles.** Responders go towards hazards. Whether `do-not-proceed` for them means "conditions exceed the team's stated limits", and who states those limits. Both profiles are held, as described above, until a new ADR decides.
- Whether a user can ask what would change the verdict, and how that is answered without inviting them to argue it down.
- How soon before departure a positive verdict should require a refresh.

## References

- Open Policy Agent documentation: the `default` keyword and undefined rules
- [0017](0017-plan-model-and-assessment-envelope.md), [0019](0019-findings-in-cap-vocabulary.md), [0020](0020-briefing-contract.md), [0023](0023-fetched-text-is-untrusted-data.md), [0026](0026-policy-engine-opa-sidecar.md), [0028](0028-prompts-and-guardrails-as-policy.md), [0029](0029-source-requirements-policy.md), [0031](0031-emergency-planning-policy.md), [0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)
