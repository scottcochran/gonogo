# 0054. A place looked up by name is picked by the user

- Status: Accepted
- Date: 2026-12-21

## Context

Place names come from GeoNames and the USGS Geographic Names Information System, held where the app runs. A lookup returns candidates and the user picks one ([0024](0024-geocoding-and-routes-on-open-data.md)). How the two lists are joined, what a lookup matches, and what a pick does to the plan were not decided.

Both lists were measured for Minnesota on 2026-12-21.

| | GeoNames | USGS |
| --- | --- | --- |
| Dated | 2026-12-21, published daily | 2026-11-02 |
| Names in the state | 49,420 | 20,083 |
| Holds | Towns with their population, water, landforms, parks, campgrounds, trails, buildings | Towns, water and landforms. No parks, campgrounds or trails |
| Same name within 5 km in the other | | 98.6%, half of them within a metre |
| Licence | CC BY 4.0 | Public domain |

The 279 USGS names that GeoNames lacks are few, and some matter. The lake whose official name is Bde Maka Ska is still "Lake Calhoun" in GeoNames.

**One name is many places.** The state has 118 places called Long Lake and 3,726 names borne by more than one place.

## Decision

**GeoNames is the list, and the USGS adds what it lacks.** A USGS name is left out when GeoNames has the same name within 1 km. Both names of a renamed place can then be found. Names marked historical are left out of both: the place is gone.

**A lookup matches words.** Every word given must begin a word of the place's name, its other names, its county or its state, and at least one must be in a name. Capitals, accents and punctuation do not count, and "St", "Mt" and "Ft" are read as "Saint", "Mount" and "Fort". So "Long Lake, Itasca County" and "Grand Marais, MN" both work. A misspelt name is not found.

**Every candidate says what it is and where:** its name, its kind in plain words, its county and state, and how far it is from the nearest town. The town tells two Long Lakes in one county apart. The exact name comes first, then towns by population, then the outdoors, then buildings. Twenty are shown, with the count of all. No county of Minnesota has more than 18 places of one name, so a name and its county reach every one.

**Nothing is picked for the user,** even when there is one candidate. The name may have been misread from their request.

**A pick marks a point, and the user can move it.** The screen says that a name gives one point: near the middle of a lake or a park, at the mouth of a stream. The plan takes the picked name and the point, as if the user had marked it. The assessment's radius is drawn round that point ([0017](0017-plan-model-and-assessment-envelope.md)).

**On one machine the names are one SQLite file for one state,** built by a script and kept outside the repository ([0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)). Without it, places are marked by hand as before.

**The name looked up is not logged.** It goes in the body of a request, while the run waits for its plan ([0039](0039-privacy-and-retention.md)).

**GeoNames is credited where its names are offered,** as its licence asks, with the date of each list.

## Consequences

- A user who names a place no longer has to find it on the map. They still see it there before they confirm.
- A large park is assessed as a radius round one point. The user must move the point to where they will be.
- Churches, schools and post offices are in the list. They come last.
- The two lists are fetched over HTTPS and neither publishes a checksum. A file with no places for the state is refused.

## Decided against

- **GeoNames alone.** It is one file fewer, and keeps a name the state no longer uses.
- **The USGS alone.** It has no parks, campgrounds or trails, which are where the plans go.
- **Looking up while the user types.** Each keystroke would send part of where they are going, and a list that changes under a screen reader is hard to follow.
- **Marking the place at once when one candidate matches.** It would hide a wrong guess.
- **Guessing at misspelt names.** In a list this dense a near miss is usually another lake.

## Open questions

- Street addresses, which [0024](0024-geocoding-and-routes-on-open-data.md) gives to the Census Bureau's geocoder. They leave the machine, and are not built yet.
- Whether a download pack must credit GeoNames when a place in the plan came from it. The plan does not say where a point came from.
- Whether a park should be assessed as its whole area, from the outlines the registry already holds ([0049](0049-a-source-that-speaks-only-for-sites.md)).
- The load into Postgres in each cluster, which waits for the clouds.

## References

- GeoNames `US.zip`, `admin2Codes.txt` and readme; USGS Domestic Names, `DomesticNames_MN_Text.zip` and its metadata
- [0017](0017-plan-model-and-assessment-envelope.md), [0024](0024-geocoding-and-routes-on-open-data.md), [0039](0039-privacy-and-retention.md), [0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)
