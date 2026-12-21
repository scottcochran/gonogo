# tests/names

A few lines of each list of place names the app is built from ([0054](../../../docs/adr/0054-a-place-looked-up-by-name.md)), cut on 2026-12-21. The tests join them as `scripts/build-names.sh` joins the whole lists.

| File | From |
| --- | --- |
| `geonames.txt` | GeoNames, `US.zip` of 2026-12-21. The other names of each place are cut to a few |
| `counties.txt` | GeoNames, `admin2Codes.txt` |
| `usgs.txt` | U.S. Geological Survey, Domestic Names, `DomesticNames_MN_Text.zip` of 2026-11-02 |

The names of GeoNames are © [GeoNames](https://www.geonames.org/), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Those of the USGS are in the public domain.
