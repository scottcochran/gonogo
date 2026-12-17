# 0048. Records that give no level

- Status: Accepted
- Date: 2026-12-17

## Context

A finding has three levels, and `Unknown` is one of their values ([0019](0019-findings-in-cap-vocabulary.md)). `Unknown` is not low. A finding on the plan whose severity is `Unknown` leaves the verdict at "not enough information" ([0030](0030-verdict-thresholds.md)).

Some sources have many records that give no level. Their feeds showed the following:

| Source | Records | That give no level | Why |
| --- | --- | --- | --- |
| Minnesota's work zones, 2026-12-17 | 67 work zones | 38 | The impact on traffic is "unknown" |
| Washington's work zones, 2026-12-17 | 379 work zones | 379 | The same |
| Wisconsin's work zones, 2026-12-17 | 1,929 work zones | 0 | |
| River gauges near Minneapolis, 2026-12-11 | 19 gauges | 10 | No flood stage is defined for the gauge |
| The same | | 2 | The gauge has no current reading |

These are three different things under one word:

- The work is there. How much it slows traffic is not said.
- The gauge can never report a flood, whatever the river does.
- The gauge should report, and does not.

Minnesota and Wisconsin also list detours: 20 and 97. A detour is the way round a closure. It is drawn along roads that are open.

## Decision

**`Unknown` is kept for a record that should tell us of a risk and does not.** A gauge with no current reading, or out of service, stays `Unknown`. A flood there could be missed.

**A record that says something is there, and not how bad it is, may be given a level in its entry.** The project owner sets it, as every level. The headline must say what the source did not. A work zone with no stated impact is `Moderate`, and its headline ends "(impact on traffic not stated)". It is a condition in every profile that has thresholds. It does not block, and it does not leave the verdict unsettled.

**A record that can tell nothing about a risk is left out, and counted.** The entry names such records with `leave_out`: a field, and the values of it. They are not findings. A gauge with no flood stage is one. So are a detour, whose closure is in the same feed, and work that is cancelled or completed.

**The briefing says how many were left out.** The source's line in the ledger gives the number inside the area assessed, as `left_out`. The web app and the pack's PDF show it. The briefing stays at version 1: the field is added, and nothing changes meaning ([0020](0020-briefing-contract.md)).

**A source whose every record was left out did not report nothing.** It is not shown as "nothing for this plan". It answered, and said nothing about a risk.

## Consequences

- A plan beside ordinary road work in Washington can be settled. So can one beside a small river whose gauge has no flood stage.
- **A full closure that a feed did not mark is only a condition.** The reader sees it, with the words "impact on traffic not stated".
- Such a source can also leave the way out reported as open ([0031](0031-emergency-planning-policy.md)): no closure was reported on it. The finding beside it says what is not known.
- A wrong value in `leave_out` hides a warning. Each value is reviewed like a level, and a test holds that every detour recorded belongs to a work zone in the same feed.
- A briefing in Washington can carry many of these conditions. A trip from Seattle to Leavenworth met 92 records on 2026-12-17, with 29 distinct headlines.

## Decided against

- **Keeping every such record `Unknown`.** Most long routes in Washington would get "not enough information" all year, and the words would soon mean little. Revisit if a feed begins to give the impact for most of its records: one without it would then stand out.
- **Leaving out work zones with no stated impact.** The briefing would not mention road work that is there. Washington's feed would never report anything.
- **Giving a level to a gauge with no flood stage.** It would put a condition in the briefing about a flood the gauge can never report.
- **Giving a level to a gauge with no current reading.** A broken gauge on a river in flood would be a condition like any other.
- **Reading the impact from the words.** "Entrance Ramp Closed" is plain to a person. The words have no fixed list, and are fetched text ([0023](0023-fetched-text-is-untrusted-data.md)). One exception is in the mapper. Wisconsin gives a closed ramp the same impact as a closed road, and each of the 82 recorded starts with the word "Ramp". Such a record is `Moderate` and not a closure. If Wisconsin ever wrote a closed road that way, it would be a condition and not a blocker.

## Open questions

- How a briefing shows many small conditions from one source: whether they are grouped, and whether one project that appears in many records is one condition.
- Whether planned projects that the source has not brought up to date in years should be shown. On 2026-12-17 that was 294 of Washington's 379, last changed in May 2024.

## References

- [0019](0019-findings-in-cap-vocabulary.md), [0020](0020-briefing-contract.md), [0022](0022-source-access-cache-and-evidence.md), [0023](0023-fetched-text-is-untrusted-data.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md)
- The Work Zone Data Exchange format: <https://github.com/usdot-jpo-ode/wzdx>
