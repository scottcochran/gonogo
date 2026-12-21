# 0050. Facilities from the national structures data

- Status: Accepted
- Date: 2026-12-20

## Context

Every briefing carries an emergency plan, with the nearest hospital, shelter and staffed station ([0031](0031-emergency-planning-policy.md)). A facility source lists places, not hazards, and has no levels ([0021](0021-source-registry.md)). No facility source was read. So every emergency plan lacked its hospital, and no plan could reach `proceed` ([0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)).

Four facility sources are registered. Each was asked again on 2026-12-20.

| Source | Lists | What was found |
| --- | --- | --- |
| `us-cms-hospitals` | Hospitals | It refused the request, with "Access Denied", under a plain client name. It had refused three other names on 2026-12-10. A record has a street address and no position, and the project has no geocoder of addresses ([0024](0024-geocoding-and-routes-on-open-data.md)) |
| `us-usgs-structures` | Stations | It answers. It also has a layer of 6,581 hospitals and medical centres, each with a name and a position. There are 52,001 fire and ambulance stations, 18,189 police stations and 891 ranger stations. No record lacks a name. A layer of 6,934 ambulance services is apart from these |
| `us-fema-open-shelters` | Open shelters | It answers. No shelter was open, so no record has been seen. The service states no terms. Its records come from the American Red Cross |
| `osm-facilities` | All three | The OpenStreetMap Foundation runs no interface that answers about an area |

Every profile requires a hospital from a source of tier 2 or better. No profile requires a shelter or a station.

The briefing names the source of each facility by its id. A facility source is not a line of the ledger ([0021](0021-source-registry.md)), so the briefing held no name for it, and could not say that a list had not answered.

## Decision

**Hospitals come from the national structures data.** `us-usgs-structures` lists hospitals as well as stations. It is tier 2, which the profiles accept. Its stations are the fire and ambulance stations, the police stations and the ranger stations. The layer of ambulance services is not read: an ambulance comes to a call, and its base is not a place to go for help.

**`us-cms-hospitals` leaves the registry.** It cannot be asked, and what it holds could not be placed.

**Open shelters are read, and are not passed on.** The reading of the terms stays as it was: the app may store a shelter and show it in a briefing, and leaves it out of a download pack ([0037](0037-downloads-and-offline-pack.md)). No recording of the service is kept in the repository.

**OpenStreetMap's facilities wait for the routes.** Each cluster will hold an OpenStreetMap extract for routing ([0024](0024-geocoding-and-routes-on-open-data.md)). Whether the facilities are read from it is decided there. The entry stays, with no access.

**An entry says how its records become facilities.** A facility source has a `listing` where a hazard source has a `mapping`: the field that holds the name, and the kind each of its layers lists. It may name a field that says whether a place is open, with the values that mean it is. Any other value fails the answer, so a value nobody has seen is noticed.

**The app looks as far as the profile allows, and no farther.** Admission gives the profile's distance for each kind ([0031](0031-emergency-planning-policy.md)). Each layer is asked about a box that holds everywhere within that distance of the destination. A place farther off is not listed.

**Distance is in a straight line,** from the nearest edge of the destination. There is no router yet ([0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)).

**The nearest three of each kind are listed,** nearest first. Policy judges them, as before.

**Facility sources are asked with the hazard sources,** at the same time and under the same deadline, through the same client, cache and evidence store ([0022](0022-source-access-cache-and-evidence.md)). Every facility source that covers the destination's country is asked. The graph gains no stage: one more specialist does the asking ([0018](0018-assessment-graph.md)).

**The briefing names each list that was asked.** The emergency plan gains `lists`: each facility source asked, with its name, its link, the kinds it lists, whether it answered and when. The ledger stays the list of what was asked about hazards. `lists` is optional, since a version of the briefing may only gain fields ([0020](0020-briefing-contract.md)), and a briefing made before it still opens. One with no `lists` says that no place is listed, and does not say that none was found.

**A download pack marks a list it left out.** A pack leaves out the places of a source whose results may not be passed on ([0037](0037-downloads-and-offline-pack.md)). The line of that list stays, marked `withheld`, so the pack does not say that no shelter was found.

## Consequences

- A plan in the United States can have a whole emergency plan, once it also has a second way out. `proceed` still needs the sources and the routes that are not built.
- **The nearest hospital may have no emergency department.** The structures data lists hospitals and medical centres as one kind. It does not say what a place treats or when it is open. The briefing lists three, and the reader has to check.
- A hospital 40 km off in a straight line may be 90 km by road, or across a river with no bridge. The briefing says the distance is in a straight line.
- A station may not be staffed. The data does not say.
- A shelter is listed because it was open when the app asked. That says nothing of a plan weeks off. The briefing gives the time it was asked.
- **Nobody has seen a shelter record arrive.** The fields are known from the service's own description, and the value that means "open" is taken to be `OPEN`. The first real record either reads or fails where it can be seen.
- Outside the United States no facility source is read. A plan abroad has no hospital in its emergency plan, and cannot reach `proceed`.
- A large city has thousands of stations within 100 km. Each layer is read in pages of 2,000, under the limits every source is held to ([0022](0022-source-access-cache-and-evidence.md)).
- The policy tests and the briefing examples that named `us-cms-hospitals` name `us-usgs-structures`.

## Decided against

- **Keeping `us-cms-hospitals` as link-only.** A link-only source lists no facility ([0021](0021-source-registry.md)), and its page is a tool for comparing hospitals, not a list to check a plan against.
- **Asking the hospital data under a browser's name.** A source is asked under the app's own name or not at all ([0022](0022-source-access-cache-and-evidence.md)).
- **Reading OpenStreetMap through a public server run by others.** Those servers are a shared favour, with no owner the app could hold a reading of terms against.
- **Listing only the nearest of each kind.** If it is the wrong place, the reader has nothing else.
- **Listing a place beyond the profile's distance.** The box has corners, so some such places would be found and others at the same distance would not.
- **A facility source as a line of the ledger.** The ledger's statuses and domains are about hazards, and 0021 keeps the two apart.
- **Shelters asked for with a filter on their status.** A filter with the wrong word lists nothing, for ever, and nobody would know.

## Open questions

- Which hospitals have an emergency department. The hospital data of the Centers for Medicare and Medicaid Services says so, and cannot be asked.
- Facility sources outside the United States ([0031](0031-emergency-planning-policy.md)).
- Whether a shelter that is open today belongs in the briefing of a plan that starts next month.
- Distance by road, once there is a router.

## References

- [0018](0018-assessment-graph.md), [0020](0020-briefing-contract.md), [0021](0021-source-registry.md), [0022](0022-source-access-cache-and-evidence.md), [0024](0024-geocoding-and-routes-on-open-data.md), [0031](0031-emergency-planning-policy.md), [0037](0037-downloads-and-offline-pack.md), [0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)
- The structures data: <https://carto.nationalmap.gov/arcgis/rest/services/structures/MapServer>
- The open shelters: <https://gis.fema.gov/arcgis/rest/services/NSS/OpenShelters/MapServer>
