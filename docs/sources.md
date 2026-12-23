# Sources: from a question to a finding

The application asks government and aid-agency sources about a plan and turns their answers into findings. Policy reads the findings and sets the verdict ([policy.md](policy.md)). This document explains the road between: how a source is chosen, asked and read, and what the app will not claim from it.

It is an explanation, not a decision. The decisions are in ADRs [0021](adr/0021-source-registry.md) to [0025](adr/0025-seasonal-and-historical-baselines.md), and in the later ones named below. The list of sources, what each one gives and what is wrong with each are in [sources/README.md](../sources/README.md). The modules are in [app/README.md](../app/README.md#asking-a-source).

## The road

| Step | What happens | Where |
| --- | --- | --- |
| 1. The registry | One file per source says who owns it, what it speaks for, its licence, how it is asked and how its records are read | `sources/` |
| 2. The source plan | Policy lists the sources to ask, by the kind of plan and how far off it is | `policy/` |
| 3. The question | An adapter asks about the area around the plan, as the file says | `app/src/agents/sources/` |
| 4. The answer | The whole answer is understood, or the source was not reached | The same |
| 5. The findings | Each record becomes one finding, with levels from the file's tables | The same |
| 6. The place | Code sets each finding against the plan: on it, beside it, or outside and dropped | `app/src/agents/envelope.py` |
| 7. The facts | Code tells policy what each source did. Policy names its status | `policy/` |

No model takes part in any of these steps.

## Three answers, kept apart

| The source | Is | Policy may |
| --- | --- | --- |
| Reported something | Reached, with findings | Weigh them |
| Said there is nothing | Reached, with nothing | Count it as a clear answer |
| Did not give a whole answer that was understood | Not reached | Never read it as nothing |

An error, a page of HTML, a list cut short and a record that cannot be placed are all the third. One bad record fails the whole answer, because the record left out might be the warning ([0022](adr/0022-source-access-cache-and-evidence.md)).

A source that does not speak for the place is not asked, and is `not-covered`. That is not "nothing found" either.

## Levels are never guessed

A finding has a severity, an urgency and a certainty, from the Common Alerting Protocol ([0019](adr/0019-findings-in-cap-vocabulary.md)). The source's file has a table from the source's own terms to those levels. A term with no row is `Unknown`, which is not low. It is counted.

A record that can tell nothing about a risk, such as a river gauge with no flood stage, is left out and counted ([0048](adr/0048-records-that-give-no-level.md)).

## Four kinds of source

| Kind | Gives | Its file has | Decided in |
| --- | --- | --- | --- |
| Hazards and advice | Findings about now, or the days ahead | `mapping` | [0022](adr/0022-source-access-cache-and-evidence.md) |
| The past | A count of the years in which something happened here | `history` | [0025](adr/0025-seasonal-and-historical-baselines.md), [0051](adr/0051-counting-past-years-from-uneven-records.md) |
| Facilities | The nearest hospitals, shelters and stations | `listing` | [0050](adr/0050-facilities-from-the-national-structures-data.md) |
| Link-only | A link for the reader to follow | `link_only_because` | [0021](adr/0021-source-registry.md) |

A count of the past is a condition at most. It never blocks a plan.

## Words a model reads

Some records say what matters only in prose: a park's notice that one road is closed. A model may read that prose, and the prose may be hostile. So a model's answer is not a finding until code has checked it ([0023](adr/0023-fetched-text-is-untrusted-data.md)).

| The model gives | Code writes, from the record |
| --- | --- |
| A quote, and the kind, category, levels and response it reads there | The source, the area, the times, the headline, the link and the evidence |

| A finding is rejected when | Because |
| --- | --- |
| It is not in the shape of a finding, or gives a part that is code's | Text must not move a warning, end it, or send a reader elsewhere |
| It is of kind `baseline` | Only a count makes one |
| Its quote is under 24 characters or three words | One common word could anchor anything |
| Its quote is not one unbroken run of the text, character for character | The model may have made it up |

**It only adds.** The checks return new findings and nothing else. Every finding code mapped stays as it was, and so does what the source answered. Rejections are counted for the source.

**A true quote does not make a true finding.** The checks show that the words are there. They do not show that the levels fit the words. The model suite is to measure that ([0040](adr/0040-evaluation-scenarios-and-policy-tests.md)).

**No model reads a source yet.** The checks exist, and the step of the graph that would use them does not. Which sources' words are worth reading is open ([PLAN](../PLAN.md#open-decisions)).

## Asking every source once

```sh
cd app
uv run --locked python -m agents.probe
```

It asks each source once, as a run would, about a small plan near a place the source covers, and prints a table. It needs `SOURCES_CONTACT`, and sends that address to every source. It writes no file. It ends with 1 if a source is blocked or not reached.

| State | Means |
| --- | --- |
| reached | A whole answer arrived and was understood |
| blocked | The source refused the request, with 401, 403 or 451 |
| waiting for a key | Its key is not in the environment |
| not reached | Anything else, with the reason |
| no access | The registry does not yet say how it is asked |

A source may refuse the address a cloud asks from and look well from a laptop. So phase 8 is done only when this has been run from each cloud. That waits for the clouds' networks ([PLAN](../PLAN.md)).

### From one machine, 2026-12-21

Asked at 06:39 UTC from a machine in no cloud, under a client name with no contact address, and with no keys.

| Source | State | Detail |
| --- | --- | --- |
| `ca-travel-advice` | reached | 1 finding |
| `gdacs-alerts` | reached | nothing to report |
| `osm-facilities` | no access | the registry does not say how it is asked |
| `uk-fcdo-travel-advice` | reached | 1 finding |
| `us-airnow` | waiting for a key | AIRNOW_API_KEY |
| `us-cdc-health-alerts` | no access | the registry does not say how it is asked |
| `us-dhs-ntas` | reached | nothing to report |
| `us-fema-disaster-declarations` | reached | nothing to report |
| `us-fema-open-shelters` | reached | 0 places |
| `us-mn-work-zones` | reached | 5 findings |
| `us-nhc-outlooks` | reached | nothing to report |
| `us-nifc-fire-history` | reached | 1 finding |
| `us-nifc-wildfires` | reached | nothing to report |
| `us-nps-alerts` | waiting for a key | NPS_API_KEY |
| `us-nws-alerts` | reached | nothing to report |
| `us-nws-forecast` | reached | 20 findings |
| `us-nws-river-gauges` | reached | 1 finding |
| `us-usgs-earthquake-history` | reached | nothing to report |
| `us-usgs-earthquakes` | reached | nothing to report |
| `us-usgs-structures` | reached | 29 places |
| `us-wa-work-zones` | reached | nothing to report |
| `us-wi-work-zones` | reached | 12 findings, 2 records left out |

22 sources: 18 reached, 0 blocked, 2 waiting for a key, 0 not reached, 2 no access. Another 7 are link-only, and not asked.
Weather zones that are not kept, and were fetched: 0.

### From one machine, 2026-12-23

Asked at 04:02 UTC, the same way, with the AirNow key and no other. `us-cdc-health-alerts` had become link-only ([0056](adr/0056-cdc-health-alerts-are-a-link.md)), so 21 were asked. A run a minute before, with no key read, found the forecast too slow to answer once; this one is the record.

| Source | State | Detail |
| --- | --- | --- |
| `ca-travel-advice` | reached | 1 finding |
| `gdacs-alerts` | reached | nothing to report |
| `osm-facilities` | no access | the registry does not say how it is asked |
| `uk-fcdo-travel-advice` | reached | 1 finding |
| `us-airnow` | reached | nothing to report |
| `us-dhs-ntas` | reached | nothing to report |
| `us-fema-disaster-declarations` | reached | nothing to report |
| `us-fema-open-shelters` | reached | 0 places |
| `us-mn-work-zones` | reached | nothing to report |
| `us-nhc-outlooks` | reached | nothing to report |
| `us-nifc-fire-history` | reached | 1 finding |
| `us-nifc-wildfires` | reached | nothing to report |
| `us-nps-alerts` | waiting for a key | NPS_API_KEY |
| `us-nws-alerts` | reached | nothing to report |
| `us-nws-forecast` | reached | 16 findings |
| `us-nws-river-gauges` | reached | 1 finding |
| `us-usgs-earthquake-history` | reached | nothing to report |
| `us-usgs-earthquakes` | reached | nothing to report |
| `us-usgs-structures` | reached | 29 places |
| `us-wa-work-zones` | reached | nothing to report |
| `us-wi-work-zones` | reached | 4 findings, 2 records left out |

21 sources: 19 reached, 0 blocked, 1 waiting for a key, 0 not reached, 1 no access. Another 8 are link-only, and not asked.
Weather zones that are not kept, and were fetched: 0.

**An answer is not a check of its content.** It shows that the source can be asked and read. The counts are for the places the probe asks about, on that day.
