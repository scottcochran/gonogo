# 0031. Emergency planning policy

- Status: Accepted
- Date: 2026-12-10

## Context

A verdict answers "should we go". It does not answer "what do we do if it goes wrong". For the activities this app serves ([0016](0016-the-application-plan-risk-briefings.md)), the second answer is often the more useful one, and it is the one people skip.

The envelope ([0017](0017-plan-model-and-assessment-envelope.md)) already holds most of what an emergency plan needs: alternate ways out, and the hazards that lie just off the plan.

There is a second, separate case. Sometimes a request is not about a plan at all. Someone writes that they are trapped, hurt or in danger now. An app that answers that by spending a minute consulting sources has failed.

The requirement puts emergency planning in policy.

## Decision

**Part one: every briefing carries an emergency plan.** Policy lists, per profile, what it must contain ([0026](0026-policy-engine-opa-sidecar.md)).

| Element | Built from |
| --- | --- |
| Primary and alternate egress | Routes ([0024](0024-geocoding-and-routes-on-open-data.md)). The alternate must not depend on the stretch most likely to close. Code marks whether it does; policy checks the mark |
| Nearest hospital, shelter and staffed station | Registry sources ([0021](0021-source-registry.md)), each with its source and date |
| Emergency numbers | A table in the policy bundle, by country, with a default entry for a place that is not known |
| Turn-back triggers | The conditions on the verdict ([0030](0030-verdict-thresholds.md)): each margin or baseline finding, stated as "if this, leave by that route" |
| Communications | Known gaps in coverage where a source reports them; otherwise a plain statement that coverage is unknown |
| Check-in times | From the plan's window and the profile |

**A missing required element blocks a positive verdict.** If no alternate egress can be found, or no hospital within the profile's distance, the verdict cannot be `proceed`. It is `insufficient-information`, or `do-not-proceed` where every egress is lost.

**The elements are checked before the verdict, and the triggers are written after it.** The emergency decision ([0026](0026-policy-engine-opa-sidecar.md)) checks what does not depend on the verdict: egress, facilities, numbers, communications and check-in times. The verdict reads that result ([0030](0030-verdict-thresholds.md)). Code then writes one turn-back trigger for each condition on the verdict, and release checks that every condition has one ([0028](0028-prompts-and-guardrails-as-policy.md)).

**Code reports each egress route as open or lost.** A route is lost when a closure lies on it with no way round. The emergency decision reports whether every route is lost. That is what makes the verdict `do-not-proceed`.

**The plan is delivered whatever the verdict.** A negative or insufficient briefing still carries the emergency plan, every finding, and the conditions with their turn-back triggers ([0030](0030-verdict-thresholds.md)). People go anyway.

**Fixed text comes from policy.** Emergency numbers and instructions are templates in the bundle ([0027](0027-policy-bundle-as-a-second-image.md)). The model does not write them and cannot change them.

**Part two: an emergency in progress short-circuits the graph.**

| Step | Rule |
| --- | --- |
| Detect | Request admission ([0026](0026-policy-engine-opa-sidecar.md)) receives signals: fixed phrases matched by code, and a classifier label ([0028](0028-prompts-and-guardrails-as-policy.md)). Policy sets how little it takes. The bar is low. A model's suggestion alone does not start it |
| Respond first | The first thing returned is fixed text: contact the emergency services now, with the number for the place if it is known. It is sent before any source is asked |
| No verdict | The run does not produce a `proceed` or `do-not-proceed`. A verdict about a plan is the wrong answer to a person in danger |
| Then help | Official instructions and links for the area follow, if sources answer |
| Return the context | The response records why this path was taken (the matched phrase or the classifier's label), the place as understood, the sources asked and how each answered, and every finding for the area. It is stored as a briefing with no verdict ([0020](0020-briefing-contract.md)). The context follows the fixed text and never delays it |

**The fixed emergency text is also in the web app itself** ([0032](0032-web-app-served-by-the-api.md)), so it shows when the service does not answer or the quota is spent ([0034](0034-anonymous-sessions-quotas-and-abuse-controls.md)).

## Consequences

- Every briefing is useful on a bad day, not only as a yes or no.
- The emergency path is fast and does not depend on a model writing well under pressure.
- False alarms will happen: a request that mentions an emergency without being one gets the emergency text first. That is a mild cost. The user can continue to a normal briefing.
- Facility data goes stale. A hospital that closed last year is a real hazard in an emergency plan. Each entry shows its source and date, and the sources are held to a maximum age ([0029](0029-source-requirements-policy.md)).

## Decided against

- **An emergency plan only on request.** The people who most need one do not ask.
- **Letting the model write emergency instructions.** The one place where an invented phone number or a confident wrong turn does the most harm.
- **Handling an emergency in progress as an ordinary run.** Too slow, and it ends in a verdict nobody asked for.
- **Contacting emergency services on the user's behalf.** The app does not know who or where the user is, and a planning aid must not place calls. Revisit never.

## Open questions

- Facility sources by country. Official lists of hospitals and shelters vary widely; OpenStreetMap is a fallback, shown as unofficial.
- Emergency numbers where they differ within a country or by service.
- The wording of the default emergency text, for a place that is not known. A person reviews it before the app is opened to the public.

## References

- [0017](0017-plan-model-and-assessment-envelope.md), [0021](0021-source-registry.md), [0024](0024-geocoding-and-routes-on-open-data.md), [0026](0026-policy-engine-opa-sidecar.md), [0028](0028-prompts-and-guardrails-as-policy.md), [0030](0030-verdict-thresholds.md)
