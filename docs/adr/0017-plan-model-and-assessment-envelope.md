# 0017. Plan model and the assessment envelope

- Status: Accepted
- Date: 2026-12-10

## Context

Plans change. A road closes and the party takes another. A storm delays departure by a day. Someone turns back early. An assessment of only the planned point and the planned hours says nothing about any of these.

The requirement is an assessment "time and location bounded sufficient to allow for divergence from the main plan". That needs a stated shape and a stated period, wider than the plan, that every source is asked about.

How much wider is a judgement about risk, so it belongs with policy ([0026](0026-policy-engine-opa-sidecar.md)). Working out the shape is geometry. Rego has no geometry functions, and a model cannot be trusted to compute a buffer.

## Decision

**A plan has five parts.**

| Part | Holds |
| --- | --- |
| `profile` | One of the activity profiles ([0016](0016-the-application-plan-risk-briefings.md)) |
| `destination` | One or more points or areas |
| `ingress` | Where the party starts, how it travels, and the route confirmed by the user |
| `egress` | Where it goes afterwards, how, and the route. Defaults to the ingress reversed |
| `window` | Arrival and departure times at the destination, with a time zone |

Each leg names one travel mode. The first version has three: `drive`, `cycle` and `walk`, the modes the router can route ([0024](0024-geocoding-and-routes-on-open-data.md)). The plan's JSON Schema is in `app/schemas/plan/`, versioned as the briefing's is ([0020](0020-briefing-contract.md)).

**The envelope is the plan, widened by margins.**

| Envelope part | Built from | Margin |
| --- | --- | --- |
| Destination area | The destination | A radius around it |
| Ingress corridor | The confirmed route and its alternates ([0024](0024-geocoding-and-routes-on-open-data.md)) | A width either side |
| Egress corridor | The same, for the way out | A width either side |
| Time window | Each leg's travel period and the stay | Slack before, slack after, and an allowance for delay on each leg |

**Margins are policy data.** They are set per profile and travel mode in the policy bundle ([0027](0027-policy-bundle-as-a-second-image.md)) and returned by admission once the plan's profile and modes are known ([0026](0026-policy-engine-opa-sidecar.md)). A backcountry trip on foot gets a wide area and long slack. A city event gets a narrow one.

**Code computes the envelope.** A Python module builds it from the plan and the margins: buffers in a local projected coordinate system, results in GeoJSON (RFC 7946, WGS 84). The model takes no part. This module is trusted code in the same sense as the policy, and is tested the same way ([0040](0040-evaluation-scenarios-and-policy-tests.md)).

**Every source is asked about the envelope, and every finding is placed in it.**

| Tag | Meaning |
| --- | --- |
| `on-plan` | The finding's area and period meet the plan itself |
| `in-margin` | They meet only the widened envelope |
| `outside` | They meet neither. Dropped from the briefing, counted in the source ledger |

**A finding in the envelope also records what it meets:** `destination`, `ingress`, `egress`, or more than one. Rules about the destination, or about every way out, read this ([0019](0019-findings-in-cap-vocabulary.md), [0030](0030-verdict-thresholds.md)).

Thresholds treat the two tags differently ([0030](0030-verdict-thresholds.md)): a severe finding on the plan can block it, while the same finding in the margin becomes a condition and a turn-back trigger ([0031](0031-emergency-planning-policy.md)).

**The envelope has a size limit,** set in policy ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)). Admission checks it once the envelope is built ([0026](0026-policy-engine-opa-sidecar.md)). A plan too large to assess is refused with the reason, not assessed thinly.

## Consequences

- The briefing can say what it covered, on a map and in words: this area, these roads, these days.
- The alternates and the margins are where the emergency plan's egress options come from.
- A wider envelope means more source calls and more findings to read. Margins are a cost setting as well as a safety one.
- Results near the poles and across the antimeridian need care in the buffer code. The first catalogue's coverage ([0021](0021-source-registry.md)) avoids both.

## Decided against

- **Assessing the destination point and the planned dates only.** It misses the route and any change of plan. This is what the requirement rules out.
- **Letting the model choose how far to look.** Not repeatable, and not testable against a threshold.
- **Fixed margins in code.** A change of margin would be a release instead of a policy change with a test.
- **A grid of cells (H3 or S2) instead of shapes.** Cells make caching simple but blur the edge of a closure or an evacuation zone. Revisit for the source cache ([0022](0022-source-access-cache-and-evidence.md)) if lookups become slow.
- **PostGIS for the geometry.** A database round trip for each test, and geometry logic in SQL. Revisit if findings are ever queried across runs.

## Open questions

- Travel by air or water, where the "route" is not a road and alternates mean something else.
- Whether the user may widen the margins beyond policy. Narrowing them is not allowed.

## References

- RFC 7946, the GeoJSON format
- [0016](0016-the-application-plan-risk-briefings.md), [0019](0019-findings-in-cap-vocabulary.md), [0020](0020-briefing-contract.md), [0024](0024-geocoding-and-routes-on-open-data.md), [0026](0026-policy-engine-opa-sidecar.md), [0030](0030-verdict-thresholds.md), [0031](0031-emergency-planning-policy.md), [0040](0040-evaluation-scenarios-and-policy-tests.md)
