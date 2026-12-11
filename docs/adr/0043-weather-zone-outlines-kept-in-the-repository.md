# 0043. Weather zone outlines kept in the repository

- Status: Accepted
- Date: 2026-12-11

## Context

[0021](0021-source-registry.md) lists four ways to give a record its area. For a record that names a region the source can draw, such as a forecast zone, it says the outline is fetched from the source's own geometry service and kept as evidence. The Weather Service's alerts are that case, and asking them showed that this way does not fit.

On 2026-12-11 the Weather Service had 523 alerts in force. Ten drew their own outline. The other 513 named zones and drew nothing: 993 references to forecast zones, marine ones included, and 14 to counties. On an earlier day the alerts named 705 distinct zones. One zone's outline is one request, of up to 3.7 MB for a zone in Alaska. The client asks one host at most once a second, and an answer has 30 seconds ([0022](0022-source-access-cache-and-evidence.md)). The service's list of zones gives no outlines.

The Weather Service publishes every zone as files, in the public domain, a few times a year:

| File | Zones | Named in an alert as |
| --- | --- | --- |
| Public forecast zones | 4,157 | `forecast/MNZ060` |
| Coastal marine zones, with the Great Lakes | 569 | `forecast/ANZ535` |
| Offshore marine zones | 130 | `forecast/PZZ900` |
| Fire weather zones | 3,683 | `fire/WAZ658` |
| Counties | 3,352 | `county/MEC029` |

Every zone the 523 alerts named was in these files. The high seas file has five areas and no codes, and no alert named one.

The first two letters of every zone code are the state, territory or marine area, and the alerts service is asked about those same codes: `area=MN,AN`. An area with no alert in force is answered with an empty collection.

## Decision

**The outlines of the Weather Service's zones are kept in this repository,** in `sources/shapes/`, like the countries' ([0021](0021-source-registry.md)). One file holds each of the three kinds an alert names: forecast zones (public, coastal marine and offshore), fire weather zones and counties. Each outline is keyed by its kind and code as the alerts name it: `forecast/MNZ060`.

**A script writes them from the Weather Service's files.** It names each file and checks it against a SHA-256 before it reads a byte, as the countries' script does. It is run by hand when the Weather Service publishes a new set. Each outline is simplified to within about a kilometre (0.01 degrees) and rounded to three decimal places. The three files come to about 10 MB.

**An alert that draws its own outline is placed by it.** An alert that does not is placed on every zone it names, as one area.

**A zone that is not in the repository is fetched from the source's own geometry service,** as [0021](0021-source-registry.md) says, and only that zone. The outline is kept as evidence and cached like any response. A fetched zone counts towards the answer's pages and its time. A zone that cannot be fetched, or comes with no outline, leaves the source not reached. So a change of zones between two runs of the script costs a few requests, and does not stop the source.

**The alerts are asked about the areas whose zones the envelope touches.** The adapter finds every kept zone that shares a point with the envelope and asks about the first two letters of their codes, in one request. An envelope that touches no zone is not asked about, and the source is not reached: nothing was said. The records about somewhere else are set aside and counted ([0022](0022-source-access-cache-and-evidence.md)).

**This narrows [0021](0021-source-registry.md).** Its table of ways to place a record stands. For the Weather Service's zones the outline kept in the repository comes first, and the geometry service is asked only for a zone that is not there.

## Consequences

- The weather alerts can be answered in two requests, or a few more after a change of zones, instead of hundreds.
- The repository grows by about 10 MB, and by that again, less what is unchanged, each time the zones are rebuilt. Git compresses the files to about a third.
- A plan within about a kilometre of a zone's border may be given that zone's alerts too. That errs towards a finding, not away from one.
- The kept zones fall behind the Weather Service's between runs of the script. The source keeps answering, and each zone it fetches shows that the script is due. The script that asks every source once ([0022](0022-source-access-cache-and-evidence.md)) reports how many zones were fetched.
- A test requires every zone named in a recording to be kept, so a recording made after a change of zones fails until the script is run.
- Zones are a code list the app loads beside the countries. Loading 11,600 outlines adds about a second at start.

## Decided against

- **Fetching each zone's outline, as [0021](0021-source-registry.md) said.** Hundreds of requests at one a second do not fit 30 seconds, and one outline can be several megabytes.
- **Fetching each zone once and keeping it in the cache for weeks.** It needs no files in the repository, but a cold cache, a new cloud or a new run of the cache cannot answer in time, and the first plans of a day would be unsettled for want of outlines. Revisit if the zones change more often than the script can be run.
- **Kept zones only, with no fetch.** One new zone would leave the source not reached across the whole country until a person ran the script.
- **Counties by their FIPS code, from the census.** Simpler and smaller, but marine and fire zones have no county, and a forecast zone is often part of a county.
- **More detail.** At 500 metres the files are 15 MB, and at 250 metres 24 MB. The envelope is already widened by policy margins ([0017](0017-plan-model-and-assessment-envelope.md)), so the finer border buys little.
- **Asking the alerts service about a point.** It answers for one point, an envelope is an area, and the finding still needs an outline.

## Open questions

- How often the script is run. Each set of zones is announced weeks before it takes effect.
- The high seas areas have no codes. If an alert ever names one, it is fetched like any zone that is not kept.

## References

- [0017](0017-plan-model-and-assessment-envelope.md), [0021](0021-source-registry.md), [0022](0022-source-access-cache-and-evidence.md)
- The Weather Service's zone files: <https://www.weather.gov/gis/PublicZones>, <https://www.weather.gov/gis/MarineZones>, <https://www.weather.gov/gis/FireZones>, <https://www.weather.gov/gis/Counties>
- The alerts service: <https://www.weather.gov/documentation/services-web-api>
