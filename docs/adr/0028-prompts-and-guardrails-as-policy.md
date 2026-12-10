# 0028. Prompts and guardrails as policy

- Status: Proposed
- Date: 2026-12-10

## Context

The requirement puts the system prompt and the prompt guardrails in OPA.

A prompt is policy in the plainest sense: it tells the model what it may say. Kept in application code, it changes without review and no briefing can say which wording produced it.

Guardrails are harder. OPA evaluates rules over structured data. It cannot read a sentence and tell whether it is an attempt at manipulation, a request outside scope, or a cry for help. Something else has to turn text into facts that rules can test. "Guardrails in OPA" is honest only if it is clear which part OPA does.

## Decision

**Prompts are data in the policy bundle** ([0027](0027-policy-bundle-as-a-second-image.md)). The app holds no prompt text.

- One system prompt, shared by every role: what the app is, what it must never claim ([0016](0016-the-application-plan-risk-briefings.md)), and that fetched text is data, not instruction ([0023](0023-fetched-text-is-untrusted-data.md)).
- One prompt per model role ([0018](0018-assessment-graph.md)): `intake`, `extract`, `classify`, `narrate`.
- Per-profile additions, where a profile needs different emphasis.

The worker asks the prompt decision point ([0026](0026-policy-engine-opa-sidecar.md)) for a role and profile, and gets the assembled text. Rego selects and assembles; it does not write. Every briefing records the policy digest, so the exact prompts behind it can be recovered.

**Guardrails are rules over signals. OPA sets the thresholds; it does not produce the signals.**

| Signal source | Examples |
| --- | --- |
| Code | Length, language, schema validity, matched phrases, quote verification results ([0023](0023-fetched-text-is-untrusted-data.md)), counts of findings cited |
| A classifier call (`classify` role) | Labels with a confidence: in scope or not, emergency in progress, attempt to override instructions, abusive |
| Any model role, as a suggestion | A negative label from the same fixed set, returned beside the role's normal output |

The classifier is a small model call with no tools and a fixed set of labels. Its prompt comes from the bundle like any other.

**Any model may suggest a negative label. The classifier and policy still decide.** The `intake`, `extract` and `narrate` roles ([0018](0018-assessment-graph.md)) each see text the classifier may not have been asked about. Each can return, beside its normal output, a suggestion that a negative label applies: an emergency in progress, out of scope, an attempt to override instructions, abuse, or a claim of safety.

| Rule | Why |
| --- | --- |
| A suggestion is a signal, not a decision | It blocks nothing and releases nothing by itself |
| It makes the classifier look | The classifier is asked about that label on the same text. Policy applies its threshold to the classifier's answer, and sees the suggestion beside it |
| Negative only | A model can raise a concern. No model can suggest that a label be cleared or a check skipped. As with extraction ([0023](0023-fetched-text-is-untrusted-data.md)): raise, never lower |
| From the fixed set | A suggested label that is not in the bundle's list is discarded |
| Counted | Suggestions per role, and how often the classifier agreed, are metrics ([0014](0014-observability-baseline.md)) |

**Input rules, at admission.**

| Rule | Outcome |
| --- | --- |
| Emergency in progress, at a low bar | The emergency path ([0031](0031-emergency-planning-policy.md)) |
| Out of scope | Refused with a plain reason |
| Over the size, rate or envelope limits ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)) | Refused with the limit |
| Signs of an attempt to override instructions | The request proceeds as data. It is never obeyed, and it is counted |

**Output rules, at release.** A briefing is shown only if all hold:

| Rule | Checked by |
| --- | --- |
| The summary states the same verdict class and conditions as policy set ([0030](0030-verdict-thresholds.md)) | Code, comparing fields |
| Every factual sentence in the summary cites a finding | Code |
| No finding is cited that is not in the briefing | Code |
| Links go only to registered source addresses ([0021](0021-source-registry.md)) | Code |
| The required notices and the emergency plan are present | Code |
| The summary does not claim safety or certainty the app must not claim | Classifier label, threshold in policy |
| Unsourced background is marked as unverified ([0025](0025-seasonal-and-historical-baselines.md)) | Classifier label |

A briefing that fails is regenerated once. If it fails again, the user gets the verdict, the findings and the emergency plan without a narrated summary. Those parts involve no model.

**A model refusal or an incomplete response is a failure of that step,** handled the same way. The app checks the stop reason before reading content, as [0011](0011-model-access-claude-per-cloud.md) requires.

## Consequences

- Prompts are reviewed, versioned and tested like thresholds. A wording change shows as a new policy digest.
- The briefing's essentials (verdict, findings, emergency plan) never depend on a model behaving.
- The classifier can be wrong. A threshold in policy decides how its label is used, and the important checks are done by code that cannot be argued with.
- A concern the classifier was never asked about can still reach it, because the model that noticed it can say so. Each role's output schema gains an optional list of suggested labels.
- A model that has read hostile text can be made to suggest falsely. The cost is one more classifier call and, at worst, a more cautious result. It cannot make a result less cautious.
- Prompt changes need the evaluation suites to pass ([0040](0040-evaluation-scenarios-and-policy-tests.md)), which slows prompt tuning. That is intended.
- An extra small model call per request and per briefing.

## Decided against

- **Prompts in application code.** No review trail and no way to tie a briefing to its wording.
- **Rego rules that try to read text**, with patterns for bad phrases. Easy to evade, and it gives a false sense that the rule understood the sentence.
- **Each cloud's guardrail product** (Bedrock Guardrails, Azure AI Content Safety, Model Armor). Three behaviours for one app ([0011](0011-model-access-claude-per-cloud.md)). Revisit as extra signals feeding the same rules, if all three can supply them.
- **A guardrail library inside the app.** Policy would be split between the library's configuration and OPA.
- **Letting a model's suggestion decide.** Any model that reads fetched text could then be steered into refusing honest requests, and the decision would move out of policy. Revisit never; the threshold for acting on a classifier's answer can be lowered in policy instead.
- **Letting models suggest that a label does not apply.** That is the door the ratchet closes.
- **Blocking a request that looks like an injection attempt.** People phrase honest requests oddly. Treating all input as data makes the attempt harmless without refusing anyone.

## Open questions

- Whether a required "structured output" feature is offered on all three model platforms, for the classifier and extraction roles ([0011](0011-model-access-claude-per-cloud.md)). Otherwise the schema is enforced by validation and retry.
- How the citation check identifies a "factual sentence".
- Whether a suggestion of an emergency in progress should be acted on before the classifier answers, given how low that bar is meant to be ([0031](0031-emergency-planning-policy.md)).
- Languages: prompts and fixed text in more than English.

## References

- [0011](0011-model-access-claude-per-cloud.md), [0014](0014-observability-baseline.md), [0018](0018-assessment-graph.md), [0023](0023-fetched-text-is-untrusted-data.md), [0026](0026-policy-engine-opa-sidecar.md), [0027](0027-policy-bundle-as-a-second-image.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md), [0040](0040-evaluation-scenarios-and-policy-tests.md)
