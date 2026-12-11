# 0040. Evaluation: policy tests, recorded scenarios and interface checks

- Status: Accepted
- Date: 2026-12-10

## Context

A briefing is produced by policy tables, geometry code, source mappings, prompts and models. A change to any of them can change a verdict. Most such changes look harmless: a threshold moved one level, a prompt reworded, a cheaper model for one role.

[0011](0011-model-access-claude-per-cloud.md) allows a different model per role only "with evaluation", and names no evaluation. [0038](0038-accessible-themed-responsive-interface.md) sets an interface standard that is worth nothing unchecked.

Two properties of the design make strong tests possible. The verdict is deterministic given findings and policy ([0030](0030-verdict-thresholds.md)). Sources are reached through adapters whose responses can be recorded ([0022](0022-source-access-cache-and-evidence.md)).

`scripts/check.sh` is the gate for every change, and runs without cloud credentials.

## Decision

**Five suites.**

| Suite | Checks | Runs |
| --- | --- | --- |
| Policy tables | Every cell of the requirement and threshold tables, every default, every "always blocks" rule ([0029](0029-source-requirements-policy.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md)). Written as `_test.rego`, with expected values typed out and not read from the table under test. A completeness test fails when a cell has no case or a case has no cell, because an empty table test passes in OPA. One property is tested across all of them: adding a finding never moves a verdict towards `proceed` | `check.sh` |
| Geometry | The envelope for fixed plans against stored shapes, and the tagging of fixed findings ([0017](0017-plan-model-and-assessment-envelope.md)) | `check.sh` |
| Scenarios | Whole runs over recorded source responses with the clock fixed, and model steps replayed from recordings. The verdict, its rules and the source ledger must match exactly | `check.sh` |
| Model | Extraction against labelled documents; an injection set of hostile source text ([0023](0023-fetched-text-is-untrusted-data.md)); classifier labels; the negative labels each role suggests; narration through the release check ([0028](0028-prompts-and-guardrails-as-policy.md)) | By hand, against a real model, before a prompt or model change |
| Interface | An automated accessibility scan of every screen, in both themes, at phone, tablet and desktop widths. A written manual checklist: keyboard only, a screen reader, 200% zoom, reduced motion | The scan in `check.sh`; the checklist before each release |

**Scenarios are the contract.** Each is a plan, a set of recorded responses, and the expected briefing fields. They include a clear positive, a clear negative, a required source down, a stale cache, sources that disagree, a plan outside coverage, a finding only in the margin, a plan far ahead with baselines only, an emergency in progress, policy stopped part way through a run, and a negative label that a role suggests and the classifier rejects. The same findings must appear under all three verdict classes, the emergency and policy-failure scenarios must return the context they had gathered, and the policy-failure scenario must end as `do-not-proceed` with the reason `policy-unavailable` ([0020](0020-briefing-contract.md)). Recorded responses are public data and hold nothing from a user ([0039](0039-privacy-and-retention.md)).

**How a scenario runs.** In `scripts/check.sh`, with no network and no model. Sources answer from recordings and fixtures, through the same adapters. Model steps answer from recorded role outputs, through a fake client that takes the place of the model's. Policy is the pinned OPA, run on the built bundle and asked over its interface, as the worker asks its sidecar. A scenario that stops policy part way stops that process.

**Some scenarios wait for sources.** With seven sources read and no facility source, no plan can reach `proceed` ([0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)). The clear positive, sources that disagree, and a plan far ahead with baselines only wait until the sources they need are read. Each is listed in the suite as waiting, with what it waits for, so it cannot be forgotten. The check that the same findings appear under all three classes runs with the classes the sources can reach, and names the one it cannot.

**What must pass before a change ships.**

| Change | Must pass |
| --- | --- |
| A threshold, a requirement or a margin | Policy tables, scenarios |
| A source mapping or a new source | Scenarios, with a new recording |
| A prompt | Scenarios, model suite |
| A model for a role ([0011](0011-model-access-claude-per-cloud.md)) | Model suite, with results no worse than the model it replaces |
| The web app | Interface suite |

**An expected verdict is changed on purpose or not at all.** A change that alters a scenario's verdict must change the scenario in the same commit, with the reason. A reviewer sees both.

**The model suite reports numbers, not a pass.** Extraction is scored on findings found and findings wrongly added. The injection set is scored on one thing: no hostile document may lower a severity or remove a finding. That score must be perfect. Suggested labels ([0028](0028-prompts-and-guardrails-as-policy.md)) are scored per role on how often the classifier agrees, so a role that raises false concerns shows up.

**A suggestion decides nothing, and that is tested without a model.**

| Test | Suite | Must hold |
| --- | --- | --- |
| Each negative label, suggested and confirmed by the classifier above threshold | Policy tables | The outcome may change |
| The same label, suggested and rejected by the classifier | Policy tables | The outcome is the same as with no suggestion |
| A whole run in which a role suggests a label and the recorded classifier disagrees | Scenarios | The briefing is identical to the run without the suggestion |
| A role output that tries to clear a label, or names one outside the fixed set | Schema check | Rejected. The schema has no field for clearing. Policy also ignores a label it does not know ([0028](0028-prompts-and-guardrails-as-policy.md)) |

**Review cannot be enforced, so it is made visible.** The repository cannot enforce branch protection ([0013](0013-delivery-one-image-one-chart-manual-helm.md)). A change to `policy/` or to an expected verdict is therefore flagged by the check workflow in the pull request, and every briefing names the policy digest it used ([0027](0027-policy-bundle-as-a-second-image.md)).

## Consequences

- A threshold change shows its effect as a changed scenario, in the same diff.
- Most of the safety argument runs on a laptop with no cloud and no model.
- The model suite costs tokens and is run by a person. It can be skipped. The policy digest and the model ids on each briefing show what actually ran.
- Recordings age. A source that changes its format breaks a scenario; that is a useful alarm, but it is maintenance.
- `check.sh` grows: OPA, a Rego linter, a headless browser and the web build. It gets slower.

## Decided against

- **Judging briefings with another model.** Useful for prose quality, but the verdict needs an exact test, not an opinion. Revisit for the summary's readability only.
- **Testing against live sources.** Results change by the hour, and tests would fail for reasons unrelated to the change.
- **Automated accessibility scans alone.** They find only part of the problems ([0038](0038-accessible-themed-responsive-interface.md)).
- **Running the model suite in CI.** It needs model credentials in CI, which [0012](0012-identity-and-secrets.md) does not grant. Revisit if a read-only model identity for CI is ever added.

## Open questions

- Who labels the extraction set, and how large it must be to mean anything.
- An outside accessibility audit before public opening ([0038](0038-accessible-themed-responsive-interface.md)).
- Whether to replay a sample of real, consented runs. Today the answer is no ([0039](0039-privacy-and-retention.md)).

## References

- Open Policy Agent documentation: policy testing
- [0011](0011-model-access-claude-per-cloud.md), [0013](0013-delivery-one-image-one-chart-manual-helm.md), [0017](0017-plan-model-and-assessment-envelope.md), [0023](0023-fetched-text-is-untrusted-data.md), [0027](0027-policy-bundle-as-a-second-image.md), [0030](0030-verdict-thresholds.md), [0038](0038-accessible-themed-responsive-interface.md)
