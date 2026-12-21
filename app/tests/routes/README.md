# tests/routes

Answers of the router ([0024](../../../docs/adr/0024-geocoding-and-routes-on-open-data.md)), recorded on 2026-12-21 from Valhalla 3.9.3 on this project's own machine, over Minnesota's roads of 2026-12-20. Each file holds the question, the status and the answer as it came. The tests answer from them and run no router.

| File | Asks |
| --- | --- |
| `drive.json`, `walk.json` | Lutsen to Grand Marais, along Lake Superior |
| `through.json` | The same, through a point between them: two legs |
| `avoid.json` | The same, with the shore road ruled out at one point |
| `lake.json` | From a point in the lake. The router starts from a road 22 km away |
| `outside.json` | From Denver, where this data has no roads |
| `too-far-to-walk.json` | Minneapolis to Grand Marais on foot |

The routes are drawn from OpenStreetMap, © OpenStreetMap contributors, under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/).
