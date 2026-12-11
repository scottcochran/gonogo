# 0021. Source registry: one spec per source

- Status: Accepted. Placing a record on a Weather Service zone is narrowed by [0043](0043-weather-zone-outlines-kept-in-the-repository.md): the outline kept in the repository comes first.
- Date: 2026-12-10

## Context

The app is only as good as the sources it asks ([0016](0016-the-application-plan-risk-briefings.md)). Those sources differ in who runs them, what area they cover, how they are reached, how often they change, and what their terms allow.

Policy has to name sources: which must answer for a given profile, and how fresh each must be ([0029](0029-source-requirements-policy.md)). The briefing has to list them ([0020](0020-briefing-contract.md)). Both need one agreed list with stable ids.

This repository already has a pattern for that. Topics are one YAML file each under `topics/`, checked against a schema, and rendered where needed ([0005](0005-topic-classes-local-and-shared.md)).

Before this ADR was accepted, the candidate sources were each asked once, on 2026-12-10. What they returned shaped the fields below.

- Every weather alert for one state named its area by zone and carried no geometry.
- One government's travel advisories gave the level inside a title, and the country by a code that is not the ISO code.
- A feed of work zones gave "unknown" as the impact of every one.
- An outbreak feed was prose only, with the country in the title and no level.
- A hospital service that many catalogues still list no longer exists.

## Decision

**One YAML file per source under `sources/`, validated by `schema/source.schema.json`.** `scripts/check.sh` checks every file. The registry is packaged into the app image. The policy bundle's copy is generated from it and holds ids and attributes only ([0027](0027-policy-bundle-as-a-second-image.md)): the tier, the domains, the facilities, the maximum age and whether the source is link-only.

| Field | Holds |
| --- | --- |
| `id` | Stable, lower case, for example `us-nws-alerts` |
| `name`, `link` | The name and the page shown wherever the source is listed ([0020](0020-briefing-contract.md)) |
| `owner` | Who runs it, and the owner's type: `government`, `intergovernmental`, `ngo` or `commercial` |
| `tier` | Authority, 1 to 4 (below) |
| `domains` | Which assessment domains it serves ([0019](0019-findings-in-cap-vocabulary.md)). None, for a source that only lists facilities |
| `facilities` | Which kinds of facility it lists ([0031](0031-emergency-planning-policy.md)), if any |
| `coverage` | Named outlines, or `global` (below). Outside it the source is `not-covered` |
| `access` | The adapter type ([0022](0022-source-access-cache-and-evidence.md)), the address, the hosts it may be called on, how it is asked about an area, and the key it needs, if any |
| `licence` | The terms page, the required attribution, whether results may be stored and whether they may be redistributed, and the date the terms were read |
| `limits` | The source's stated rate limit |
| `max_age_hours` | How old a result may be and still count, in whole hours |
| `mapping` | The tables from the source's scale to finding levels ([0019](0019-findings-in-cap-vocabulary.md)), which field fills which part of a finding, how a record gets its area, and what an empty answer looks like ([0022](0022-source-access-cache-and-evidence.md)) |
| `link_only` | True for a source that is listed and never asked (below) |

**Authority tiers.** A tier says who has standing to issue the statement. It is not a quality score.

| Tier | Meaning |
| --- | --- |
| 1 | The body with legal authority over the area or hazard: it issues the warning, the closure or the order |
| 2 | Another government or intergovernmental body reporting on it |
| 3 | A recognised non-governmental organisation |
| 4 | Commercial or community data |

**The first catalogue is United States federal sources plus global feeds.** Adding a country is adding files. The list in `sources/` is the catalogue. This table is where it started, and each source is confirmed against its current terms before it is added:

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

**A source is asked only when it offers three things.**

| It must offer | Otherwise |
| --- | --- |
| An interface its owner provides for the purpose | Link-only |
| Terms that allow its results to be stored and reused | Link-only. Terms that allow display and forbid storage count as forbidding it, because a briefing is stored ([0039](0039-privacy-and-retention.md)) |
| For each record, an area: a geometry, or a name or code that resolves to one (below) | Link-only. A statement that cannot be placed cannot be said to concern a plan, or not to |

A level is not on this list. A source that publishes no level in its fields is mapped by the type of its records: the entry's table gives each type its levels. The table may say `Unknown`, and policy then treats the finding as unsettled ([0030](0030-verdict-thresholds.md)).

**Sources that are not asked are `link-only`.** They are listed in the briefing as "check this yourself", with the link. They never count as answered.

**No scraping.** A source is read through an interface its owner offers for the purpose.

**The licence is read by a person, and the reading is recorded.** The entry holds the terms page and the date it was read. The project owner reviews the reading in the change that adds the source. Storage and redistribution are separate permissions. A recorded response committed to this repository ([0022](0022-source-access-cache-and-evidence.md)) and a download pack ([0037](0037-downloads-and-offline-pack.md)) are both redistribution.

**Coverage is declared as outlines, and honoured.** Coverage names outlines kept in this repository, such as a country or a state, or it is `global`. A source covers a plan only when its coverage contains the whole envelope ([0017](0017-plan-model-and-assessment-envelope.md)). A plan that is partly outside is `not-covered` for that source. A plan in a place no required source covers gets "insufficient information" ([0030](0030-verdict-thresholds.md)), with the reason.

Outlines, and not boxes, because a box claims too much. A box around the contiguous United States contains Tijuana. A source asked about Tijuana would answer with nothing, and nothing would read as a clean result ([0029](0029-source-requirements-policy.md)).

**Every record gets an area before it is a finding** ([0019](0019-findings-in-cap-vocabulary.md)). The entry names how:

| Way | Used when |
| --- | --- |
| The record's own geometry | The source draws the area |
| The source's own geometry service | The record names a region the source can draw, such as a forecast zone. The geometry is fetched and kept as evidence, like any other response ([0022](0022-source-access-cache-and-evidence.md)) |
| An outline kept in this repository | The record names a country or a state by a code. The entry says which code list the source uses |
| The source's whole coverage | The statement is about all of it |

A record whose area cannot be resolved is a failure of the source, not a record to drop. The source is not reached ([0022](0022-source-access-cache-and-evidence.md)).

**A facility source lists places, not hazards.** It has no level tables and serves no domain. The app asks it for the hospitals, shelters or stations near the destination ([0031](0031-emergency-planning-policy.md)). Each facility in the briefing names its source and the time it was fetched. A facility source is not a line in the briefing's source ledger ([0020](0020-briefing-contract.md)), which lists what was asked about hazards.

## Consequences

- Policy, adapters, the briefing and the tests all refer to the same ids.
- The registry shows plainly what the app does not cover.
- Each entry needs a person to read the source's terms. That is the slow part of adding coverage, and it does not go away.
- Sources change their interfaces and terms. Entries go stale; the source status events ([0022](0022-source-access-cache-and-evidence.md)) show when one stops answering.
- The repository holds outlines of countries and states, and the code lists that name them. Near a border a coarse outline makes a plan `not-covered` that a finer one would cover. That errs towards "insufficient information".
- Some well-known sources are link-only: they publish prose with no area, or files with no interface, or terms that forbid reuse.

## Decided against

- **Letting the model search the web for advisories.** The set of sources would differ on every run, could not be required by policy, and would read pages of unknown standing. Revisit never for the verdict; possibly as `link-only` suggestions.
- **Sources listed in code.** Policy and the briefing could not see them, and adding one would be a code change.
- **A commercial aggregator of alerts.** One contract instead of many, but it puts a company between the user and the authority, and the briefing could no longer cite the issuer's own text.
- **Ranking sources by quality.** Judging quality is beyond this project. Authority is a fact that can be looked up.
- **Coverage as bounding boxes.** Simple, and no outlines to keep, but a box contains places the source says nothing about, and its silence there would count as a clean result.
- **Counting a source as covering a plan it partly covers.** The part outside would be assessed by nobody, and the briefing would not say so.

## Open questions

- Coverage beyond the United States: which countries next, and whether to accept a country with only tier 2 sources.
- How fine the outlines must be, and whether a plan that is partly covered should be assessed for the part that is.
- Whether a source with no area in its records, such as an outbreak notice that names a country only in its title, should be read by extraction ([0023](0023-fetched-text-is-untrusted-data.md)) instead of being link-only.

## References

- [0005](0005-topic-classes-local-and-shared.md), [0019](0019-findings-in-cap-vocabulary.md), [0022](0022-source-access-cache-and-evidence.md), [0029](0029-source-requirements-policy.md), [0031](0031-emergency-planning-policy.md)
