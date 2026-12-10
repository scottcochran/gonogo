# 0021. Source registry: one spec per source

- Status: Proposed
- Date: 2026-12-10

## Context

The app is only as good as the sources it asks ([0016](0016-the-application-plan-risk-briefings.md)). Those sources differ in who runs them, what area they cover, how they are reached, how often they change, and what their terms allow.

Policy has to name sources: which must answer for a given profile, and how fresh each must be ([0029](0029-source-requirements-policy.md)). The briefing has to list them ([0020](0020-briefing-contract.md)). Both need one agreed list with stable ids.

This repository already has a pattern for that. Topics are one YAML file each under `topics/`, checked against a schema, and rendered where needed ([0005](0005-topic-classes-local-and-shared.md)).

## Decision

**One YAML file per source under `sources/`, validated by `schema/source.schema.json`.** `scripts/check.sh` checks every file. The registry is packaged into the app image and, as ids and attributes only, into the policy bundle ([0027](0027-policy-bundle-as-a-second-image.md)).

| Field | Holds |
| --- | --- |
| `id` | Stable, lower case, for example `us-nws-alerts` |
| `owner`, `kind` | Who runs it, and `government`, `intergovernmental`, `ngo` or `commercial` |
| `tier` | Authority, 1 to 4 (below) |
| `domains` | Which assessment domains it serves ([0019](0019-findings-in-cap-vocabulary.md)) |
| `coverage` | Countries or a bounding area. Outside it the source is `not-covered` |
| `access` | The adapter type ([0022](0022-source-access-cache-and-evidence.md)), the address, and whether a key is needed |
| `licence` | Terms, required attribution, and whether results may be stored and redistributed |
| `limits` | The source's stated rate limit |
| `max_age` | How old a result may be and still count |
| `mapping` | The table from the source's scale to finding levels ([0019](0019-findings-in-cap-vocabulary.md)) |

**Authority tiers.** A tier says who has standing to issue the statement. It is not a quality score.

| Tier | Meaning |
| --- | --- |
| 1 | The body with legal authority over the area or hazard: it issues the warning, the closure or the order |
| 2 | Another government or intergovernmental body reporting on it |
| 3 | A recognised non-governmental organisation |
| 4 | Commercial or community data |

**The first catalogue is United States federal sources plus global feeds.** Adding a country is adding files. The starting list, each to be confirmed against its current terms before it is added:

| Domain | Examples |
| --- | --- |
| Advisories | Department of State travel advisories; other governments' travel advice |
| Weather | National Weather Service alerts and forecasts; National Hurricane Center |
| Hazards | USGS earthquakes and water; wildfire incident and perimeter data; air quality; avalanche centres |
| Access and traffic | National Park Service alerts; recreation site closures; state road and work zone feeds |
| Health | CDC travel health notices; WHO disease outbreak news |
| Security | Government travel advisories; humanitarian and conflict reporting |
| Global | GDACS disaster alerts; ReliefWeb |
| Baselines | See [0025](0025-seasonal-and-historical-baselines.md) |

**Sources with no usable interface are `link-only`.** They are listed in the briefing as "check this yourself", with the link. They never count as answered.

**No scraping.** A source is read through an interface its owner offers for the purpose. A source whose terms forbid storage or reuse is `link-only`.

**Coverage is declared, and honoured.** A plan in a place no required source covers gets "insufficient information" ([0030](0030-verdict-thresholds.md)), with the reason.

## Consequences

- Policy, adapters, the briefing and the tests all refer to the same ids.
- The registry shows plainly what the app does not cover.
- Each entry needs a person to read the source's terms. That is the slow part of adding coverage, and it does not go away.
- Sources change their interfaces and terms. Entries go stale; the source status events ([0022](0022-source-access-cache-and-evidence.md)) show when one stops answering.

## Decided against

- **Letting the model search the web for advisories.** The set of sources would differ on every run, could not be required by policy, and would read pages of unknown standing. Revisit never for the verdict; possibly as `link-only` suggestions.
- **Sources listed in code.** Policy and the briefing could not see them, and adding one would be a code change.
- **A commercial aggregator of alerts.** One contract instead of many, but it puts a company between the user and the authority, and the briefing could no longer cite the issuer's own text.
- **Ranking sources by quality.** Judging quality is beyond this project. Authority is a fact that can be looked up.

## Open questions

- Coverage beyond the United States: which countries next, and whether to accept a country with only tier 2 sources.
- Who reviews a new entry's licence reading and mapping table.
- How to treat a source whose terms allow display but not storage, given that a briefing is stored ([0039](0039-privacy-and-retention.md)).

## References

- [0005](0005-topic-classes-local-and-shared.md), [0019](0019-findings-in-cap-vocabulary.md), [0022](0022-source-access-cache-and-evidence.md), [0029](0029-source-requirements-policy.md)
