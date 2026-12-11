# fixtures

Responses written by hand, for a source whose licence does not allow a recording of it to be committed ([0021](../../../docs/adr/0021-source-registry.md), [0022](../../../docs/adr/0022-source-access-cache-and-evidence.md)).

Each is the same two files as a recording in [`../recordings/`](../../README.md#recordings): `<name>.body` and `<name>.meta.json`. The request in the meta file is the one the adapter sends. The body has the shape of a real answer, seen by asking the source once, and holds the source's own field names. The records in it are invented: no fire here is a real fire.

| Source | Cases |
| --- | --- |
| `us-nifc-wildfires` | Two pages of incidents and one of perimeters, for a box over Colorado; both layers empty, for a box over Florida |

A fixture is tested like a recording: every value in it must have a row in the entry's mapping.
