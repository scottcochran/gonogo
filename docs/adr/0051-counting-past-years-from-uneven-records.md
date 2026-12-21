# 0051. Counting past years from uneven records

- Status: Accepted
- Date: 2026-12-20

## Context

A plan made far ahead rests on the record of past years: in how many of them did something happen here, at this time of year ([0025](0025-seasonal-and-historical-baselines.md))? Three catalogues that can be asked are registered. The numbers they are counted with are in policy. Each was asked about several places on 2026-12-21, and they do not all answer that question.

| Source | An event has | The record |
| --- | --- | --- |
| `us-usgs-earthquake-history` | A time, a point and a magnitude | Reaches now |
| `us-nifc-fire-history` | A year and an outline. **No date:** the one date is when the record was made | **Whole to 2019 only.** 3,217 fires for 2019, 151 for 2020, fewer than 100 for each year after |
| `us-fema-disaster-declarations` | The days it began and ended, its type and its county. **No outline** | Reaches now |

Counted as 0025 describes, the fire record would mislead in two ways. The years since 2019 would count as nearly free of fire. And a count for the plan's season cannot be made at all.

0025 left open what a disaster declared by county says about a plan.

## Decision

**Fires are counted twice, and each count says what it is.** The fire record is counted over whole calendar years, and the declared disasters over the plan's season. Neither is dropped, and the two are not joined.

| Source | Counted over | The finding says |
| --- | --- | --- |
| `us-nifc-fire-history` | The 20 years to 2019, the whole of each | "in 9 of the 20 years to 2019, at any time of year" |
| `us-fema-disaster-declarations` | The last 20 of the plan's seasons that have passed | "in 5 of the last 20 years, within 4 weeks of these dates" |
| `us-usgs-earthquake-history` | The last 50 years, the whole of each | "in 6 of the last 50 years" |

**An entry says to which year its record is whole.** Years after it are not counted as quiet. They are not counted. A person moves the year when the record grows.

**A source with no dates is counted over whole years,** whatever part of a year policy asks for. Policy's bands are used as they are. A whole year holds more than a season, so such a count can only be too high.

**A declared disaster counts when it names a county the envelope touches, or the whole state.** The finding says "in a county this plan touches", and is placed on those counties. A declaration for a reservation or a school district has no outline here and is not counted.

**Storms and floods are counted from declared disasters.** They are the only record of them that can be asked. The types that count as fire, and as storm or flood, are a table in the entry. The types that are known and not counted are listed there too. A type in neither fails the answer, so it is noticed.

**A season is the plan's dates, widened, moved back a year at a time.** The first is the latest that is wholly past. A year either has an event or has not: ten fires in one summer are one year. An event counts when any of it falls in the season.

**An event with no stated size counts.** Nobody has said that it was small. Fires lit on purpose do not count.

**One finding for each source and category.** It has the levels of policy's band, the urgency `Future` and the response `None`. Its headline is written by code, from fixed words, since the source has none for a count. A count of none is the source saying there is nothing.

**An entry has a `history` in place of a mapping.** It names the fields. Policy holds every number: the years, the weeks, the smallest event and the bands ([0025](0025-seasonal-and-historical-baselines.md)).

This narrows 0025. The rest of it stands.

## Consequences

- A plan months ahead gets something true and dated, in place of "nothing found".
- **The season of fire is known only from fires that were declared disasters.** Most fires are not. In much of the West the season will look quieter than it is. The count for whole years stands beside it.
- **Fires since 2019 are missing from the first count.** Some of the largest on record are among them.
- A county is large. A flood at the far end of it counts for a plan that touches a corner.
- **A plan on a reservation is told too little.** Its own declarations are not counted. Those of the county and the state are.
- A disaster is declared when a government asks for help with the cost. That follows money and politics as well as weather.
- An earthquake counts when it began inside the envelope. A strong one just outside is not counted.
- A state's declarations are asked for whole, so the answer in the cache serves every plan there. The largest seen, Texas, was under a megabyte.
- **FEMA's terms ask for words the briefing does not show yet:** that FEMA cannot vouch for the data or for an analysis made from it. They must be shown before the app is open to the public.

## Decided against

- **Counting the last 20 years of the fire record as they stand.** Seven of them would be nearly empty because nobody has written those fires down.
- **Leaving the fire record out.** It is the only one that says a fire burned in this place, and not in this county.
- **Leaving out the declared fires, as a second count of the same thing.** They are the only ones with dates, and the only ones since 2019.
- **Taking the date the record was made for the date of the fire.** Many are years later.
- **Joining the two counts into one.** They are over different years and different areas.
- **Counting droughts and pandemics.** They last for years, or are declared everywhere at once.

## Open questions

- A record of fires with dates that reaches now. The Center publishes one of where fires started, which has not been asked.
- An outline for each reservation, so that its declarations can be counted.
- Where the words a licence asks for are shown in a briefing.

## References

- [0019](0019-findings-in-cap-vocabulary.md), [0021](0021-source-registry.md), [0022](0022-source-access-cache-and-evidence.md), [0025](0025-seasonal-and-historical-baselines.md), [0029](0029-source-requirements-policy.md), [0030](0030-verdict-thresholds.md), [0043](0043-weather-zone-outlines-kept-in-the-repository.md)
- OpenFEMA's list of declarations: <https://www.fema.gov/openfema-data-page/disaster-declarations-summaries-v2>
- The fire record: <https://data-nifc.opendata.arcgis.com/datasets/nifc::interagencyfireperimeterhistory-all-years-view/about>
