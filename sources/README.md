# sources

One file per source, validated against [`../schema/source.schema.json`](../schema/README.md). This is the registry: the one list of sources that policy, the adapters, the briefing and the tests refer to ([0021](../docs/adr/0021-source-registry.md)).

```yaml
# yaml-language-server: $schema=../schema/source.schema.json
# Watches, warnings and advisories for the United States, issued by the
# National Weather Service's forecast offices.
id: us-nws-alerts
name: National Weather Service alerts
link: https://www.weather.gov/alerts
owner:
  name: National Weather Service
  type: government
tier: 1
domains: [weather]
facilities: []
coverage:
  countries: [US, PR, GU, VI, AS, MP]
max_age_hours: 1
link_only: false
licence:
  terms: https://www.weather.gov/disclaimer
  read: "2026-12-10"
  store: true
  redistribute: true
  attribution: National Weather Service
  conditions:
    - Do not claim the information as your own.
    - Do not use it in a way that implies the Weather Service endorses or is tied to the app.
    - Do not change its content and then present it as official government material.
# An alert draws its own outline, or names the zones it is about and draws
# nothing. Most draw nothing. The zones' outlines are kept in sources/shapes,
# and one that is not kept is fetched from the same host (ADR 0043).
access:
  adapter: geojson
  addresses:
    - https://api.weather.gov/alerts/active
  hosts: [api.weather.gov]
  area: zones
  query:
    # Only real alerts: the service also carries tests and exercises.
    fixed:
      status: actual
    # The states and marine areas the envelope's zones are in, such as
    # area=MN,LS. Each zone's code begins with one.
    zones:
      parameter: area
      address: https://api.weather.gov/zones
# The Weather Service has a limit and does not publish it.
limits:
  stated: false
```

| Field | Holds |
| --- | --- |
| `id` | Stable and lower case. The file is named `<id>.yaml` |
| `name`, `link` | The name and the page shown wherever the source is listed. The link is for a person to read, not the address an adapter calls |
| `owner` | Who runs it, and the owner's type: `government`, `intergovernmental`, `ngo` or `commercial` |
| `tier` | Authority, 1 to 4. It says who has standing over the area or hazard, not how good the data is |
| `domains` | The assessment domains it serves. Empty for a source that only lists facilities |
| `facilities` | The kinds of facility it lists, for the emergency plan: `hospital`, `shelter`, `station` |
| `coverage` | Where it speaks: `global`, or one of `countries`, `states`, `world_except` and `sites`. A source covers a plan only when its coverage contains the whole plan |
| `max_age_hours` | How old a result may be and still count |
| `link_only` | True for a source that is listed for the user to check by hand and is never asked |
| `link_only_because` | Why it is not asked: `no-interface`, `terms` or `no-area` |
| `licence` | The reading of its terms: the page, the day it was read, whether results may be stored and passed on, the credit, and what else is asked |
| `access` | How it is asked: the adapter, each address, the hosts a request may go to, how it is asked about an area, the name of its key, and the parameters of a request |
| `limits` | The rate limit its owner states, or that none is stated |
| `mapping` | How one of its records becomes a finding |
| `listing` | For a facility source, in place of a mapping: how one of its records becomes a facility |

## A source that is asked

**It declares its coverage and has its licence read.** The schema refuses an asked source without both, and one whose licence does not allow storing.

**Coverage names outlines by code.** `countries` and `world_except` take ISO 3166-1 codes, and `states` takes ISO 3166-2 codes such as `US-WA`. `US` is the fifty states and the District of Columbia: a territory has a code of its own. The outlines are in [`shapes/`](shapes/README.md). A state has none of its own: a plan is inside some states when every county it touches is theirs and it touches no other country.

**A source may speak only for sites.** `sites: park` covers a plan that touches a park, and no other ([0049](../docs/adr/0049-a-source-that-speaks-only-for-sites.md)). The silence of such a source says nothing of the land outside, so it never shows that the way out is open.

**Coverage is where the tier holds.** The Geological Survey locates earthquakes worldwide, and is the authority only for the United States. Its entry claims the United States.

**A government's advice about abroad says nothing of home.** The United Kingdom's travel advice covers `world_except: [GB]`.

## How a source is asked

`access` and `limits` come together, or not at all ([0022](../docs/adr/0022-source-access-cache-and-evidence.md)).

| Field | Holds |
| --- | --- |
| `adapter` | The access pattern, and so the adapter that reads the source: `arcgis`, `geojson`, `json` or `xml` |
| `addresses` | Where the first request goes, with no query. One for most sources. One for each layer, where the owner publishes in layers |
| `hosts` | Every host a request may go to. A redirect to any other host is not followed |
| `area` | How it is asked about an area: `box`, `point`, `states`, `countries`, `zones`, `sites` or `none` |
| `key` | The `name` its key is read under, from the environment, and the `header` or the `parameter` it is sent in. Absent when it needs none |
| `query` | The parameters of a request. Absent until an adapter reads the source |

| `area` | The source is asked |
| --- | --- |
| `box` | With the box around the envelope |
| `point` | At points spread over the envelope, each standing for a square ([0047](../docs/adr/0047-forecasts-asked-at-points-on-a-fixed-grid.md)) |
| `states` | By the codes of the states the envelope touches |
| `countries` | By the countries it touches |
| `zones` | By the states and marine areas of the Weather Service's zones it touches, with the records outside the envelope set aside ([0043](../docs/adr/0043-weather-zone-outlines-kept-in-the-repository.md)) |
| `sites` | By the codes of the sites it touches, such as parks ([0049](../docs/adr/0049-a-source-that-speaks-only-for-sites.md)) |
| `none` | Not about an area. The whole feed is fetched, and the records outside the envelope are set aside |

**A person asks each address once before writing it.** An address that was guessed, or copied from a catalogue, may no longer answer. What the answer showed that the adapter must know goes in a comment above `access`.

**Every address is on a listed host.** The app refuses a registry where one is not. A host with no address is allowed: a further request the answer needs, such as the outline of a zone, may go there.

**The key is a name, never the key.** `AIRNOW_API_KEY` is where the app looks. The key itself comes from the secret store in a cluster and from the untracked `.env` on a workstation ([0012](../docs/adr/0012-identity-and-secrets.md)). The name must end in `_API_KEY`, so that an entry cannot have another secret sent to a source.

**A key goes in a header where the source takes one.** An address is written to more logs than a header is. AirNow takes its key only in the address. The client adds the key as it sends the request, so it is in no recording, no cache key and no message ([app](../app/README.md)).

**A limit is written as its owner states it.** `stated: true` gives `requests` in `seconds`, and the `page` that says so. `stated: false` means no number was found: the owner gives none, or keeps it to itself. It does not mean there is no limit. The app's own limiter is set below either.

**An asked source with no `access` cannot be asked yet.** Nobody has found where. A comment at the end of its file says what was tried.

**A link-only source has neither field.** It is never asked.

## The parameters of a request

`query` says what this source calls things. The adapter knows the protocol: how a box, a time and a value are written ([0022](../docs/adr/0022-source-access-cache-and-evidence.md)).

```yaml
  query:
    fixed:
      format: geojson
      eventtype: earthquake
      minmagnitude: "2.5"
      orderby: time-asc
    box:
      west: minlongitude
      south: minlatitude
      east: maxlongitude
      north: maxlatitude
    window:
      start: starttime
      end: endtime
```

| Field | Holds |
| --- | --- |
| `fixed` | Parameters sent on every request, as text. A number is written in quotes |
| `box` | The names of the four parameters that carry the box around the envelope, in degrees |
| `window` | The names of the two parameters that carry the start and the end of the time asked about |
| `page` | For a source that answers in pages: `size`, the number of records one request asks for |
| `countries` | For a source asked by country: `list`, the code list in [`shapes/`](shapes/README.md) that holds the source's own names for countries |
| `zones` | For a source asked by zones: `parameter`, which carries the areas, and `address`, where a zone that is not kept is fetched |
| `recent` | For a source asked about the last days and not the plan's: `start` and `end`, the names of the two parameters, and `days`, how many |
| `outlines` | For a source that draws each record's area in an answer of its own: `address`, where they are, and `without`, the shapes in one to leave out, by a `field` and its `values` |
| `point` | For a source asked by point. In the `geojson` pattern: `follow`, the field of the answer for a point that holds the address of its forecast. In the `json` pattern: `latitude` and `longitude`, the names of the two parameters |
| `sites` | For a source asked about sites: `parameter`, which carries their codes, and `field`, the field of a record that says which site it is about |

**A source asked by box names the box, unless its pattern does.** The schema refuses `area: box` without `box`, and `box` under any other `area`. A feature service (`arcgis`) takes the box in a parameter the protocol names, so its entry has no `box`.

**A feature service answers in pages.** Its entry gives the page size and fixes `where`, `outFields` and `orderByFields`: pages are only stable in a fixed order. The adapter asks each layer until the service says there is no more. An answer whose last page was not reached is not an answer.

**A source asked by country is asked once for each country the envelope touches.** The request is the address, and then the source's name for the country as one more part of it. Every page asked for must arrive, or the source is not reached. An envelope that touches no country in the list is not asked about, and that is not reached either: nothing was said. The schema refuses `area: countries` without `countries`, and `countries` under any other `area`.

**A source asked by zones is asked once, about every area its zones are in.** The zones the envelope touches are found in [`shapes/`](shapes/README.md), and the first two letters of each code, a state or a marine area, go in one parameter. An envelope that touches no zone is not asked about, and is not reached. A zone a record names that is not kept is fetched from the entry's `address` before any record is placed; every zone fetched must arrive, or the source is not reached.

**A source asked by point is asked at no more than eight.** The envelope is covered by the squares of a grid, larger ones for a longer way, and each square on land the source covers is asked about once ([0047](../docs/adr/0047-forecasts-asked-at-points-on-a-fixed-grid.md)). For a forecast, each point is two requests: what the source says of the point, and the forecast that leads to. A point the source says is at sea is passed over. In the `json` pattern each is one, and a point the source has nothing to say of is passed over. If every point is, or any request fails, the source is not reached. A record that several squares were given is one finding, on all of them.

**A source asked about sites is asked once, about every one the envelope touches.** The sites are found in [`shapes/`](shapes/README.md), and their codes go in one parameter. Each record is placed on the whole of its site ([0049](../docs/adr/0049-a-source-that-speaks-only-for-sites.md)). A record about a site that was not asked about is not understood.

**A source may be asked about recent days.** A list of disasters that have happened has none for the days of a plan. So the question is about the days up to now, and the plan's own are not sent. An event still going on is in it.

**An outline in an answer of its own is fetched before any record is placed.** The record gives its address. That is fetched text, so it is followed only if it is the address the entry names. Every outline must arrive, or the source is not reached. An outline that draws no area is not understood: the record is never put back on its middle point.

**A fixed parameter narrows what is asked for, and so what can be found.** `minmagnitude` leaves out the smaller earthquakes. A comment above it says why.

## How a source is read

`mapping` says which field of a record fills which part of a finding ([0019](../docs/adr/0019-findings-in-cap-vocabulary.md), [0022](../docs/adr/0022-source-access-cache-and-evidence.md)). A source with a mapping must have a `query`.

```yaml
mapping:
  nothing: no-features
  area: geometry
  name: {field: place}
  kind: {value: incident}
  domain: {value: hazards}
  category: {value: Geo}
  severity:
    field: mag
    bands:
      - {below: 5, is: Minor}
      - {below: 6, is: Moderate}
      - {below: 7, is: Severe}
      - {is: Extreme}
  urgency: {value: Past}
  certainty:
    field: status
    table:
      automatic: Likely
      reviewed: Observed
  response: {value: "None"}
  headline: {field: title}
  link: {field: url}
  issued: {field: updated, time: epoch-ms}
  effective: {field: time, time: epoch-ms}
```

A part is filled in one of four ways.

| Way | Written | Fills |
| --- | --- | --- |
| A fixed value | `{value: incident}` | `kind`, `domain`, `category`, `response`, and any level |
| A field | `{field: title}` | `name`, `headline`, `link` |
| A field and a table | `field` and `table` | A level: `severity`, `urgency` or `certainty` |
| A field and bands | `field` and `bands` | A level, from a number |

| Field | Holds |
| --- | --- |
| `nothing` | How the source says it has nothing. `no-features`: a feature collection that is whole and holds no feature. `no-records`, for the `json` and `xml` patterns: the records are looked for where the mapping says, and there are none. `never`, for the `json` pattern: each answer is one record, and the source has one for every place it is asked about. `all-quiet`, for a source asked by point: every record about the time asked is one the entry calls quiet |
| `area` | How a record is placed. `geometry`: by the outline or the point the record carries. `country`: by the outline kept in [`shapes/`](shapes/README.md) for the country the record names. `coverage`: by the whole of the source's coverage, which must list countries. `zones`: by its own outline if it draws one, and otherwise by the outlines of the Weather Service's zones it names. `outlines`: by the area the source draws for it in an answer of its own. `tile`: by the square its point stands for. `site`: by the whole of the site it is about |
| `code` | For `area: country`: the field that holds the country's code, and the code list the source uses. `iso-3166-1-alpha-2`, or `gov-uk-names`: the United Kingdom's own names |
| `records` | For the `json` pattern: the property of the answer that holds the list of records. For the `xml` pattern: the name of the element that is one record. Left out where `nothing` is `never` |
| `total` | For the `json` pattern: the property of the answer that says how many records there are. An answer that holds another number was cut off, and is not an answer. Optional |
| `root` | For the `xml` pattern only: the name of the answer's outermost element. The records are its children |
| `mapper` | The named mapper that prepares each record first. Optional |
| `layout` | For a source asked by point: the named layout that takes the records out of an answer |
| `quiet` | For a source asked by point: a `field` and the `values` of it that are not a finding, such as a clear sky |
| `leave_out` | The records that can tell nothing about a risk, whatever happens: a `field` and its `values`. They are counted and are not findings ([0048](../docs/adr/0048-records-that-give-no-level.md)) |
| `outline` | For `area: outlines`: the field that holds the address of the record's outline |
| `name` | The field that names the place. Optional |
| `kind` | A fixed value from the vocabulary, or a field with a table: one feed holds roads that are closed and roads that are only narrowed. A value with no row is not understood |
| `domain`, `category` | A fixed value from the vocabulary |
| `response` | A fixed value, or a field with a table. A value with no row is not understood: the list of responses has no `Unknown`, and an order to evacuate must never be read as something milder |
| `zones` | For `area: zones`: the field that holds the zones a record names, each as its kind and code, such as `forecast/MNZ060` |
| `severity`, `urgency`, `certainty` | A fixed level, or a field with a table or with bands |
| `headline`, `link` | The fields that hold them. A record without either is not a finding, and the answer is refused. `link` is left out for a source whose records have no page of their own: each finding then links to the source's `link` |
| `issued`, `effective`, `expires` | The field that holds each time, and how it is written. `epoch-ms`: milliseconds since 1970. `rfc3339`: text with its offset, such as `2026-12-11T14:30:00Z`. `utc-slashes`: text such as `2026/12/11 14:30`, which the source says is in UTC. `utc-plain`: text such as `2026-12-11T14:30:00`, with no offset, from a source whose times were found to be in UTC. Each is optional. A forecast must give `effective` and `expires` |

**A field is the name of one property of the record.** It is not a path or a pattern.

**A source whose records need more names a mapper.** A mapper is one function for one source, or for a published format that several use, in [`app/src/agents/sources/mappers.py`](../app/src/agents/sources/mappers.py). It lays a record out as plain fields, and gives it a geometry where the record holds a position as two numbers. The rest of the mapping then names those fields. A mapper decides no level and leaves no record out: the tables and the bands stay here, where they are reviewed like policy.

| Mapper | Why the source needs one |
| --- | --- |
| `us-nifc-wildfires` | Its two layers name the same facts differently, and neither gives a fire words or a page of its own |
| `us-nws-river-gauges` | The flood category is inside other fields, and the position is two numbers |
| `ca-travel-advice` | The words, the page and the time are inside other fields, and the level is a number and a flag |
| `uk-fcdo-travel-advice` | The place's name is inside other fields, the page is a path, and the level is a list of warnings |
| `us-nws-alerts` | The zones are named as the addresses of their outlines, and some alerts give no headline |
| `gdacs-alerts` | The level is the kind of event and its colour together, and the page and the outline are inside another field |
| `us-nhc-outlooks` | Its two layers name the same facts differently, and neither gives a record words |
| `us-nps-alerts` | A title names no park, and six in ten alerts have no page of their own |
| `wzdx`, for the three work zone feeds | The words, the road and the kind of event are inside another field. A ramp has to be told from a road, and an event may be given as its two ends |

**A forecast needs a layout.** It is one document about one point, with a list of periods inside, and one period can hold two kinds of weather. A layout is one function for one source, in [`app/src/agents/sources/layouts.py`](../app/src/agents/sources/layouts.py). It takes the records out and lays each out as plain fields. Like a mapper it decides no level and leaves nothing out. `us-airnow` has one too: its answer is a bare list, or an object that holds an error.

**What is quiet is in the entry.** A forecast always has an answer, and a clear sky is not a finding. The values that are quiet are listed beside the levels, and reviewed with them. A value that is neither quiet nor in the table is `Unknown`, never quiet.

**A record that names a country is placed by its outline.** The outlines are in [`shapes/`](shapes/README.md), from Natural Earth. A record whose code has no outline cannot be placed, and the source is not reached. So a test requires every code in a recording to have one.

**A record of XML has plain fields too.** Each attribute of the record's element is a field, and so is the text of each child that holds text and no element. A child that holds elements, such as a list of locations, is no field. The document is read by a parser that refuses entities and anything outside the document ([0023](../docs/adr/0023-fetched-text-is-untrusted-data.md)). An answer whose outermost element has another name, such as a page of HTML, is not understood.

**A statement about the whole country is placed by the source's coverage.** With `area: coverage`, each record's area is every outline the coverage lists, as one. The schema refuses it for a coverage that does not list countries.

**A source that answers with everything has the rest set aside.** A source with `area: none` is sent no area. The adapter keeps the records whose area shares a point with the envelope, and counts the others. An answer that is whole and has none left is the source saying there is nothing there.

**A row may give `Unknown`.** A value the source uses where it should tell of a risk and does not, such as a gauge with no current reading, is written as a row to `Unknown`. That is the entry saying so, and is not counted as a value with no row.

**A record that can tell nothing is left out, and counted.** A gauge with no flood stage can never report a flood. The entry lists such values in `leave_out`, and the briefing says how many records there were ([0048](../docs/adr/0048-records-that-give-no-level.md)). A source with only such records near the plan did not report nothing.

**A band holds every number below its bound that no earlier band took.** The bounds must rise. The last band may have no bound, and then takes every number left. A number in no band is `Unknown`.

**A value with no row is `Unknown`, and is counted.** It is never guessed. `Unknown` is not low: policy treats the finding as unsettled. A test requires every value in every recording to have a row, so a missing row is found here and not in a briefing.

**The mapping's domain is one the source serves.** The app refuses a registry where it is not.

**The levels of a first mapping are provisional.** A comment above `mapping` says what they rest on. The project owner sets them ([0019](../docs/adr/0019-findings-in-cap-vocabulary.md)).

## A facility source has a listing

A facility source lists places, not hazards: hospitals, shelters and stations, for the emergency plan ([0031](../docs/adr/0031-emergency-planning-policy.md), [0050](../docs/adr/0050-facilities-from-the-national-structures-data.md)). It serves no domain, has no levels and gives no findings. Where another source has a `mapping`, it has a `listing`.

| Key | Holds |
| --- | --- |
| `name` | The field that holds a place's name |
| `layers` | Each address of the entry, and the one kind of facility it lists. Every address is here once, and every kind in `facilities` at least once |
| `open` | For a source that says whether a place is open: the field that says so, and the values that mean it is. Optional |

**A facility is a kind, a name and a point.** A record with no name or no point fails the whole answer. Part of a list is not a list: the place left out might be the nearest.

**A place that is not open is never listed.** A record whose `open` field holds any other value fails the answer too. So a value nobody has seen is noticed, and is not read as open.

**Each layer is asked about its own kind's area.** Policy says how far a hospital, a shelter or a station may be, by profile. The app asks about a box around everywhere within that distance of the destination, and lists the nearest three of each kind that are within it. Distance is in a straight line.

**Only a feature service so far.** A listing needs the `arcgis` pattern and an `area` of `box`.

## A source of the past has a history

A record of past earthquakes, fires or disasters is counted ([0025](../docs/adr/0025-seasonal-and-historical-baselines.md), [0051](../docs/adr/0051-counting-past-years-from-uneven-records.md)). No record of one is a finding. The finding is the count: in how many past years something happened here. Where another source has a `mapping`, it has a `history`.

| Key | Holds |
| --- | --- |
| `category` | `Fire`, `Geo` or `Met`: a fixed value, or a field with a table. `not_counted` lists the values that are known and not counted. A value in neither fails the answer |
| `began`, `ended` | The fields that hold when an event began and ended, and how they are written: `epoch-ms`, `rfc3339` or `year`. With `year`, the whole of each year is counted |
| `whole_to` | The last year the record is whole for, where it stops short of now |
| `size` | The field that holds an event's size, the number of policy's it is held against, and the parameter that asks for none smaller |
| `without` | The records that are not events, such as fires lit on purpose |
| `since` | For `geojson`: the parameter for the first day asked about |
| `records`, `county` | For `json`: where the records are, and the fields that hold the state and the county |

**No number is here.** How many years, how wide a season, the smallest event and what a count means are policy's, in [`baselines`](../policy/bundle/gonogo/baselines/data.yaml).

**A later year is not a quiet one.** Where a record stops, `whole_to` says so, and the finding names the years it counted.

## Asking all of them

`python -m agents.probe`, from `app/`, asks every source once and prints which answered. On 2026-12-21 all 18 that have access and need no key answered from one machine ([docs/sources.md](../docs/sources.md#asking-every-source-once)).

## The licence reading

A person reads the terms. The project owner reviews the reading in the change that records it ([0021](../docs/adr/0021-source-registry.md)).

| Field | Holds |
| --- | --- |
| `terms` | The page that was read |
| `read` | The day, as `"YYYY-MM-DD"`, in quotes. Terms change |
| `store` | Whether results may be kept: as evidence, and inside a stored briefing |
| `redistribute` | Whether results may be passed on: a recorded response committed here, or a download pack |
| `attribution` | The credit the owner asks for |
| `conditions` | What else the terms ask, one line each |

**Storing and passing on are separate.** Where the terms grant storage and say nothing of passing on, `redistribute` is false. Such a source gets a fixture made by hand, not a recorded response ([0022](../docs/adr/0022-source-access-cache-and-evidence.md)).

**Doubt is written beside the reading.** A comment above `licence` says what the reading rests on when the terms do not say it outright.

**A licence that holds only `terms` has not been read.** Its source cannot be asked. It is link-only because of `terms` until a person reads the page and records the reading.

## A source that is not asked

It says why, with the one thing it lacks ([0021](../docs/adr/0021-source-registry.md)).

| `link_only_because` | The source |
| --- | --- |
| `no-interface` | Offers nothing that can be asked about a place: a page of links, or bulk files |
| `terms` | Has terms that do not allow storing, or terms nobody has read yet |
| `no-area` | Gives records that cannot be placed: prose, with the place only in a title |

## What is here now

**29 sources: 21 asked and 8 link-only.** Every asked source has a reading dated 2026-12-10. The tiers, the maximum ages and the coverage are first drafts.

**20 of the 21 asked sources say how they are asked.** Each address was asked once on 2026-12-11.

| Domain | Asked | Link-only |
| --- | --- | --- |
| Advisories | `uk-fcdo-travel-advice`, `ca-travel-advice` | `us-state-travel-advisories` |
| Weather | `us-nws-alerts`, `us-nws-forecast`, `us-nhc-outlooks` | |
| Hazards | `us-usgs-earthquakes`, `us-nws-river-gauges`, `us-nifc-wildfires`, `us-airnow`, `gdacs-alerts` | `us-avalanche-forecasts` |
| Access and traffic | `us-nps-alerts`, `us-mn-work-zones`, `us-wa-work-zones`, `us-wi-work-zones` | `us-fhwa-road-conditions` |
| Health | `us-airnow` | `us-cdc-health-alerts`, `us-cdc-travel-notices`, `who-outbreak-news` |
| Security | `us-dhs-ntas` | `us-state-travel-advisories` |
| Seasonal and historical | `us-usgs-earthquake-history`, `us-nifc-fire-history`, `us-fema-disaster-declarations` | `us-noaa-storm-events`, `us-ncei-climate-normals` |
| Facilities | `us-usgs-structures`, `us-fema-open-shelters`, `osm-facilities` | |

**The Department of State's advisories are not asked yet.** Its copyright page refuses automated requests, so its terms are unread.

**Roads are covered in three states.** Minnesota, Washington and Wisconsin publish work zone feeds that need no key and name their licence. There is no national feed of road closures. The Federal Highway Administration's list of state road pages is link-only.

**Storm and flood seasons are a link.** The storm events record is published as bulk files only ([0025](../docs/adr/0025-seasonal-and-historical-baselines.md)).

**The CDC's health alerts are a link** ([0056](../docs/adr/0056-cdc-health-alerts-are-a-link.md)). No current interface was found: the feeds stop in 2018 and 2023, and the notices page refuses scripts. Air quality is required for health near the date in its place.

**One asked source has no access.**

| Source | Why |
| --- | --- |
| `osm-facilities` | The public servers that answer a query about an area are run by others, not by the OpenStreetMap Foundation. Whether its places are read from the extract kept for routing is settled with the routes ([0050](../docs/adr/0050-facilities-from-the-national-structures-data.md)) |

**Two sources need a key,** `us-airnow` and `us-nps-alerts`. A person asks for each. Without its key a source is not asked, and the app says "waiting for a key". AirNow's was first used on 2026-12-23.

**Two facility sources are read** ([0050](../docs/adr/0050-facilities-from-the-national-structures-data.md)).

| Source | Lists | Tested on |
| --- | --- | --- |
| `us-usgs-structures` | Hospitals and medical centres, and fire, police and ranger stations: four layers | A recording, near Leadville, Colorado |
| `us-fema-open-shelters` | Shelters that are open now | Responses written by hand: its terms do not allow a recording. No shelter was open on 2026-12-20, so nobody has seen a record arrive |

**The hospital data of the Centers for Medicare and Medicaid Services is gone from the registry.** It refused the request under every name but a browser's, on 2026-12-10 and again on 2026-12-20. Its records have a street address and no position. It is the only list that says which hospital has an emergency department.

**A hospital here may have no emergency department.** The structures data lists hospitals and medical centres as one kind. The briefing lists three and tells the reader to check.

**A station may not be staffed.** The data does not say.

**An open shelter is open now.** It says nothing of a plan that is weeks off. The briefing gives the time it was asked.

**No facility source is read outside the United States.** A plan abroad has no hospital in its emergency plan.

**Fifteen sources are read.** Each has its parameters and its mapping, and an adapter turns a committed response into findings ([app](../app/README.md)). Their levels are provisional. The app asks the live sources only when a switch says so ([0045](../docs/adr/0045-a-local-run-may-ask-the-live-sources.md)).

| Source | Adapter | Tested on |
| --- | --- | --- |
| `us-usgs-earthquakes` | `geojson` | A recording |
| `us-nws-river-gauges` | `json` | A recording |
| `us-nifc-wildfires` | `arcgis`, two layers, in pages | A response written by hand: its licence does not allow a recording |
| `ca-travel-advice` | `json`, every country in one file, each placed by its outline | A recording |
| `uk-fcdo-travel-advice` | `json`, one page for each country the envelope touches | Three recordings: no warning, a warning about parts, a warning about the whole country |
| `us-dhs-ntas` | `xml`, every advisory in one file, each placed by the whole coverage | A response written by hand: its licence does not allow a recording, and no advisory was in force |
| `us-nws-alerts` | `geojson`, asked by the areas of the zones the envelope touches, each alert placed by its own outline or its zones | Three recordings: the North Atlantic's marine alerts, Minnesota with none in force, and one zone's outline |
| `us-nws-forecast` | `geojson`, asked at up to eight points, each finding placed on its square | Two recordings of two responses each: snow at Duluth, and a clear sky at Tucson |
| `us-nhc-outlooks` | `arcgis`, two layers: where a storm may form, and where one may go | A recording of both layers with nothing in them, and a response written by hand with records |
| `gdacs-alerts` | `geojson`, every orange and red alert in the world, each placed by its outline | A response written by hand: its licence does not allow a recording |
| `us-mn-work-zones`, `us-wa-work-zones`, `us-wi-work-zones` | `geojson`, every road event of one state in one file | A recording of each. The name and the address of a contact person are blanked in Minnesota's |
| `us-nps-alerts` | `json`, asked about the parks the envelope touches, each alert placed on its park | Two recordings: Yellowstone and Grand Teton, and Arches with no alert |
| `us-airnow` | `json`, asked at up to eight points, each reading placed on the squares it was given for | Responses written by hand: its licence does not allow a recording. Its first answers, on 2026-12-23, had the same fields |

**Canada's file flags a region with advice of its own, and says no more.** It gives neither the region nor its level. A country with the flag is put one level above its number. That was 63 of 230 countries on 2026-12-11.

**The United Kingdom warns about parts of a country, and does not say which.** A page lists its warnings: against all travel or all but essential travel, to the whole country or to parts. A warning about parts is put one level below the same warning for the whole country. The entry has a row for each list of warnings expected; another list is `Unknown`.

**The United Kingdom's advice covers fewer places than the outlines.** It has 226 pages. Nineteen outlines have no page of their own: home, the Crown Dependencies, and places such as Puerto Rico, Greenland and Svalbard that the advice for another country may speak of. Nobody has read each page to see, so the entry leaves them out of its coverage.

**Nobody has seen a terrorism advisory arrive.** The feed held none on 2026-12-11, as it usually does. The entry's mapping is from the Department's description of the feed. The Department publishes two types, and a type that is neither is `Unknown`.

**Most weather alerts draw nothing.** On 2026-12-11, 513 of 523 named zones and drew no outline. Each is placed on the outlines of its zones, kept in [`shapes/`](shapes/README.md). An alert gives its own levels and response, in the vocabulary findings use, and the entry passes them on. Only real alerts are asked for: `status=actual` leaves out tests and exercises.

**Most river gauges say nothing about flooding.** Of the 19 gauges recorded around Minneapolis, 10 have no flood stage defined, and are left out and counted. Two had no current reading. Each of those is a finding of `Unknown` severity, which leaves a plan it is on unsettled.

**The three states publish one format, and fill it differently.** On 2026-12-17 Wisconsin gave the impact of every work zone, Minnesota of 29 of 67, and Washington of none of its 379. One with no stated impact is `Moderate`, and its headline says so ([0048](../docs/adr/0048-records-that-give-no-level.md)).

**A closed road blocks a plan that uses it.** All lanes closed is a closure, and `Severe`. One beside the plan closes another road and is a condition. Wisconsin gives a closed ramp the same impact as a closed road, so the mapper tells them apart by the first word, "Ramp".

**Detours are left out.** Each is drawn along roads that are open, and belongs to a work zone in the same feed.

**Wisconsin lists a closure once for each night.** Its 2,026 records had 545 names. A long plan meets each night as its own finding.

**A third of wildfire incidents report no size.** On 2026-12-11 that was 186 of 538. Severity is by size, so each is `Unknown`. Two thirds of the incidents were prescribed fires.

**Nobody has seen a storm arrive.** `us-nhc-outlooks` held none on 2026-12-11 or on 2026-12-16: the season was over. Its records are written by hand from the description the service gives of its fields. The service does not list its types of storm, and a type with no row is `Unknown`.

**The Hurricane Center is asked through its map service.** Its file of active storms gives each storm as the point its centre is at now. A hurricane two days from a destination would be somewhere else, and the answer would read as nothing. The map service draws the areas. The entry's address was changed on 2026-12-16.

**Guam has no hurricane source.** It and the Northern Marianas are in another basin than the Center's. The Weather Service's alerts and forecast cover both.

**The forecast leaves out American Samoa.** The service knew two points there on 2026-12-16, and had no forecast for either.

**A disaster alert is not the same as no disaster.** GDACS is asked for orange and red alerts only. It had at least 500 green ones in two weeks. It answers a question with no match with a success and no body, as it does a question about days to come, so that is not read as nothing: the source is not reached.

**GDACS is slow at times.** The same request took under a second and over 36. An answer that is not whole within the time one source has is not reached, so a plan may find this source missing and get it on the next try.

**"Park Closure" seldom means that a park is closed.** It was 172 of the 628 alerts of 2026-12-17: closed trails, closed car parks, a bookshop's holiday and a telephone line that was down. So none of them is a closure, and none blocks a plan ([0049](../docs/adr/0049-a-source-that-speaks-only-for-sites.md)).

**A park's alert is about the whole park here.** The alert does not say which part, except in words, and gives no dates.

**The alerts of 58 places are not seen.** The Park Service lists 475, and its boundary layer draws 417 ([shapes](shapes/README.md)).

**AirNow's fields were first known from others.** It describes them on pages that need an account. The entry rested on what two other projects and the R package `airnow` recorded after the service changed on 2026-09-30. On 2026-12-23 it was asked with a key at eight points, and every answer had the fields and types of the responses written by hand. Four points had readings. San Juan, St Thomas, Guam and central Nevada had no monitor within 50 miles, an answer the app reads as nothing near.

**A reading is of the air now.** It comes from the nearest monitor for each pollutant, up to 50 miles away. It is a finding on a plan that is weeks off too.

**Three records of the past are counted** ([0051](../docs/adr/0051-counting-past-years-from-uneven-records.md)).

| Source | Asked | Counted over |
| --- | --- | --- |
| `us-usgs-earthquake-history` | By a box | The last 50 years, the whole of each |
| `us-nifc-fire-history` | By a box | The 20 years to 2019, the whole of each. **The record is whole to 2019 only,** and a fire has a year and no date |
| `us-fema-disaster-declarations` | By the states the envelope touches, for every record of each | The last 20 seasons. A record is about a county or the whole state. One about a reservation or a school district is not counted |

**FEMA's terms ask for words no briefing shows yet:** that FEMA cannot vouch for the data or for an analysis made from it.

**Every source with access is now read.**

| To come | With |
| --- | --- |
| A country's code in a parameter | The first source asked that way |
| Placing a record by a state | The first source that needs it |
| Names with a namespace in XML, and records deeper than the outermost element | The first feed that has them |
| Pages for a pattern other than `arcgis`, and a span of time for `arcgis` | The first source that needs one |
| A river gauge's forecast category | A change to its mapper |
| The wind speed and the temperature of a forecast | A change to its layout, and levels for them |

## Policy's copy is generated

Policy reads five attributes of each source: the tier, the domains, the facilities, the maximum age and whether it is link-only ([0027](../docs/adr/0027-policy-bundle-as-a-second-image.md)). They are written to [`policy/bundle/gonogo/registry/data.yaml`](../policy/bundle/gonogo/registry/data.yaml) by [`scripts/build-registry.py`](../scripts/build-registry.py). That file is never edited by hand.

```sh
uv run --locked --script scripts/build-registry.py --write   # after changing a source
uv run --locked --script scripts/build-registry.py --check   # what scripts/check.sh runs
```

The generated file is part of the policy digest. A change to a tier or a maximum age here is a change to policy, and is reviewed as one. A licence reading and a coverage are not in policy's copy: policy cannot do geometry, and the app reports whether each source covers a plan ([0029](../docs/adr/0029-source-requirements-policy.md)).

## The app reads the files themselves

The app reads every field, through [`app/src/agents/sources/registry.py`](../app/src/agents/sources/registry.py). It checks each file against the schema again when it starts, and refuses the whole registry if any file is wrong. It refuses five things the schema cannot see: a key written twice in one file, where YAML would keep the last without a sound; a `read` day that is on no calendar; an address on a host the entry does not list; bands that do not rise, or a band after one with no bound; and a mapping whose domain the source does not serve. A test compares what the app reads with policy's copy.

## Adding or changing a source

1. Read the source's terms. Write or edit `sources/<id>.yaml`. Open it with a comment that says what the source is.
2. Ask each address once, by hand, and write `access` and `limits`. Send nothing that names a person.
3. When an adapter is to read it, write `query` and `mapping`, and record one answer that has records and one that has none ([app](../app/README.md#recordings)). Record only a source whose licence allows passing its results on. For any other, write the two responses by hand in the same shape.
4. Run `scripts/build-registry.py --write`.
5. If the id, the tier, a domain, a facility, the maximum age or `link_only` changed, the policy tests will say what else must change: the second copy of the registry in `registry_test.rego`, and the requirement tables that name the source ([policy/](../policy/README.md)).
6. Run `scripts/check.sh`.

A source that no requirement table names fails a policy test, unless it is link-only or only lists facilities. A source cannot be half added.

Governed by [0019](../docs/adr/0019-findings-in-cap-vocabulary.md), [0021](../docs/adr/0021-source-registry.md) and [0022](../docs/adr/0022-source-access-cache-and-evidence.md). Pattern: [`../topics/`](../topics/README.md).
