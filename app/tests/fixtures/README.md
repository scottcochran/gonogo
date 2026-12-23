# fixtures

Responses written by hand, for a source whose licence does not allow a recording of it to be committed, or that has held no record yet ([0021](../../../docs/adr/0021-source-registry.md), [0022](../../../docs/adr/0022-source-access-cache-and-evidence.md)).

Each is the same two files as a recording in [`../recordings/`](../../README.md#recordings): `<name>.body` and `<name>.meta.json`. The request in the meta file is the one the adapter sends. The body has the shape of a real answer, seen by asking the source once, and holds the source's own field names. The records in it are invented: no fire here is a real fire, no advisory a real advisory, and no storm or flood a real one.

| Source | Cases |
| --- | --- |
| `us-nifc-wildfires` | Two pages of incidents and one of perimeters, for a box over Colorado; both layers empty, for a box over Florida |
| `us-dhs-ntas` | One file with an elevated threat and an imminent threat. No advisory was in force when the feed was asked, so the shape of one is from the Department's description of the feed, and nobody has seen one arrive |
| `gdacs-alerts` | One list of a flood, a drought and a cyclone, and the outline of each. The cyclone's crosses the 180th meridian |
| `us-nhc-outlooks` | Where a storm may form, and the cones of storms. The licence allows a recording, and the one in [`../recordings/`](../../README.md#recordings) holds nothing: the season was over. The shape of a record is from the service's own list of its fields, and nobody has seen one arrive |
| `us-airnow` | Two points near one monitor with unhealthy air, and one point where the air is good. The shape is from what others recorded, and the first answers with a key, on 2026-12-23, had the same fields. The licence allows no recording |
| `us-fema-open-shelters` | Two open shelters, no shelter, and one whose status is a word the entry does not know. Its terms do not allow a recording. No shelter was open when it was asked, so the records are from the service's own list of its fields, and nobody has seen one arrive |
| `us-nifc-fire-history` | Six invented fires near Leadville, Colorado: two in one year, one with no size, one lit on purpose. And an answer with none |
| `us-fema-disaster-declarations` | Ten invented declarations in Colorado: in the season and out of it, in the county and out of it, for the whole state and for a reservation. And one state with nothing but a pandemic |

A fixture is tested like a recording: every value in it must have a row in the entry's mapping.
