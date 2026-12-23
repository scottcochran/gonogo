# app

The LangGraph multi-agent application. Python 3.13, uv, FastAPI, LangGraph with the Postgres checkpointer. The graph, the api and the worker are built in phase 4.

## What is here

| Path | Holds | From |
| --- | --- | --- |
| [`schemas/`](schemas/README.md) | The plan, the finding, the briefing and the suggested labels. The answer of each model role, from phase 9 | Phase 7 |
| `pyproject.toml`, `uv.lock`, `.python-version` | The Python project: the package `agents`, its dependencies at exact versions, and the settings of the tools that check it | Phase 8 |
| `src/agents/sources/` | Reads the source registry, asks a source, and turns its answer into candidate findings. The modules are listed below | Phase 8 |
| `src/agents/policy/` | Asks policy for a decision, and runs the pinned OPA on this machine. Described below | Phase 9 |
| `src/agents/envelope.py` | Widens the plan by policy's margins into the envelope, and places a finding in it. Described below | Phase 9 |
| `src/agents/routes/` | Asks the router for a way between places, and runs the router on this machine. Described below | Phase 10 |
| `src/agents/names/` | Joins two open lists of place names into one file, and finds places in it by name. Described below | Phase 10 |
| `src/agents/probe.py` | Asks every live source once and prints which answered ([docs/sources.md](../docs/sources.md#asking-every-source-once)). Run by hand | Phase 8 |
| `src/agents/models/` | Asks Claude for one role's answer, with the role's prompt from policy, and a fake that answers from recordings. Described below | Phase 9 |
| `src/agents/graph/` | The assessment graph: the stages in a fixed order, from the request to the briefing. Described below | Phase 9 |
| `src/agents/pack/` | Makes a briefing's download pack: the PDF, the routes, the map extract and the read-me, in one zip. Described below | Phase 11 |
| `src/agents/runs/` | The api and the worker around the graph, in one process on this machine, and the run events. Described below | Phase 9 |
| `tests/envelopes/` | Envelopes as stored, for the geometry suite to compare with | Phase 9 |
| `tests/` | The tests of the package. `support.py` holds what several share: a clock a test sets, and a checker for the schemas. `graphs.py` holds what the graph tests share | Phase 8 |
| `tests/recordings/` | Recorded responses of sources: what the tests ask in place of a source | Phase 8 |
| [`tests/routes/`](tests/routes/README.md) | Recorded answers of the router | Phase 10 |
| [`tests/names/`](tests/names/README.md) | A few lines of each list of place names | Phase 10 |
| [`tests/fixtures/`](tests/fixtures/README.md) | Responses written by hand, for a source whose licence does not allow a recording | Phase 8 |
| [`tests/scenarios/`](tests/scenarios/README.md) | The scenario suite: whole runs over recorded responses, each with the briefing it must give | Phase 9 |

`python -m agents serve` runs the whole app on this machine, described below. No test calls a model or a source.

## Asking a source

Fifteen sources are read end to end ([0022](../docs/adr/0022-source-access-cache-and-evidence.md)), through four adapters. [`sources/`](../sources/README.md#what-is-here-now) lists them, and [docs/sources.md](../docs/sources.md) explains the road from a question to a finding. Each module in `src/agents/sources/` does one thing.

| Module | Does |
| --- | --- |
| `registry.py` | Reads the registry in [`sources/`](../sources/README.md) into typed, unchangeable records, and refuses a registry with any fault |
| `question.py` | The box around an envelope, and the span of time asked about |
| `client.py` | Sends one request as a good client: an identifying header, listed hosts only, no redirect to any other, bounded retries, a time limit and a size limit. Sends a source its key, and refuses one whose key is not here |
| `manners.py` | The numbers the client and the limiter keep to. First values, held in code for now. They could move to the policy bundle, as data read from OPA ([PLAN](../PLAN.md#open-decisions)) |
| `limiter.py` | Spaces requests to one source below its stated limit, and stops asking a source that keeps failing |
| `stores.py` | Where a raw response is kept as evidence, and the cache. Both are in memory so far |
| `fetch.py` | One answer from one source: the cache, the limiter, the client, the evidence, and a stale result when the source is down |
| `fieldmap.py` | Fills the parts of a finding from one record, as the entry's `mapping` says. A value with no row is `Unknown`, and is counted. A kind or a response with no row is not understood |
| `resolvers.py` | Places a record: by the geometry it carries, by the outline of the country it names, by the whole of the source's coverage, by the Weather Service's zones it names, by an outline fetched for it, by the square its point stands for, or by the site it is about |
| `outlines.py` | Reads the outlines of the countries, of the Weather Service's zones and of the national parks in [`sources/shapes/`](../sources/shapes/README.md), and the code lists that hold a source's own names for them. Finds the zones, the parks and the land an envelope touches, and whether it lies wholly in some states. Refuses a file that is wrong |
| `touches.py` | Whether an area shares a point with the envelope |
| `mappers.py` | The named mappers: one function for one source, or one format, whose records need more than fields. A mapper lays a record out and decides no level |
| `tiles.py` | The squares a forecast or the air is asked about, and the point in each ([0047](../docs/adr/0047-forecasts-asked-at-points-on-a-fixed-grid.md)) |
| `layouts.py` | The named layouts: one function for one source whose answer is a document and not a list. A layout takes the records out and decides no level |
| `drawn.py` | The area a source draws for one record in an answer of its own |
| `adapters/common.py` | What every adapter does the same way: fills the named parameters, parses a body, turns one record into a candidate finding, joins the pages of an answer, and runs the requests of one answer at the same time |
| `adapters/geojson.py` | Reads a source that answers with a GeoJSON feature collection. Asks the weather alerts by the areas of the zones the envelope touches, and fetches a zone that is not kept. Asks a forecast at points, and leaves out fair weather. Fetches the outline of each record where the source draws them apart |
| `adapters/plainjson.py` | Reads a source that answers with JSON of its own shape, where the entry names the list of records. Asks a source with a page for each country once for each country the envelope touches. Asks about the parks it touches in one request, and about the air at points |
| `adapters/xmlfeed.py` | Reads a source that answers in XML, with a parser that refuses entities and anything outside the document |
| `adapters/arcgis.py` | Reads the layers of an ArcGIS feature service, page by page |
| `adapters/choose.py` | The adapter for a source, by the pattern its entry names |
| `answer.py` | What an adapter returns: reached or not, the findings, whether the source said there is nothing, each value that had no row, and the records that can tell nothing about a risk |
| `reached.py` | The ways an answer can fail to be one: not reached, not understood, a record that cannot be placed |
| `facilities.py` | Reads a facility source: the places of each kind in that kind's area, each a kind, a name and a point ([0050](../docs/adr/0050-facilities-from-the-national-structures-data.md)) |
| `history.py` | Counts the years in which something happened here, from a source of the past, by the numbers policy gives, and makes one finding of each count ([0051](../docs/adr/0051-counting-past-years-from-uneven-records.md)) |
| `extraction.py` | Checks what a model read from a source's words before any of it is a finding: the shape, the quote, and that it only adds ([0023](../docs/adr/0023-fetched-text-is-untrusted-data.md)). Calls no model, and no stage uses it yet |
| `recorder.py` | Records a source's response, and plays recordings back to the tests |
| `clock.py` | The time, in UTC, as a thing a test can set |

**Reached means the whole answer arrived and was understood.** An error, a page of HTML, a body cut short, a record with no headline or no place: each leaves the source not reached. One bad record fails the whole answer, because the record left out might be the warning.

**Nothing found is said only by the source.** An answer that is whole and holds no record is nothing. No failure is ever reported as nothing.

**A source that answers with everything has the rest set aside.** Canada's file holds every country. The records whose area does not touch the envelope are set aside and counted. Every record is still read first: one that cannot be read fails the answer wherever it is, and a level with no row is counted wherever it is.

**An answer in pages is whole or it is nothing to go on.** If any page of any layer fails, if a layer has more pages than the client reads, or if the time budget ends part way, the source is not reached. No finding is returned from the pages that did arrive.

**A service that reports an error with a success status is not reached.** A feature service does this. So may any service that answers in JSON: its error parses, and has no list of records.

**A reading that fails counts against the source.** The adapter reads the answer inside the fetch. So an answer that cannot be read is not cached, and counts toward stopping the calls.

**A forecast that does not reach the plan is not nothing.** It is not reached: the source said nothing about those days. A forecast that reaches some of them is an answer, and does not yet say which days are missing ([0047](../docs/adr/0047-forecasts-asked-at-points-on-a-fixed-grid.md)).

**A key is sent and never kept.** Set `AIRNOW_API_KEY` and `NPS_API_KEY` in `.env` to ask the two sources that need one. The client adds the key to the request as it goes, in the header or the parameter the entry names. It is not in the cache's key, a recording, the evidence or a message, and the HTTP library's log of addresses is turned off. A redirect to another host is followed without it.

**A list is sent with commas.** The HTTP library writes `%2C`. On 2026-12-17 the Park Service, asked about two parks that way, answered for the first and said nothing of the second.

**Not here yet.** The stores on each cloud, and the check of each candidate against the finding schema as the app runs. The tests check every candidate against the schema.

## Asking policy

The app asks policy at seven points, and policy decides ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md), [docs/policy.md](../docs/policy.md)).

| Module | Does |
| --- | --- |
| `policy/client.py` | Asks OPA for one whole decision. Checks the question against the point's input schema before it is sent, and the answer against its output schema. Checks at start that OPA serves the expected digest and contract version |
| `policy/local.py` | Runs the pinned OPA on this machine, on the loopback address, with the built bundle and [`policy/system`](../policy/README.md), as the sidecar runs in a pod |

**Policy fails closed.** OPA not reached, slower than two seconds, an answer with no result or no decision id, or one outside the output schema: each is a failure, with no second try. A question outside the input schema is not sent. The graph then ends the run with `do-not-proceed` and the reason `policy-unavailable`.

**A failure names no value.** It says which point, and where in the schema. A question holds the plan, which never goes into a log ([0039](../docs/adr/0039-privacy-and-retention.md)). OPA's own decision log has the input erased.

**The tests ask the real OPA.** They start the pinned binary with the bundle the Policy step of `scripts/check.sh` built, named by `GONOGO_POLICY_BUILT`. Run by hand without it, the bundle is built for the tests. Every golden case in `policy/testdata` is asked again through the client. A transport plays the failures that cannot be made to happen on demand. The rule that no test opens a connection allows only the servers a test started on this machine.

## Looking up a place by name

Place names come from GeoNames, with what only the U.S. Geological Survey has added ([0054](../docs/adr/0054-a-place-looked-up-by-name.md)). They are one SQLite file for one state, read in this process. No name is sent anywhere.

| Module | Does |
| --- | --- |
| `names/build.py` | Joins the two lists. A name marked historical is left out, and one the USGS gives within 1 km of the same name in GeoNames is the same place. Each place is given its nearest town |
| `names/gazetteer.py` | Finds places by the words of a name, a county and a state, with the exact name first, then towns by population, the outdoors and the rest |

**Nothing is picked here.** A lookup returns twenty candidates at most, and the count of all that match. Each says what it is, where, and how far from a town, and the user picks one.

**What is typed is only words.** It is cut to letters and digits before it is asked of the file, so it cannot be read as a query.

## Asking for a route

Routes come from Valhalla, run by this project on OpenStreetMap's roads ([0024](../docs/adr/0024-geocoding-and-routes-on-open-data.md)). No place is sent to a maps vendor. The api offers a way while a run waits for its plan, and the user confirms it on the map. After that the graph asks for a second way out.

| Module | Does |
| --- | --- |
| `routes/client.py` | Asks for the way through two or more places, by one mode, with up to 50 roads ruled out. Gives the line, its length, its time without traffic, and the date of the roads |
| `routes/second.py` | Tells whether a line is one the router drew, and finds a second way that stands apart from it |
| `routes/round.py` | Asks for a way round the closures on a way |
| `routes/local.py` | Runs the router on this machine, on the loopback address, on the data `scripts/build-routes.sh` wrote |

**No way is an answer, and no answer is a failure.** `NoRoute` means the router looked and found none. `RouterFailure` means nobody knows. The two are never read as one.

**A place far from a road is told by its gap.** The router starts from the nearest road, however far, and does not say so. Each route gives the distance from each place asked about to where the way passes it. In a plan the line runs from place to place, with a straight line to the nearest road at each end, so the ground between is assessed too.

**A second way out is found by ruling out the first** ([0052](../docs/adr/0052-a-second-way-out-that-stands-apart.md)). Up to 48 points along the first way are ruled out, and the answer is laid over the first way and measured. Where the two run within 50 m of each other, the points are set closer and the router is asked again, up to four times. They may share a stretch at each end, by policy's number and never more than a quarter of the way. They may cross: beside each other for 200 m, or for 500 m when no cleaner answer comes. A line the router did not draw has no second way.

**A way round a closure is found the same way** ([0053](../docs/adr/0053-a-closure-on-the-road-and-the-way-round-it.md)). The road is ruled out where the closure lies on the way, and the answer is laid over every closure. If it meets one, that road is ruled out too, up to four times. A second way out goes round with the first ruled out as well, or the router would go back to it.

**Nothing is logged.** The router's log is off, and each question is a POST, because its log would hold the first line of a request.

The app runs the router itself when `GONOGO_ROUTES` is set ([below](#running-the-app-on-this-machine)). To ask it by hand, build the data once and use the `router` group:

```bash
scripts/build-routes.sh minnesota
cd app
uv run --group router python
```

```python
import asyncio
from pathlib import Path

from agents.routes.client import Router
from agents.routes.local import LocalRouter


async def main() -> None:
    folder = Path.home() / ".local/share/gonogo/routes"
    with LocalRouter(folder) as local:
        async with Router(local.address, local.data_date) as router:
            way = await router.route([(-90.675, 47.647), (-90.334, 47.75)], "drive")
            print(way.distance_m, way.duration_minutes, way.gaps_m)


asyncio.run(main())
```

One state is built, and its roads end at its border. The tests need neither the data nor the group.

## Asking a model

Four roles call a model, each with its own prompt and its own shape of answer ([0018](../docs/adr/0018-assessment-graph.md)). No role has tools.

| Module | Does |
| --- | --- |
| `models/claude.py` | The one factory: reads `MODEL_PROVIDER` and returns the Model for this process ([0011](../docs/adr/0011-model-access-claude-per-cloud.md)). That Model sends one request per step and reads the answer only once the stop reason says it is whole |
| `models/roles.py` | Each role's effort and the shape of its answer. Marks the material for a step as data. `extract` has its shape, and no stage asks it yet |
| `models/prompt.py` | Asks the prompt decision for a role's prompt ([0028](../docs/adr/0028-prompts-and-guardrails-as-policy.md)). No prompt means no model call |
| `models/fake.py` | Answers from recorded role outputs, in order, for the tests ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)) |
| `models/answer.py` | The answer, the ways a step fails, and the Model that every step is asked through |

**Each role answers in a fixed shape.** The schemas are in [`schemas/roles/`](schemas/README.md). The same schema is sent to the model as structured output, and the answer is checked against it when it arrives. Structured output cannot hold a model to a range or a pattern; the model is told them in the field's description, and the check catches what it misses. Extract has no shape yet: it waits for the sources it reads ([0044](../docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md)).

**Every request has the same shape.** `claude-opus-5-5` for every role until the model suite confirms a smaller one, adaptive thinking, the role's effort, and its answer schema. The efforts are first values, held in code: `low` to classify, `medium` for intake and extract, `high` to narrate.

**A step has a whole answer in its shape, or it fails.** A refusal, an answer cut short at `max_tokens`, one that is not JSON, and one outside its schema each fail the step. So does a platform error after the SDK's two retries. There is no repair and no second reading. The graph decides what a failed step means for the run.

**A refusal falls back to another model first.** On the Anthropic API, by the server's `fallbacks` (beta `server-side-fallback-2026-07-01`, the `"default"` form, which picks the model by the kind of refusal). On Bedrock, Vertex AI and Foundry, by the SDK's client-side middleware, to `MODEL_FALLBACK` when it is set. The answer names the model that served it, and the briefing's provenance records that one. Only a refusal from the whole chain fails the step.

**Tokens are counted from the usage the model reports,** cached or not, from every model that ran, and on a failure as well as an answer. Admission limits a run's tokens ([0034](../docs/adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)).

**What the factory reads.**

| | Anthropic API | AWS | GCP | Azure |
| --- | --- | --- | --- | --- |
| `MODEL_PROVIDER` | `anthropic`, the default | `bedrock` | `vertex` | `foundry` |
| Platform settings | None | `AWS_REGION` | `VERTEX_PROJECT_ID`, and `VERTEX_REGION` (default `global`) | `FOUNDRY_RESOURCE` |
| Credentials | `ANTHROPIC_API_KEY`, or a profile from `ant auth login` | The AWS credential chain | Application Default Credentials | The SDK's Foundry credentials |
| `MODEL_ID` default | `claude-opus-5-5` | `anthropic.claude-opus-5-5` | `claude-opus-5-5` | None: it names the deployment, and is required |

`MODEL_ID_<ROLE>`, such as `MODEL_ID_CLASSIFY`, names one role's model. A failure names the role and the kind of failure, never the text: the text holds the user's request ([0039](../docs/adr/0039-privacy-and-retention.md)).

**No test calls a model.** The fake answers from the schemas' own examples. The Model that calls Claude is tested through a transport that replies as the Messages API does: the request it sends, an answer, a fallback, a refusal, an answer cut short, one out of shape, and an error.

## The envelope

`envelope.py` widens the plan by the margins admission returns ([0017](../docs/adr/0017-plan-model-and-assessment-envelope.md)): a radius round each place of the destination, a corridor either side of each route, and a window from when the party sets out, less the way in's delay allowance and the slack before, to when it is back, plus the way out's delay and the slack after. It holds no numbers of its own.

| Part | How |
| --- | --- |
| Travel time | A route's length along great circles, at the speed policy assumes for its mode. The speed is set low, so the window is wider, never narrower |
| Buffers | Drawn in an azimuthal equidistant projection centred on the shape, where distance from the centre is true, then taken back to longitude and latitude |
| Area | Measured in a Lambert azimuthal equal-area projection. Admission compares it with the profile's limit |
| Refused | A place with no geometry or a leg with no route (`NotLocated`, which names them, so the graph can ask the user), a plan that leaves before it arrives, one across the 180th meridian, and one near a pole |

**A finding is placed by its area and its period.** It is outside, and dropped, unless both meet the envelope. It is on the plan when they also meet the places, the routes and the plan's own period; otherwise it is in the margin. A time a source left out never moves a finding out: no start means it has begun, no end means it lasts.

**A finding about roads is on the road it runs along** ([0053](../docs/adr/0053-a-closure-on-the-road-and-the-way-round-it.md)). A feed may draw the other carriageway, twenty metres from the plan's line. So a closure, or any finding of access and traffic, is on a way when it touches it, is a point within 50 m of it, or runs within 50 m of it for 150 m or half its own length. A side street that only reaches the way is not on it. Any other finding is where it is drawn.

**The geometry suite** ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)) checks a radius and a corridor against the test's own distance formula, a window worked out by hand, an area against the circle's, the event example of the plan schema against the envelope stored in `tests/envelopes/`, and eleven fixed findings placed by hand. A change meant to move an envelope rewrites the stored one, and the diff shows it.

## The assessment graph

`graph/` runs the stages of [0018](../docs/adr/0018-assessment-graph.md) in LangGraph, in an order code fixes. Policy decides at each gate; the model turns the request into a plan and explains the verdict; code does the rest.

| Stage | Does |
| --- | --- |
| `admit_request` | A fixed phrase starts the emergency path with no model. Otherwise the classifier labels the request and admission decides |
| `intake` | The model drafts a plan. A label it suggests is put to the classifier, and admission decides again |
| `complete_plan` | Stops the run and asks the user for the plan: the draft, the parts missing, and what was wrong with the last answer. Resumes when the plan is whole and checked against its schema |
| `admit_plan`, `envelope` | Admission at the plan stage, which returns the margins and the deadline. Then the second way out from the router (`graph/ways.py`), the envelope over both ways, and admission on its size. A place the envelope cannot locate goes back to the user |
| `source_plan`, `specialist` | Policy lists the sources. One specialist per domain asks its sources at once; a source that has not answered by the run's deadline is not reached. One more specialist asks the facility sources, under the same deadline |
| `sufficiency`, `emergency`, `verdict` | Policy on the sources, the emergency plan and the verdict, from facts code reports |
| `narrate`, `release` | The model writes the summary; code checks it and the classifier labels it; release shows it, has it written once more, shows the briefing without it, or withholds the briefing |
| `emergency_briefing`, `not_assessed` | The other ends: the emergency briefing with link-only sources, and the briefing that says policy could not be reached. Policy failing at any stage leads to the second |

**Every briefing is checked against `briefing.v1` before it is stored.** One that does not match is a fault in the app, and the run fails rather than show it.

**Code reports facts to policy, never judgements.** A way out is reported open only when a source of access and traffic that covers the whole plan answered, one that speaks for more than sites ([0049](../docs/adr/0049-a-source-that-speaks-only-for-sites.md)), and lost when a closure lies on it with no way round ([0031](../docs/adr/0031-emergency-planning-policy.md), [0053](../docs/adr/0053-a-closure-on-the-road-and-the-way-round-it.md)). A closure of another road is a condition. Three states have such a source. Elsewhere both ways out are missing, so the verdict is `insufficient-information` at best. Check-in times are worked out by code from the window and the profile's gap.

**The second way out is not the plan** ([0052](../docs/adr/0052-a-second-way-out-that-stands-apart.md)). The sources are asked about it, and the window stays open for the longer way. A finding on it is in the margin, not on the plan. When a condition is near the first way and not near the second, its turn-back trigger says to leave by the second. The briefing says why when there is none: the way was drawn by hand, the router found none, or it could not be asked.

**A way round counts when three things hold** ([0053](../docs/adr/0053-a-closure-on-the-road-and-the-way-round-it.md)). No closure lies on it, it stays inside the area the sources were asked about, and it stands apart from the other way out, unless that one is shut. The `emergency` stage asks for it, once the sources have answered. The briefing draws the way as it goes round and names the closures it avoids. The plan stays as confirmed, so a closure of the plan's own road still blocks it.

**What past years were like is counted, not told** ([0051](../docs/adr/0051-counting-past-years-from-uneven-records.md)). The source plan returns policy's numbers: how many years, how wide a season, the smallest event, and what a count means. `sources/history.py` asks each source of the past, counts the years with an event, and writes one finding for each count, in fixed words. It is a condition and never blocks.

**The nearest help comes from the facility sources** ([0050](../docs/adr/0050-facilities-from-the-national-structures-data.md)). Admission returns how far a hospital, a shelter and a station may be, by profile. `graph/nearest.py` asks every facility source that covers the destination's country about that far and no farther, measures each place in a straight line from the destination, and reports the nearest three of each kind. Policy judges them. The briefing's emergency plan names each list that was asked and whether it answered, so "no hospital found" is never said of a list that did not answer. A facility source is not a line of the ledger.

**The emergency phrases are a provisional first list,** in English, in `graph/phrases.py`. They are the project owner's to set, and are judged with the model suite before the app is opened ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)).

**A run on one machine** has the cloud `local`, a thread id `local-<uuid7>`, and checkpoints in SQLite, in a file outside the repository ([0044](../docs/adr/0044-build-the-app-locally-before-the-rest-of-the-sources.md)). It asks each source from its recordings, and a request no recording answers is a source not reached. `SOURCES_LIVE=1`, with `SOURCES_CONTACT` set, asks the live sources instead ([0045](../docs/adr/0045-a-local-run-may-ask-the-live-sources.md)). The tests never set it. The graph will not build while tracing to LangSmith is turned on ([0039](../docs/adr/0039-privacy-and-retention.md)).

**The scenario suite** ([`tests/scenarios/`](tests/scenarios/README.md)) runs ten plans through the real adapters, over recorded responses with the clock fixed, and checks the verdict, its rules, the findings and the source ledger exactly ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)). On one machine a finding's evidence is kept in memory, and its location begins `memory://`.

**The graph tests** run whole runs against the pinned OPA, the fake model and a fake asker, with the clock fixed: the interrupt and resume, a plan asked for again, a resume from SQLite with a new graph, the emergency path by phrase and by label, a refusal, policy stopping part way, each release outcome, a source that misses the deadline, and the facility lists: one that answers, one that does not, and a plan abroad that has none.

## Recordings

A recording is one response of a source, kept as two files in `tests/recordings/<source id>/`.

| File | Holds |
| --- | --- |
| `<name>.body` | The body, byte for byte. Its SHA-256 is the one the evidence store gives it |
| `<name>.meta.json` | The address, the parameters, the status, the content type and when it was recorded |

**A recording holds no request header and no key.** The contact address is a header, so it is in none.

**Only a source whose licence allows passing its results on is recorded.** The recorder refuses any other. Such a source is tested on a response written by hand in the same shape, in [`tests/fixtures/`](tests/fixtures/README.md). Its records are invented.

**Each source that is read answers twice: once with records, and once with none.** A test requires every value in every committed response to have a row in the entry's mapping, and every candidate to pass the finding schema.

**No test opens a connection.** A fixture every test uses refuses one, and says where it was to.

**A test's request must match a recording exactly.** The address and every parameter. A request that matches none fails the test.

To record, set `SOURCES_CONTACT` in `.env` ([`.env.example`](../.env.example)) and run, from this directory:

```sh
uv run --locked python -m agents.sources.recorder us-usgs-earthquakes quakes \
    --box -121,32,-114,37 --start 2026-11-27T00:00:00Z --end 2026-12-11T00:00:00Z
```

It asks the source through its own adapter, for any pattern. An answer that takes several requests is several recordings, named `<name>-1`, `<name>-2` and so on.

A facility source is asked about everywhere within some distance of a point, a distance for each kind:

```sh
uv run --locked python -m agents.sources.recorder us-usgs-structures leadville \
    --near -106.3907,39.1528 --km hospital=100,station=50
```

A source of the past is asked like the first example, with the dates of a plan. It is counted by the numbers in the policy bundle.

The recordings here were made with the adapters' requests, under a client name with no contact address: those of the three work zone feeds on 2026-12-17, those of `us-nws-forecast` and `us-nhc-outlooks` on 2026-12-16, those of `us-nps-alerts` on 2026-12-17 and 2026-12-18, those of `us-usgs-structures` and `us-usgs-earthquake-history` on 2026-12-21, and the rest on 2026-12-11. The park alerts were asked with the trial key their service publishes.

**A recording that names a person has the name blanked.** Minnesota's work zone feed gives the name and the address of the person who answers for it. This repository is public, so both are empty in the recording. Nothing else in it was changed.

## Running the app on this machine

`runs/` puts the api and the worker of [0009](../docs/adr/0009-langgraph-app-shape.md) around the graph, in one process. In the clouds the two roles are joined by Kafka topics and the read model is a Postgres table. Here the topics are a queue in memory and the read model is a dict. The code on either side is the same.

```sh
scripts/build-policy.sh /tmp/gonogo-policy
(cd web && nvm use && npm ci && npm run build)
cd app
GONOGO_POLICY_BUILT=/tmp/gonogo-policy uv run python -m agents serve
```

Then open `http://127.0.0.1:8000/`. The web app is served from `web/dist` with the headers in `web/headers.json`, which every answer of the api carries too (`runs/web.py`). Without a build the api runs alone and says so ([web/](../web/README.md)).

It starts the pinned OPA on the built bundle and checks its digest and contract before serving. It reaches Claude as `MODEL_PROVIDER` says, and asks the sources from the recordings unless `SOURCES_LIVE=1` ([0045](../docs/adr/0045-a-local-run-may-ask-the-live-sources.md)). It listens on `127.0.0.1:8000`. The graph's checkpoints are kept in SQLite at `GONOGO_CHECKPOINTS`, by default `~/.local/state/gonogo/checkpoints.sqlite`, never inside the repository. Events, tokens and counts are in memory and go with the process.

**A run is deleted when it is older than the retention period** ([0046](../docs/adr/0046-briefings-are-kept-seven-days.md)). The period, `limits.retention.days`, is read from policy at start; the process will not serve without it. `runs/retention.py` dates each run by its id, a UUID version 7, and deletes every run older than the period as `DELETE /runs/{id}` does. It sweeps at start and then every hour, and writes only a count to its log.

**Pango must be installed,** for the download pack's PDF: `brew install pango` on a Mac; on Debian and Ubuntu, the packages [`check.yml`](../.github/workflows/check.yml) installs. Without it the app runs and a pack fails.

The map's basemap is the PMTiles file at `GONOGO_BASEMAP`, one region cut by `scripts/get-basemap.sh`, kept outside the repository. Without it the map draws the plan on a plain background ([0036](../docs/adr/0036-maps-maplibre-and-pmtiles.md)).

The roads are the folder at `GONOGO_ROUTES`, one state built by `scripts/build-routes.sh`, kept outside the repository. The app then starts the router beside OPA, and needs `uv run --group router`. Without it every way is drawn by hand ([0024](../docs/adr/0024-geocoding-and-routes-on-open-data.md)). A folder that is named and cannot be served stops the start.

The place names are the file at `GONOGO_NAMES`, one state built by `scripts/build-names.sh`, kept outside the repository. Without it the user marks each place on the map ([0054](../docs/adr/0054-a-place-looked-up-by-name.md)).

| Route | Does |
| --- | --- |
| `POST /runs` | `{"request": "...", "session": "..."}`. Queues a run and returns `{"run", "token"}`. The token is shown once and kept only as its hash |
| `GET /runs/{id}` | What the run is doing, from its events: `queued`, `running`, `waiting` or `ended`, and how it ended |
| `GET /runs/{id}/events` | Its events as server-sent events, until it waits or ends. `Last-Event-ID` resumes after an event |
| `GET /threads/{id}` | What it is asking, with what the router's roads and the place names cover and their dates when there are any, or how it ended and its briefing, from its checkpoints |
| `POST /threads/{id}/resume` | `{"answer": {"plan": {...}}}`. Answers a waiting run |
| `POST /runs/{id}/way` | `{"places": [[lon, lat], ...], "mode": "drive"}`, 2 to 20 places. A way through them from the router, or why there is none. 409 when the run is not waiting for its plan, 503 when there is no router or it gave no answer |
| `POST /runs/{id}/places` | `{"name": "..."}`, up to 200 characters. The places that match, twenty at most, and how many there are. 409 when the run is not waiting for its plan, 503 when there is no list of names |
| `POST /runs/{id}/pack` | `{"session": "..."}`. Asks for the briefing's download pack, described below. 409 when the run has no briefing |
| `GET /runs/{id}/pack` | Whether the pack is `none`, `building`, `ready`, `refused` or `failed`. When ready: its size in bytes, its name, whether it has a map, and the sources left out. When refused: policy's reasons and when to try again |
| `GET /runs/{id}/pack.zip` | The pack, when it is ready. No cache may keep it |
| `DELETE /runs/{id}` | Forgets the run: its checkpoints, its events, its download pack and its token ([0039](../docs/adr/0039-privacy-and-retention.md)) |
| `GET /tiles/basemap.pmtiles` | Byte ranges of the basemap at `GONOGO_BASEMAP`, standing in for the bucket the clouds will serve it from. 404 when none is set |
| `GET /` | The web app, when `web/dist` is built |

**A run belongs to whoever holds its token** ([0034](../docs/adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)), sent as `Authorization: Bearer <token>`. A wrong token and a run that does not exist get the same 404. The session is the web app's own random string. It names no one and is used only to count.

**The api counts and admission decides.** Briefings per session and per address in the last hour and day, runs in progress per session, download packs per session in the last day, and the cloud's tokens today are handed in with the request. An address is kept only as a hash keyed for this process, for a day.

**Events say what happened, never what was asked.** Started, each stage that finished, interrupted, completed or failed: the stage, the time, the tokens, the roles asked, the verdict class, the profile, the policy digest and the ids of the sources asked. Each is checked against its schema before it is sent ([`schemas/events/`](schemas/README.md)). A fault in the app ends the run as failed; its error goes to this process's log with the thread and the stage, never the state.

**Nothing is logged that names a person.** Uvicorn's access log, which writes each client's address, is off. FastAPI's own telemetry is off; observability comes with phase 6 ([0014](../docs/adr/0014-observability-baseline.md)).

**The tests** (`tests/test_runs.py`) drive the api over HTTP with the worker beside it: a run to its interrupt, answered, and on to its briefing; every event checked against its schema and for words of the request and the plan; a refusal; a fault; the token; the session; deletion; a run kept for the retention period and swept after it; the counts; a request delivered twice; and the download pack: made, asked for twice, refused past the day's limit, failed, and deleted or swept with its run.

## The download pack

One zip for one briefing, complete in itself ([0037](../docs/adr/0037-downloads-and-offline-pack.md)). `pack/` makes it from the stored briefing alone: nothing is assessed again, and no model or source is asked.

| File | Holds | Made by |
| --- | --- | --- |
| `READ-ME.txt` | What the pack holds, when it stops being reliable, what was left out, and the credits | `pack/build.py` |
| `briefing.pdf` | The briefing as PDF/UA-1, tagged for screen readers. The emergency plan is on a page of its own. The map is a drawing of the briefing's layers, with no basemap | `pack/document.py`, `pack/drawing.py` |
| `briefing.json` | The pack's copy of the briefing, which meets `briefing.v1` | `pack/withheld.py` |
| `routes.gpx`, `routes.geojson` | The routes and points. The GeoJSON holds the areas too | `pack/routes.py` |
| `map.pmtiles` | The basemap over the area assessed, when there is one | `pack/extract.py` |

**Every file says to check again,** with the time the briefing was made, the time it stops being reliable and the policy digest (`pack/stamp.py`). In the PDF that is on every page.

**A source whose terms do not allow its results to be passed on is left out.** So is one whose terms nobody has read ([0021](../docs/adr/0021-source-registry.md)). Its findings, emergency points and coverage gaps are taken out of every file. The PDF's first page and the read-me name the source, say how much was left out, and link to where to check. The verdict stays, and still counts them.

**The summary goes when anything is left out.** It tells the findings again in its own words, so it would pass the results on. A notice in its place says why. The notice's words are in `pack/words.py` and are provisional: policy's own notice for a missing summary gives another reason.

**The words are the web app's.** `pack/words.py` holds the same words as `web/src/lib/briefing.ts`, and a test fails if they differ.

**The web app opens a pack** with no connection, and reads what was left out from the read-me's "Not in this pack" section. So that section's form is a contract too. `web/tests/fixtures/pack.zip` is a pack this code made, for the web app's tests; `tests/test_pack.py` fails if the code would now make another, and says how to write it again.

**The exporter builds it** (`runs/exporter.py`), one at a time, in a thread. It asks admission at the `export` stage, which refuses or says how much map the pack may hold. The extract goes to the highest zoom that keeps within that count of tiles. With no decision there is no pack. A pack is counted when it is asked for, and taken back out of the count when policy refuses it.

**A pack is kept in `GONOGO_DOWNLOADS`** (`runs/packs.py`), by default `~/.local/state/gonogo/downloads`, never inside the repository, readable by its owner only. It goes when its run is deleted or swept ([0046](../docs/adr/0046-briefings-are-kept-seven-days.md)).

**The tests** (`tests/test_pack.py`) make packs from the briefing schema's examples and read them back: the PDF's tags, language, title and structure, the GPX, the GeoJSON, the extract, and that nothing left out is told anywhere. Before a release, veraPDF checks the whole PDF/UA-1 profile by hand:

```sh
docker run --rm --network none -v "$PWD:/data:ro" verapdf/cli --flavour ua1 /data/briefing.pdf
```

## Working on the code

`scripts/check.sh` runs four tools in its App step, each at the version in `uv.lock`. By hand, from this directory:

```sh
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest
```

| Tool | Holds the code to |
| --- | --- |
| `ruff format` | One layout, so a diff shows only what changed |
| `ruff check` | The rules listed in `pyproject.toml`, each with its reason |
| `mypy` | Types, in strict mode: every function says what it takes and gives |
| `pytest` | The tests. A warning fails a test |

Rules for the code:

- **Every module opens with a comment that says why it exists,** as every script does.
- **The contracts are the JSON Schemas.** The code validates a document against its schema and holds no second description of it. A name the policy vocabulary lists, such as a domain, is plain text in code.
- **Versions are exact.** A dependency is added to `pyproject.toml` in the change that first imports it. To add or move one, edit the pin and run `uv lock` here.
- **A test never needs the network or a cloud credential.** It reads the repository's own files, or files it writes itself. A source is a recording, and the time is a clock the test sets, so no test waits.

## The image

One image, built from this directory in phase 4, with two roles selected by the first argument:

- `api`: accepts runs, serves the read model and SSE event streams.
- `worker`: consumes run requests, runs the supervisor graph, publishes run events.

Planned layout: the graph, a model factory that hides which cloud's Claude endpoint is used, Kafka producer and consumer wrappers that apply the CloudEvents envelope, and `schemas/events/` with one JSON Schema per event type, beside the document schemas already in [`schemas/`](schemas/README.md).

Governed by [0008](../docs/adr/0008-event-envelope-cloudevents-json.md), [0009](../docs/adr/0009-langgraph-app-shape.md), [0010](../docs/adr/0010-agent-state-per-cloud-checkpointer.md) and [0011](../docs/adr/0011-model-access-claude-per-cloud.md).

What the application does is decided in [0016](../docs/adr/0016-the-application-plan-risk-briefings.md): it turns a plan into a risk briefing. Read these before changing the graph or its data:

- The plan and envelope ([0017](../docs/adr/0017-plan-model-and-assessment-envelope.md)), the graph ([0018](../docs/adr/0018-assessment-graph.md)), findings ([0019](../docs/adr/0019-findings-in-cap-vocabulary.md)) and the briefing ([0020](../docs/adr/0020-briefing-contract.md)). Their schemas are in [`schemas/`](schemas/README.md).
- Source access ([0022](../docs/adr/0022-source-access-cache-and-evidence.md)) and the rules for reading fetched text ([0023](../docs/adr/0023-fetched-text-is-untrusted-data.md)).
- The policy decision points the app must ask ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). The app holds no prompt text and no thresholds.
- What may leave the home cloud ([0039](../docs/adr/0039-privacy-and-retention.md)), and the tests a change must pass ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)).
