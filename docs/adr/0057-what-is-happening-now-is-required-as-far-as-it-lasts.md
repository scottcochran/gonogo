# 0057. What is happening now is required only as far ahead as it lasts

- Status: Accepted
- Date: 2026-12-23

## Context

Each domain has a horizon ([0029](0029-source-requirements-policy.md)). Inside it a plan is near, and the domain's live sources are required. Beyond it they are expected or optional, and the record of past years stands in.

The first horizons, in days:

| Domain | Days |
| --- | --- |
| Advisories | 30 |
| Weather | 7 |
| Hazards | 3 |
| Access and traffic | 3 |
| Health | 14 |
| Security | 14 |
| Seasonal and historical | 7 |

[0056](0056-cdc-health-alerts-are-a-link.md) made air quality the source health requires. So a plan ten days off needed today's air reading, which says little about the air in ten days. It did not need today's wildfires, which may still be burning then. [0055](0055-a-plan-far-ahead-says-to-check-again.md) left open what a plan three to fourteen days away should require.

## Decision

**What is happening now is required only as far ahead as it lasts.**

| Domain | Days, before | Days, now | Why |
| --- | --- | --- | --- |
| Hazards | 3 | 7 | A wildfire or a flood lasts for days. Seven matches the forecast |
| Health | 14 | 3 | Air quality changes within a day |

The others are unchanged. Roads stay at three: a work zone's dates are in its record, and a closure next week is rarely known now. Security stays at fourteen: the terrorism advisories are standing statements.

## Consequences

- **A plan four to seven days off needs the wildfires and the earthquakes**, and no longer the air. The river gauges, the air under hazards and the disaster alerts are expected then.
- **A plan four to fourteen days off has no required health source.** Health passes on nothing that far ahead. The CDC's travel notices, the WHO's outbreak news and the HAN page are links the user checks.
- **The notice for a plan more than two weeks away is unchanged** ([0055](0055-a-plan-far-ahead-says-to-check-again.md)). It is now the horizon of security only.
- The golden cases for a plan five days off change with it. No scenario plan falls in the window that moved.

## Decided against

- **Keeping the first values.** A plan ten days off would still need a reading of the air that says nothing of its dates.
- **Moving only health.** Hazards would stay unrequired four to seven days out, though a fire that burns now may still burn then.

## References

- [0025](0025-seasonal-and-historical-baselines.md), [0029](0029-source-requirements-policy.md), [0055](0055-a-plan-far-ahead-says-to-check-again.md), [0056](0056-cdc-health-alerts-are-a-link.md)
- `policy/bundle/gonogo/lead_time/data.yaml`
