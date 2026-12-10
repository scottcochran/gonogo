# 0019. Findings: one record shape, CAP vocabulary

- Status: Accepted
- Date: 2026-12-10

## Context

Sources do not speak the same language. A weather service issues alerts with a severity, an urgency and a polygon. A foreign ministry issues a country-wide level from 1 to 4. A park publishes a paragraph saying a road is closed. A highway agency publishes a list of incidents.

Policy ([0030](0030-verdict-thresholds.md)) can only compare what is expressed the same way. It needs every result reduced to one record, with levels that can be ordered, before any threshold is applied.

The Common Alerting Protocol (CAP 1.2, an OASIS standard) already defines such a vocabulary, and many government alert feeds publish in it directly.

## Decision

**Every source result becomes one or more findings.** One schema, in `app/schemas/finding/`, with its version in the file name as the briefing's has ([0020](0020-briefing-contract.md)).

| Field | Holds |
| --- | --- |
| `source` | The registry id ([0021](0021-source-registry.md)) and its authority tier |
| `kind` | `alert`, `advisory`, `closure`, `incident`, `observation` or `baseline` ([0025](0025-seasonal-and-historical-baselines.md)) |
| `domain` | Advisories, weather, hazards, access and traffic, health, security, or seasonal and historical |
| `category` | CAP's category, such as `Met`, `Fire`, `Health`, `Transport` or `Security` |
| `severity` | CAP: `Extreme`, `Severe`, `Moderate`, `Minor`, `Unknown` |
| `urgency` | CAP: `Immediate`, `Expected`, `Future`, `Past`, `Unknown` |
| `certainty` | CAP: `Observed`, `Likely`, `Possible`, `Unlikely`, `Unknown` |
| `response` | CAP's response type, where the source gives or implies one: `Shelter`, `Evacuate`, `Prepare`, `Execute`, `Avoid`, `Monitor`, `Assess`, `AllClear` or `None` |
| `area` | GeoJSON, or a named region resolved to one |
| `issued`, `effective`, `expires` | From the source |
| `fetched` | When this cloud retrieved it |
| `headline`, `link` | The source's own words and its page |
| `evidence` | The hash and location of the raw response ([0022](0022-source-access-cache-and-evidence.md)) |
| `method` | `mapped` or `extracted` |
| `quote` | For `extracted` findings, the exact source text relied on ([0023](0023-fetched-text-is-untrusted-data.md)) |
| `relation` | `on-plan` or `in-margin` ([0017](0017-plan-model-and-assessment-envelope.md)) |
| `meets` | Which parts of the envelope it touches: `destination`, `ingress`, `egress` ([0017](0017-plan-model-and-assessment-envelope.md)) |

**Levels are ordered, not scored.** Severity, urgency and certainty are ordinal. Policy compares them; nothing adds or averages them.

**`Unknown` is not low.** `Unknown` has no place in the order. It is never below a threshold, and never at or above one. A finding that cannot be placed leaves the verdict unsettled, and an unsettled verdict cannot be positive ([0030](0030-verdict-thresholds.md)). The schema requires all three levels on every finding, so a record with a level missing is invalid. It is not read as low.

**Native scales are mapped by tables, not by the model.** Each source's registry entry holds its mapping. For example, a travel advisory scale:

| Source level | Severity | Certainty | Response |
| --- | --- | --- | --- |
| 1 | `Minor` | `Likely` | `None` |
| 2 | `Moderate` | `Likely` | `Monitor` |
| 3 | `Severe` | `Likely` | `Assess` |
| 4, "do not travel" | `Extreme` | `Likely` | `Avoid` |

The `kind` and the `response` are how policy recognises a closure, an evacuation order or a "do not travel" advisory ([0030](0030-verdict-thresholds.md)). A mapping table sets them; the model does not.

Sources that publish CAP are mapped field for field. The mapping tables are reviewed like policy and covered by the same tests ([0040](0040-evaluation-scenarios-and-policy-tests.md)).

**Free text is the only place the model assigns a level,** under the rules in [0023](0023-fetched-text-is-untrusted-data.md). Such findings are marked `extracted`. Each profile's thresholds say whether an extracted finding may block ([0030](0030-verdict-thresholds.md)).

## Consequences

- One threshold table works across weather, health, security and access.
- A reader of the briefing sees the source's own headline beside the level the app gave it, so a bad mapping is visible.
- Mapping tables are a place for error. A wrong row shifts every finding from that source. They need review by someone who knows the source.
- CAP's vocabulary is coarse. Five severity levels lose detail a specialist scale carries. The source link keeps that detail one step away.

## Decided against

- **A numeric risk score.** A number invites arithmetic across unlike things, and hides which source drove it. Revisit only for ranking findings within one verdict.
- **Keeping each source's own scale and writing thresholds per source.** Policy would grow with the registry, and a new source would need new rules.
- **Letting the model normalise everything.** Structured fields would pass through a step that can misread them or be misled by them.
- **Our own vocabulary.** CAP exists, is public and is already what many sources emit.

## Open questions

- Sources whose scale has no fair CAP equivalent, such as avalanche danger ratings. A second, source-specific field may be needed beside the CAP level.
- How to hold a finding that changes while a briefing is being built.

## References

- OASIS Common Alerting Protocol, version 1.2
- [0017](0017-plan-model-and-assessment-envelope.md), [0020](0020-briefing-contract.md), [0021](0021-source-registry.md), [0022](0022-source-access-cache-and-evidence.md), [0023](0023-fetched-text-is-untrusted-data.md), [0030](0030-verdict-thresholds.md)
