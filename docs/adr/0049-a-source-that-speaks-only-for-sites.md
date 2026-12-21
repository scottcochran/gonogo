# 0049. A source that speaks only for sites

- Status: Accepted
- Date: 2026-12-17

## Context

The National Park Service publishes alerts about the places it manages. It is the authority there, and it says nothing of anywhere else. The registry had no way to say so. Coverage is a list of countries or states ([0021](0021-source-registry.md)), and the entry claimed the whole United States.

Two things went wrong with that claim:

- A plan with no park in it would be told that the Park Service has nothing to report. That is true of every town in the country, and it means nothing.
- The way out is reported open when a source of access and traffic answered and no closure lies on it ([0031](0031-emergency-planning-policy.md)). The park alerts are such a source. Their silence would open a road outside the park.

All the alerts were read on 2026-12-17. There were 628, about 278 parks. An alert gives the code of its park, a title, a paragraph and one of four categories. It gives no area and no dates.

| Category | Alerts | Holds, for example |
| --- | --- | --- |
| Danger | 5 | An eruption. A vehicle weight limit. An alert titled "Test Alert" |
| Park Closure | 172 | A park closed for the season. A closed trail. A bookshop's holiday. A telephone line that is down |
| Caution | 125 | High surf. Trail conditions |
| Information | 326 | A new telephone number. "SR 165 Carbon River/Fairfax Bridge is closed" |

A finding of kind `closure` on the destination blocks a plan whatever its levels ([0030](0030-verdict-thresholds.md)).

## Decision

**A source may declare that it covers sites.** `coverage` takes `sites`, with one kind of site. The first kind is `park`. Such a source covers a plan that touches one of its sites, and no other. A plan that touches none gets `not-covered`, not "nothing found".

**Such a source never shows that the way out is open.** Its silence says nothing of the road outside its sites. A closure it reported on the way out would still lose it.

**The outlines of the parks are kept in this repository,** like the weather zones ([0043](0043-weather-zone-outlines-kept-in-the-repository.md)). They come from the Park Service's own boundary layer, which needs no key. The app finds the parks a plan touches and asks about those by code, in one request.

**An alert is placed on the whole of its park.** It does not say which part it is about, except in words. Its headline starts with the park's name.

**No park alert is a closure, and none blocks a plan by itself.** Each is an `advisory`. Danger, Park Closure and Caution are `Moderate`, and Information is `Minor`. So each is a condition, in the Park Service's own words, with a link to the park's page of current conditions. The levels are the project owner's to set ([0019](0019-findings-in-cap-vocabulary.md)).

**Information is not left out.** Some of it closes roads, and nothing in the record tells which ([0048](0048-records-that-give-no-level.md)).

## Consequences

- The briefing no longer says that the Park Service was asked about a plan with no park in it.
- **A park that is closed entirely does not stop a plan to it.** The reader sees the alert as a condition. The verdict does not read it.
- A plan near several parks carries all of their alerts, the small ones too.
- An alert about December's holidays is a condition on a plan in March. The dates are only in the words.
- **The alerts of 58 places are not seen.** The service lists 475, and the boundary layer draws 417 of them. A plan that touches only a place that is not drawn is not covered. One that also touches a drawn park is not told what is missing. On 2026-12-17 those places had 29 of the 628 alerts. Another four named no place that the service lists.
- The outlines are 0.9 MB, and are rebuilt by hand when a park is drawn anew or added.
- In a state with no road feed, the primary way out stays unconfirmed, as it was.

## Decided against

- **Park Closure as a closure.** It would block every plan to a park with a closed trail. In winter that is most of the large ones.
- **Park Closure as `Unknown`.** The verdict would be "not enough information" for the same plans, all season.
- **Reading the words for what is closed.** A model may read prose into findings ([0023](0023-fetched-text-is-untrusted-data.md)). The checks on what it reads are not built. Revisit when they are: this source is a good first case, because the titles are short.
- **Asking by state.** The service allows it. The app would be sent alerts for parks far from the plan, and one with no outline would fail the whole state.
- **Fetching each park's boundary when it is needed.** The service draws all of them, the missing 58 perhaps included, at one request for each park. The app would have to ask about every park in a state before it knew which ones a plan touches.
- **Coverage as the country, with a rule for this one source in code.** The registry is where a source says what it speaks for, and river gauges have the same shape.

## Open questions

- Whether the river gauges should declare sites too. A gauge speaks for its river, and a box with no gauge in it is reported as nothing found.
- Whether the 58 missing boundaries should be taken from the alerts' own service, once there is a key.
- How the briefing groups many small conditions from one source. [0048](0048-records-that-give-no-level.md) asks the same.

## References

- [0019](0019-findings-in-cap-vocabulary.md), [0021](0021-source-registry.md), [0022](0022-source-access-cache-and-evidence.md), [0023](0023-fetched-text-is-untrusted-data.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md), [0043](0043-weather-zone-outlines-kept-in-the-repository.md), [0048](0048-records-that-give-no-level.md)
- The service: <https://www.nps.gov/subjects/developer/api-documentation.htm>
