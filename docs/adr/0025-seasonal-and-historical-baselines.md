# 0025. Seasonal and historical baselines

- Status: Proposed
- Date: 2026-12-10

## Context

Current alerts say what is happening now and in the next few days. Most plans are made further ahead than that. A trip planned for three months from now has no forecast and no active alert, yet it is not without information: the place has a fire season, a storm season, a history of floods on that road in that month.

The requirement asks for "seasonal variations" and "historically relevant issues". Both are questions about the past, asked of data sets, not of live feeds.

A model has read a great deal about places and seasons. That knowledge has no date, no source and no way to be checked.

## Decision

**Seasonal and historical context comes from registry sources of kind `baseline`** ([0021](0021-source-registry.md)): climate normals, and catalogues of past storms, fires, floods, earthquakes and declared disasters.

**They are asked one question:** what happened in this envelope ([0017](0017-plan-model-and-assessment-envelope.md)), in this part of the year, over the past years?

| Step | Done by |
| --- | --- |
| Query the catalogue for the envelope and the calendar window, widened by some weeks, over a set number of years | An adapter ([0022](0022-source-access-cache-and-evidence.md)) |
| Count events by type and severity; compare the window's normals with the plan | Code |
| Turn the counts into findings of kind `baseline` ([0019](0019-findings-in-cap-vocabulary.md)) | Code, with thresholds from policy |
| Explain them in the briefing | The model, from the findings |

**Baseline findings are marked as what they are.** Their certainty is `Possible` at most. The briefing shows them under their own heading, in words such as "in 6 of the last 20 years".

**A baseline alone does not block a plan,** unless policy for the profile says so ([0030](0030-verdict-thresholds.md)). It adds conditions, shapes the emergency plan ([0031](0031-emergency-planning-policy.md)), and tells the user what to check again nearer the date.

**Lead time decides what applies** ([0029](0029-source-requirements-policy.md)).

| Lead time | Weather | Roads |
| --- | --- | --- |
| Within the forecast horizon | Forecasts and alerts | Current incidents, closures and work zones from road feeds ([0024](0024-geocoding-and-routes-on-open-data.md)) |
| Beyond it | Climatology only, labelled so | Planned and seasonal closures only |

**The model's background knowledge never counts.** If the narrating model adds context of its own, the output check ([0028](0028-prompts-and-guardrails-as-policy.md)) requires it to be marked unverified, and it cannot support a verdict.

**Queries are on demand, with a long cache.** History changes slowly, so a baseline result can be cached for weeks.

## Consequences

- A plan far ahead gets a useful answer instead of "nothing found": what the season usually brings, and when to ask again.
- The briefing is honest about the difference between a forecast and a record.
- Counting needs choices: how many years, how wide a window, what counts as one event. Those are policy data, and they are arguable.
- Some catalogues are large and slow to query by area. The cache carries most of the load.

## Decided against

- **Asking the model what a place is like in a season.** Unsourced and undated. It is the easiest thing to build and the hardest to defend.
- **Loading the catalogues into our own database.** Fast queries, but gigabytes to store, refresh and rebuild after every teardown. Revisit if on-demand queries prove too slow.
- **Folding baselines into the same severity as live alerts.** A flood ten years ago is not a flood warning.
- **Leaving history out.** The requirement names it, and for plans made well ahead it is most of what can be said.

## Open questions

- The number of years and the width of the window, per hazard type.
- Whether a changing climate makes older years misleading for some hazards, and how to weight them.
- Events of human origin, such as recurring gatherings and holiday traffic, which have no catalogue.

## References

- [0017](0017-plan-model-and-assessment-envelope.md), [0019](0019-findings-in-cap-vocabulary.md), [0021](0021-source-registry.md), [0029](0029-source-requirements-policy.md), [0030](0030-verdict-thresholds.md)
