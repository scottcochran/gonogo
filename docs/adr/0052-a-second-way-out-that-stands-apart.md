# 0052. A second way out that stands apart from the first

- Status: Accepted
- Date: 2026-12-21

## Context

Every profile requires a second way out, and an alternate counts only when it does not depend on the stretch of the first most likely to close ([0031](0031-emergency-planning-policy.md)). [0024](0024-geocoding-and-routes-on-open-data.md) expected the router's own alternates to give one. How code marks an alternate as standing apart was not decided.

The router was tried on 2026-12-21 with the roads of Minnesota. Shared means within 50 metres of the first way.

| Way out | First | The router's alternates share | Asked again with the first road ruled out |
| --- | --- | --- | --- |
| Duluth to Minneapolis | 249 km, 138 min | 50% and 50% | 299 km, 193 min, shares 2% |
| Rochester to Minneapolis | 134 km, 84 min | 74% and 53% | 173 km, 101 min, shares 2% |
| Itasca to Minneapolis | 360 km, 228 min | 57% and 27% | 374 km, 273 min, shares 1% |
| Ely to Duluth | 182 km, 122 min | 1% and 0% | 168 km, 138 min, shares 1% |
| Lutsen to Duluth | 148 km, 101 min | It offers none | 255 km, 390 min, shares 5% |
| The end of the Gunflint Trail to Duluth | 262 km, 207 min | It offers none | There is no other way |

An alternate is a second good road for the same trip. It is not a way out when the first is closed.

A line drawn by hand cannot be compared. Points placed every 2 km along the Lutsen road, about 100 metres off it, put only 36% of the road within 50 metres of the line. The same road would pass for a second one. The router's own matching did not mend it.

## Decision

**The second way out is asked for with the first one ruled out.** Code takes up to 48 points along the first way out, leaves out the stretch at each end, and asks the router for a route that uses none of those roads. Points rule out a road and not the crossings over it. The router allows 50 without a change to its settings.

**Code then measures what it shares with the first,** and does not trust the request to have worked. It stands apart when nothing is shared beyond the stretch allowed at each end. Shared means within 50 metres.

**How much may be shared at each end is a number in policy,** by profile, and admission returns it with the rest of the emergency plan's table. The first value is 5 km. Some must be allowed: a party leaves by the road it is on. Too much would hide the stretch that matters.

**A destination on a long dead end has no second way out.** The briefing says so, and the verdict is `insufficient-information`. That is the true answer for the end of the Gunflint Trail.

**Only a way out the router drew has a second one.** The app asks the router for the first way again, and compares it with the plan's. When they differ, as they do for a line drawn by hand, no second way out is given.

**The user confirms the first way. Code adds the second.** It is found after the plan is confirmed and before the envelope is built, so the sources are asked about both ([0017](0017-plan-model-and-assessment-envelope.md)). The briefing draws it.

**A second way out is open on the same terms as the first.** A source for access and traffic must have answered for the envelope, and no closure may lie on it. When a closure lies on either, code asks the router for a way round it before it reports that way as lost.

## Consequences

- A second way out in a briefing is a different road, and the briefing can say how much longer it is.
- **It can be much longer.** From Lutsen it takes four times as long. That is shown, not judged.
- **The envelope grows.** Two corridors meet more findings, and a large plan may pass its size limit and be refused.
- **`proceed` becomes possible, but not widely.** A way out is open only where a road feed answers, which is Minnesota, Washington and Wisconsin. A plan near its date also needs `us-cdc-health-alerts`, which has no access.
- A user who draws a route by hand gives up the second way out. The screen says so before they do.
- Policy's answer gains a number, so the contract version goes to 7.

## Decided against

- **The router's own alternates as the second way out.** Of the six ways tried, one had an alternate that stands apart.
- **Counting an alternate that shares some share of the first,** such as a third. The shared part may be the bridge.
- **A strip drawn along the first road as an area to avoid.** It gave the same routes. It needs two of the router's limits raised, and it rules out crossing the first road as well.
- **Matching a hand-drawn line to the road,** then comparing. The router kept 47 of 147 km of a line drawn 20 metres off.
- **Asking the user to confirm the second way.** It is the plan for a bad day, and one more thing to get wrong on a good one.

## Open questions

- Whether 5 km is right, and whether it should differ by profile or by mode. For a party on foot it is long.
- Whether a second way out should have a longest time, past which it does not count.
- Whether two ways that stand apart can still close together, in one flood or one fire. A finding on both would show it.

## References

- [0017](0017-plan-model-and-assessment-envelope.md), [0018](0018-assessment-graph.md), [0024](0024-geocoding-and-routes-on-open-data.md), [0026](0026-policy-engine-opa-sidecar.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md), [0044](0044-build-the-app-locally-before-the-rest-of-the-sources.md)
- Valhalla's route API: <https://valhalla.github.io/valhalla/api/turn-by-turn/api-reference/>
