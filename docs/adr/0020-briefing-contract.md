# 0020. The briefing: one document, every surface renders from it

- Status: Accepted
- Date: 2026-12-10

## Context

The result of an assessment is shown in several ways: on a web page, read aloud ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md)), drawn on a map ([0036](0036-maps-maplibre-and-pmtiles.md)), and saved as files ([0037](0037-downloads-and-offline-pack.md)). If each of these is produced separately, they can disagree. A spoken summary that softens the written verdict is a safety failure.

A briefing is also evidence. Someone may ask later why the app said what it said. The answer has to be in the briefing, not in logs that have since been deleted ([0039](0039-privacy-and-retention.md)).

## Decision

**A run produces one structured document, the briefing.** Its JSON Schema is in `app/schemas/briefing/`. Everything a user sees or hears is rendered from it.

| Section | Holds |
| --- | --- |
| `outcome` | `assessed`, `emergency` or `not-assessed`, with the reason for the last two |
| `verdict` | The class ([0030](0030-verdict-thresholds.md)), its conditions, and the ids of the policy rules that produced it |
| `summary` | The narrated explanation. The only model-written prose |
| `findings` | Every finding that met the envelope ([0019](0019-findings-in-cap-vocabulary.md)), grouped by domain |
| `sources` | The ledger: each source asked, and whether it `answered`, was `empty`, `stale`, `unreachable` or `not-covered` ([0029](0029-source-requirements-policy.md)). `link-only` sources ([0021](0021-source-registry.md)) are listed too, for the user to check by hand |
| `plan`, `envelope` | What was asked and what was assessed ([0017](0017-plan-model-and-assessment-envelope.md)) |
| `routes` | Ingress and egress, with alternates ([0024](0024-geocoding-and-routes-on-open-data.md)) |
| `emergency_plan` | As policy requires for the profile ([0031](0031-emergency-planning-policy.md)) |
| `provenance` | The policy digest ([0027](0027-policy-bundle-as-a-second-image.md)) and contract version ([0026](0026-policy-engine-opa-sidecar.md)), decision ids, model ids, the cloud, and the app version |
| `generated`, `valid_until` | When it was made and when it stops being reliable |

**The class of the verdict never changes what is shown.** A `proceed`, an `insufficient-information` and a `do-not-proceed` briefing carry the same sections: every finding in the envelope, the whole ledger, the conditions with their turn-back triggers, and the emergency plan ([0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md)). Findings outside the envelope are counted in the ledger, not listed ([0017](0017-plan-model-and-assessment-envelope.md)).

**A run that ends without a verdict still leaves a briefing,** with everything it had gathered.

| Outcome | When | Carries | Leaves out |
| --- | --- | --- | --- |
| `assessed` | Policy reached a verdict | Every section | Nothing |
| `emergency` | A request signalled an emergency in progress ([0031](0031-emergency-planning-policy.md)) | The fixed emergency text first. Then why this path was taken, the place as understood, the sources asked and how each answered, and every finding for the area | A verdict, a summary |
| `not-assessed` | Policy could not be asked or did not answer ([0026](0026-policy-engine-opa-sidecar.md)) | The notice that no assessment was made, and the emergency guidance. Then the plan as understood, the envelope and routes if built, the facts about each source asked, and the findings so far. Its verdict is `do-not-proceed` with the reason `policy-unavailable` ([0030](0030-verdict-thresholds.md)) | Conditions, a summary |

A `not-assessed` briefing says first that its negative recommendation comes from the failure and not from a source, and that the absence of a warning in it means nothing. That notice is fixed text held in the web app, as the emergency text is, because the bundle may be the thing that failed.

**The verdict is not prose.** The class and conditions are fields set by policy. The summary explains them and is checked against them before release ([0028](0028-prompts-and-guardrails-as-policy.md)). If the two disagree, the briefing is not released.

**`valid_until` is computed, not chosen.** The verdict decision returns it ([0030](0030-verdict-thresholds.md)). It is the earliest of three times:

- the first `expires` among the findings in the briefing;
- for each source relied on, the time its result was fetched plus its maximum age ([0029](0029-source-requirements-policy.md));
- the time of the decision plus a cap from policy.

A source is relied on when its answer counted towards sufficiency. After `valid_until`, the web app marks the briefing as out of date.

**Fixed text is rendered from templates.** The verdict sentence, the emergency instructions and the standing notices come from the policy bundle. The spoken version reads those templates and the summary. No second model call rewrites the briefing for speech or for print.

**The briefing is stored in the home cloud** ([0010](0010-agent-state-per-cloud-checkpointer.md)), in Postgres, and served at `GET /runs/{id}/briefing` to the holder of the run's token ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)). It is never put on a Kafka topic ([0039](0039-privacy-and-retention.md)).

**The schema is versioned** like event types ([0008](0008-event-envelope-cloudevents-json.md)): the version is in the file name (`briefing.v1.schema.json`), with additive changes within a version and a new version for a breaking one. Downloaded files name the version they were made with.

## Consequences

- The page, the voice, the map and the files cannot contradict each other on the verdict.
- A user who is told "not recommended" or "not enough information" still sees everything the sources said. So does one whose run ended in a policy failure. The risk there is that the evidence is read as a clean result; the negative recommendation and the fixed notice are the guard against that.
- A briefing answers "why" by itself: which rules, which sources, which policy version.
- The web app can be tested with briefing fixtures, without the graph or the sources.
- The schema becomes a contract that is costly to change once downloads exist in users' hands.
- Briefings are large when findings are many. The size is bounded by the envelope limit ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)).

## Decided against

- **Prose only, with the verdict inside the text.** Nothing for policy to check, nothing for the map to draw, and nothing to test.
- **A separate model call to write the spoken summary.** A second chance to change the meaning. Revisit if templated speech proves too stiff, and then only with the same release check.
- **Rendering on the server into HTML.** The web app could not work offline, and the file formats would each need their own renderer anyway.
- **Publishing briefings as events.** They hold the plan ([0039](0039-privacy-and-retention.md)).

## Open questions

- Whether a refreshed briefing replaces the old one or is kept beside it, so a user can see what changed.
- How much of the raw evidence a briefing should embed, as opposed to link.

## References

- [0017](0017-plan-model-and-assessment-envelope.md), [0019](0019-findings-in-cap-vocabulary.md), [0021](0021-source-registry.md), [0026](0026-policy-engine-opa-sidecar.md), [0028](0028-prompts-and-guardrails-as-policy.md), [0029](0029-source-requirements-policy.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md), [0039](0039-privacy-and-retention.md)
