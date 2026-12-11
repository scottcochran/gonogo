# shapes

The outline of each country, for a source that names a country by a code and draws nothing ([0021](../../docs/adr/0021-source-registry.md)). A finding needs an area. A government's travel advice is about Albania, not about a polygon, so the app looks the code up here.

| File | Holds | Written by |
| --- | --- | --- |
| `countries.geojson` | 250 outlines, one to a line, in the order of their codes | [`scripts/build-shapes.py`](../../scripts/build-shapes.py). Never edited by hand |

## Where the outlines come from

Natural Earth, release v5.1.2, which is in the public domain. The script reads two of its files, and checks each against a SHA-256 written in the script before it uses a byte.

| File | Gives |
| --- | --- |
| 1:50m map units | Every outline but one |
| 1:10m map units | Gibraltar, which the 1:50m file is too coarse to hold |

Map units, and not countries: a source's code list has French Guiana and Réunion as places of their own, and Natural Earth's countries fold them into France.

## What the script decides

**The code is ISO 3166-1 alpha-2.** Units that share a code are one outline: England, Scotland, Wales and Northern Ireland are `GB`.

**A place a source lists apart is written twice.** Once inside its country, and once alone.

| Code | Place | Also in |
| --- | --- | --- |
| `PT-20` | The Azores | `PT` |
| `IC` | The Canary Islands, cut out of Spain by a box | `ES` |

**Two units with no code are drawn in the country whose advice applies there.** Somaliland is in `SO`, and Northern Cyprus in `CY`. That says whose advice a plan there is given. It takes no view on a border. The Siachen Glacier is not drawn.

**Positions are rounded to three decimal places,** about a hundred metres. The outlines tell which country a plan is in, at the scale of a country. They are not a survey of a border: a plan within a few kilometres of one may touch both countries, and is then given the advice for both.

## Rebuilding

```sh
uv run --script scripts/build-shapes.py
```

It needs the network, so `scripts/check.sh` does not run it. The app's tests check the file it wrote: every code once, every ring closed and on the globe, every country a source covers or names present, and a list of places that must fall in the countries they should.

Governed by [0021](../../docs/adr/0021-source-registry.md).
