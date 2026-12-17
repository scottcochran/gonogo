# 0047. A forecast is asked at points on a fixed grid

- Status: Accepted
- Date: 2026-12-16

## Context

[0022](0022-source-access-cache-and-evidence.md) lets an entry say that its source is asked about a point, and does not say which point. The Weather Service's forecast is the first source asked that way. Policy requires it for weather when a plan is near its date ([0029](0029-source-requirements-policy.md)).

A plan is an area. Its envelope can be a campsite with a radius, or a corridor hundreds of kilometres long ([0017](0017-plan-model-and-assessment-envelope.md)).

Asking the service on 2026-12-16 showed the following:

- A forecast is two requests. The answer for a point gives the address of the forecast for the grid cell the point is in.
- Each new request took about five seconds. One source has 30 seconds for its whole answer, and requests to one host start at least a second apart ([0022](0022-source-access-cache-and-evidence.md)).
- A point at sea is answered as `marine`, and has no forecast here. A point in another country is an error.
- A forecast holds about fourteen periods, a day and a night for each of seven days. Every place always has one, in fair weather as in foul.
- Each period gives its weather in words and as an icon. The words have no fixed list. The icons have one, of 34 codes, which the service publishes.

A finding needs an area ([0021](0021-source-registry.md)), and every finding that does not block a plan becomes a condition in its briefing ([0030](0030-verdict-thresholds.md)).

## Decision

**The envelope is covered by the squares of a grid, and each square is asked about once, at one point.** The grid is fixed on the globe, not on the plan. What the forecast says of the point is taken to hold for the whole square, and the square is the finding's area.

**At most eight squares are asked about.** A square starts at a quarter of a degree a side, about 28 km from north to south. While the envelope touches more than eight, the side grows by a quarter of a degree. So a long route is sampled more coarsely than a short one, and none is refused for its length. Eight is a first value, held with the client's other numbers.

**Only land the source covers is asked about.** Land is the outlines of the Weather Service's counties, kept in the repository ([0043](0043-weather-zone-outlines-kept-in-the-repository.md)). The point is the one farthest from the edges of what the square, the envelope and the land share. An envelope that touches no such land is not asked about, and the source is not reached.

**The requests of one answer overlap.** They still start a second apart. Every one must succeed, or the source is not reached. A point the service calls `marine` is passed over. If every point is, the source is not reached.

**A period is read by its icon's code.** The entry gives each of the 34 codes a level, or lists it as quiet. A code in neither is `Unknown`. A period whose icon has two codes is two findings.

**Fair weather is not a finding.** The quiet codes are the five that are only cloud. A forecast in which every period of the plan's time is quiet is the source saying that there is nothing. The list is in the entry, where it is reviewed like the levels.

**A forecast that holds no period of the plan's time is not reached.** It did not say that the weather is fair. It said nothing.

## Consequences

- A forecast can be asked for any plan, in at most sixteen requests. Three plans asked live took 7 to 15 seconds.
- A long route is sampled coarsely. A mountain pass between two points can have weather that neither shows. The Weather Service's alerts are asked about the whole envelope, and carry what is expected to do harm.
- A square can reach past a shore or a border, and so can its finding. That errs towards a finding on the plan.
- Two plans near each other may share a grid cell of the service's, and then the cache answers the second request.
- **A gap can be silent.** If the forecast reaches part of the plan's time, the rest is not mentioned. The same holds for the part of an envelope at sea, as long as one point is on land. Until the first open question is settled, an answer of "nothing" can be about less than the whole plan.
- Wind is seen only where the icon shows it. The speed in the forecast is not read.

## Decided against

- **One point, in the middle of the envelope.** The middle of a long route speaks for neither end, and may be at sea.
- **The destination only.** The way in and the way out are part of the plan, and a closed pass is a common reason to turn back.
- **A point every few kilometres.** It does not fit the time one source has. Revisit if the service answers faster, or offers a forecast for an area.
- **Points at equal distances along each route.** It fits a corridor and not an area, and each plan would ask about points of its own.
- **Doubling the squares until they fit.** Simpler to say. A route of 450 km went from squares of one degree to squares of two, when a size between them was enough.
- **Each period a finding.** Every plan would carry fourteen or more conditions about clear sky, and the one about snow would be lost among them.
- **Reading the forecast's words.** They have no fixed list, so a level from them would be a guess, and fetched text is not trusted ([0023](0023-fetched-text-is-untrusted-data.md)).
- **The service's raw grid data.** It gives amounts of snow, wind and cold for each cell, hour by hour, and would allow finer levels. It is a larger answer, and needs thresholds nobody has set. Revisit when the levels are reviewed.

## Open questions

- How the briefing says that a source answered for part of a plan: some of its days, or some of its area. The finding and the briefing have no place for it yet.
- Whether eight points, and a quarter of a degree, are right. Both are first values.
- The level of each code, and which codes are quiet. They are provisional, and the project owner's to set ([0019](0019-findings-in-cap-vocabulary.md)).

## References

- [0017](0017-plan-model-and-assessment-envelope.md), [0021](0021-source-registry.md), [0022](0022-source-access-cache-and-evidence.md), [0029](0029-source-requirements-policy.md), [0030](0030-verdict-thresholds.md), [0043](0043-weather-zone-outlines-kept-in-the-repository.md)
- The service: <https://www.weather.gov/documentation/services-web-api>
- Its list of icons: <https://api.weather.gov/icons>
