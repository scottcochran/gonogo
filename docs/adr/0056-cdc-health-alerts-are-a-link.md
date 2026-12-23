# 0056. The CDC's health alerts are a link, and air quality is required for health

- Status: Accepted
- Date: 2026-12-22

## Context

Every profile required `us-cdc-health-alerts` for health when a plan is within two weeks of its date ([0029](0029-source-requirements-policy.md)). The source has had no access since it was catalogued. So no plan that near could get `proceed`, and checking again as [0055](0055-a-plan-far-ahead-says-to-check-again.md) asks gave `insufficient-information`.

The Health Alert Network has no current interface that a program can ask.

| Where | What it gives, when last asked |
| --- | --- |
| The feed last built in March 2025 | Nothing, on 2026-12-11 |
| The feed the alerts page reads | Nothing later than 2018, on 2026-12-11 |
| The notices page | 403 to a script, on 2026-12-22 |
| The CDC's content syndication API, HAN feed 320567 | Its newest notice is from 2023-09-01, on 2026-12-22. CDC has sent notices since |
| The same API, searched for single notices | None: no notice is syndicated on its own |

A HAN notice also names no area. It is written for clinicians in the whole country, so it could not be placed against a plan even if it could be read.

## Decision

**`us-cdc-health-alerts` is link-only, because it has no interface** (`no-interface`, [0021](0021-source-registry.md)). The briefing shows its page for the user to check. Its coverage and the reading of its terms are kept, so it can be asked again if a feed is found.

**AirNow is required for health near the date, in every profile.** Event and emergency response already required it. Travel, camping and mission expected it, and now require it too. Health then still needs one source that answers before a plan near its date can get `proceed`.

**Far ahead, AirNow is optional for health,** as the weather sources are. Air quality months ahead is not known.

## Consequences

- **AirNow needs a key.** Until a person asks for one, health is still insufficient within two weeks, in every profile. The blocker becomes one the project can remove.
- **AirNow covers the 50 states, not the territories.** The CDC source listed Puerto Rico, Guam, the Virgin Islands, American Samoa and the Northern Mariana Islands. A plan there now fails health within two weeks. Puerto Rico and the Virgin Islands have AirNow monitors, so the coverage may grow when the source is first asked with a key.
- **Air quality is a narrow reading of health.** It does not cover an outbreak, a boil-water notice or a hospital under strain. No source for those can be placed against a plan. The CDC's travel notices, the WHO's outbreak news and now the HAN page are links the user checks.
- **AirNow's nearest monitor may be 50 miles away.** A reading from there is still a reading. When none is within reach, the source answers with nothing, and that counts as an answer.

## Decided against

- **Keeping the CDC source required.** No plan near its date could get `proceed` until the CDC published a feed.
- **Leaving health with no required source.** A domain with only expected rows passes when nothing answers. Health would then never be insufficient, and the briefing would not say why.
- **Reading the notices page as HTML.** It refuses scripts, and the project does not work round a refusal.

## References

- [0021](0021-source-registry.md), [0029](0029-source-requirements-policy.md), [0030](0030-verdict-thresholds.md), [0055](0055-a-plan-far-ahead-says-to-check-again.md)
- `sources/us-cdc-health-alerts.yaml`, `sources/us-airnow.yaml`
