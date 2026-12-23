# 0053. A closure on the road, and the way round it

- Status: Accepted
- Date: 2026-12-21

## Context

A finding is on the plan when its area meets the plan itself ([0017](0017-plan-model-and-assessment-envelope.md)). A way out is lost when a closure lies on it with no way round ([0031](0031-emergency-planning-policy.md)), and code asks the router for a way round first ([0052](0052-a-second-way-out-that-stands-apart.md)). Two things were not decided: when a closure is on a road, and which way round is good enough.

**A line has no width.** The recorded work zones of Minnesota were laid over the router's own ways on 2026-12-21.

| Way | Work zone | Nearest point | Runs within 50 m for |
| --- | --- | --- | --- |
| Duluth to Minneapolis | I-35 southbound | 16 m | 1,728 m of 4,674 m |
| Duluth to Minneapolis | I-35W southbound | 20 m | 1,740 m of 1,740 m |
| Lutsen to Duluth | I-35 southbound | 6 m | 2,828 m of 4,674 m |
| Rochester to St. Cloud | MN 51, a street beside the way | 44 m | 7 m of 812 m |

The first three are on the way and none of them touches its line. Had one been a closure, it would have been a condition beside the plan. The plan's own road would be shut and the plan not blocked.

## Decision

**A finding about roads is on a way when it runs along it.** It is on the way when it touches the line, when it is a point within 50 m of it, or when it is a line that runs within 50 m of it for 150 m, or for half its own length if that is less. A side street that only reaches the way is not on it.

**This holds for closures and for findings in the domain of access and traffic,** on the way in and on the way out. Any other finding is where it is drawn. A river gauge beside a bridge says nothing of the bridge.

**A closure on the plan's own road still blocks the plan,** by its levels, as before ([0030](0030-verdict-thresholds.md)). A way round does not change the verdict on the plan the user confirmed. It is what the emergency plan offers.

**For each way out with a closure on it, code asks the router for a way round.** The road is ruled out at points on the way itself where the closure lies, and the answer is laid over every closure that was found. The router is asked up to four times. For the second way out the first is ruled out as well, or the router would go back to it.

**A way round counts when all of these hold:**

| Condition | Why |
| --- | --- |
| No closure lies on it | It would not be a way round |
| It stays inside the area the sources were asked about | Beyond it, a closure would not have been seen |
| It stands apart from the other way out, unless that one is shut | The first way round may be the second way. Then the first is lost, and the second is the way out |

Otherwise the way is lost, as it is when the router cannot be asked. A way drawn by hand has no way round.

**The briefing draws the way as it goes round,** with its own length and time, and names the closures it avoids. The plan is kept as the user confirmed it.

## Consequences

- More work zones are on the plan, and more plans are blocked by a closure of their own road.
- **A closure of the other carriageway counts too.** The feed's line cannot be told from the plan's own side. That errs toward the closure.
- A second way out with a closure on it no longer costs a plan its verdict when there is a short way round.
- A long way round is lost if it leaves the area assessed. The corridor by car is 5 to 20 km either side, by profile. Of 33 closures placed on eleven real ways in Minnesota, 21 had a way round inside 10 km. Of 27 placed on nine second ways, 11 had one. The rest were lost.
- The window is not widened for the time a way round takes. The slack after covers it.
- A closure of the way in blocks the plan and is given no way round. The user can choose another way and ask again.

## Decided against

- **Ruling out only the closure on a second way.** Nothing then keeps the router off the first way. None of the 27 had a way round that counted.
- **Widening every finding by 50 m.** It moved a river gauge onto a plan that passed near it.
- **Ruling out the closure's own shape.** Drawn along the other carriageway, it leaves the plan's own side open, or shuts the wrong road.
- **Letting a way round clear the plan's verdict.** The user confirmed a road that is shut. They should see that, and choose.
- **Asking the sources again about a wider area.** The run has a deadline, and the way round has no bound.

## Open questions

- Whether the direction the feed gives could tell one carriageway from the other.
- Whether a way in with a closure on it should be offered a way round on the Confirm screen, before the run goes on.

## References

- [0017](0017-plan-model-and-assessment-envelope.md), [0024](0024-geocoding-and-routes-on-open-data.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md), [0048](0048-records-that-give-no-level.md), [0052](0052-a-second-way-out-that-stands-apart.md)
- `app/tests/recordings/us-mn-work-zones/every-work-zone`, recorded on 2026-12-17
