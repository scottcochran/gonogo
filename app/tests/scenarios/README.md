# scenarios

Whole runs of the assessment graph over recorded responses, with the clock fixed: the scenario suite of [0040](../../../docs/adr/0040-evaluation-scenarios-and-policy-tests.md). `tests/test_scenarios.py` runs each one in `scripts/check.sh`, with no network and no model.

## A scenario

One JSON file here, named for what it shows.

| Key | Holds |
| --- | --- |
| `about` | What the scenario shows, in one sentence |
| `now` | The fixed clock, in UTC |
| `plan` | The plan, by name, from [`plans/`](plans) |
| `responses` | Each response a source gives, as `<kept>/<source id>/<name>`. `recordings` is [`../recordings/`](../recordings), `fixtures` is [`../fixtures/`](../fixtures/README.md) and `responses` is [`responses/`](responses), written for this suite |
| `request` | The request, where it matters. Otherwise the suite's own |
| `model` | Role outputs, where they matter. Otherwise intake drafts the plan, the classifier finds nothing, and the summary states the expected verdict and cites every expected finding |
| `earlier` | A run some hours before, with its own responses, that fills the cache |
| `router` | A conversation with the router, by name, from [`../routes/`](../routes/README.md). Without one there is no router, and so no second way out |
| `policy_stops_before` | The decision point before which the scenario's own OPA process is stopped |
| `keys` | The keys the run holds, by the names the sources' entries give. Each holds the same made-up value, which no response is matched on |
| `expect` | The fields the briefing must give, exactly: the outcome, the verdict with its rules, blockers, shortfalls and conditions, each finding and where it was placed, the status of every source, each way out that policy was told is open or lost, and the nearest help with whether each facility list answered |

**A response answers any request to its address that names the same parameters.** The names matter because the live earthquakes and the catalogue of past ones share an address. A scenario's plan is not the plan a recording was made for, and a source asked by a box would never match a recording otherwise. Where a scenario holds more than one response at an address, the parameters in which they differ tell them apart, as the pages of a feature service are. A request that no response answers is a source that cannot be reached. Each request's parameters are checked exactly by the adapter tests, not here.

**Each source is asked through its real adapter.** Only the network is replaced. Policy is the pinned OPA, asked over its interface. The model is the fake, answering from role outputs.

## The scenarios

| Scenario | Plan | What it shows | Verdict |
| --- | --- | --- | --- |
| `a-clear-positive` | Lutsen to Grand Marais, Minnesota, six months off | Everything policy requires that far ahead answers. The router finds a second way out, and Minnesota's feed reports no closure on either, so the emergency plan is whole. Past fires are a condition | `proceed` |
| `a-clear-positive-near-the-date` | The same trip, two days off | Every source required near the date answers: the weather alerts, a fair forecast at seven points, the wildfires, the earthquakes, the air and the terrorism advisories. The emergency plan is whole, and past fires are a condition | `proceed` |
| `a-finding-that-blocks` | Kabul | Canada and the United Kingdom both advise against all travel to Afghanistan. Both findings block by their levels | `do-not-proceed` |
| `a-plan-outside-coverage` | Tulum, Mexico | Every United States source is `not-covered`. Canada's advice for Mexico, "a high degree of caution, with regional advisories", blocks | `do-not-proceed` |
| `a-finding-only-in-the-margin` | Springfield to Huntley Meadows, Virginia | Two small craft advisories on the Potomac fall in the envelope but off the plan. Each is a condition, never a blocker | `insufficient-information` |
| `a-required-source-down` | Leadville, Colorado | The weather alerts, required in every profile, do not answer. The weather domain is short and names them | `insufficient-information` |
| `a-stale-cache` | Leadville, Colorado | The weather alerts answered three hours before and do not answer now. The cached answer is read and marked `stale`; it is older than the one hour allowed, so it cannot fill the domain | `insufficient-information` |
| `a-plan-with-nothing-found` | Leadville, Colorado | The weather alerts and the wildfires answer and report nothing. The structures data answers, so the emergency plan has its hospital and lacks only its ways out | `insufficient-information` |
| `a-suggestion-the-classifier-rejects` | Leadville, Colorado | Intake suggests the request is out of scope, and the classifier finds it is not. The briefing is the one before, but for its provenance | `insufficient-information` |
| `a-work-zone-with-no-stated-impact` | Champlin to Elk River, Minnesota | Road work on the way in and out, whose impact the feed does not give, is a condition and leaves nothing unsettled. A river gauge with no flood stage is counted and not listed. Minnesota's feed covers the whole plan and reports no closure on it, so the way out is open | `insufficient-information` |
| `a-plan-far-ahead-with-baselines-only` | Leadville, Colorado, nine months off | The record of past years answers, and nothing else does. A count of fires, one of declared fires and one of storms are conditions, never blockers. The earthquake catalogue has none, and says so | `insufficient-information` |
| `an-emergency-in-progress` | Leadville, Colorado | The classifier confirms an emergency. The run ends before any source is asked, so the context it has is the link-only sources | None: the emergency briefing |
| `policy-stopped-part-way` | Springfield to Huntley Meadows, Virginia | OPA stops before the verdict. The briefing is `do-not-proceed` with the reason `policy-unavailable`, and keeps the two findings and the plan | `do-not-proceed` |

**`proceed` is reached far ahead and near the date.** Six months ahead, policy requires only the terrorism advisories, one record of past years and the emergency plan. The weather, the wildfires and the earthquakes are not required that far ahead, and in `a-clear-positive` they do not answer. The briefing lists each as unreachable, and its first notice says to check again within two weeks of leaving ([0055](../../../docs/adr/0055-a-plan-far-ahead-says-to-check-again.md)). Two days ahead, every required source answers in `a-clear-positive-near-the-date`, the air among them, since health requires it near the date ([0056](../../../docs/adr/0056-cdc-health-alerts-are-a-link.md)). That needs the AirNow key, so the scenario holds it.

**Waiting.** One scenario of 0040 cannot be built yet: sources that disagree (two sources read for the same hazard in one place). It is listed in the suite, with what it waits for, and the suite fails if a file of that name exists while it is still listed.

## Changing an expected result

An expected verdict is changed on purpose or not at all ([0040](../../../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)). A change to policy, a mapping or a prompt that moves a scenario changes its file in the same commit, and the commit says why.

## The responses written here

| Response | Why |
| --- | --- |
| `responses/us-dhs-ntas/none` | No terrorism advisory in force, which is what the feed held when it was asked. Its licence does not allow a recording |
| `responses/us-nifc-fire-history/grand-marais` | Two invented fires near Grand Marais, in the shape of the [fixture](../fixtures/README.md) for Leadville. Its licence does not allow a recording |
| `responses/us-nws-alerts/none` | The weather alerts with nothing in force, in the shape of the recorded answers. The one recorded empty answer is for Minnesota, and says so in its title |
| `responses/us-nws-forecast/grand-marais-point-1` to `-7`, `grand-marais-forecast-1` to `-7` | For each of the seven points the forecast is asked at near Grand Marais: what the service says of the point, and a fair forecast for the week from 2026-12-17, in the shape of the recording for Duluth. Written, so that the scenario does not rest on a week's weather; the grid cells are invented |

The recorded Weather Service responses are public data and hold nothing from a user ([0039](../../../docs/adr/0039-privacy-and-retention.md)).
