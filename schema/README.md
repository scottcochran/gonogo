# schema

JSON Schemas (draft 2020-12) for the specs in this repository. `source.schema.json` exists; `topic.schema.json` is planned.

- `topic.schema.json`: one topic spec in `topics/`. The `name` pattern enforces the topic classes: `^(local|shared)\.[a-z0-9-]+\.[a-z0-9-]+\.v[0-9]+$` ([0005](../docs/adr/0005-topic-classes-local-and-shared.md)).

- `source.schema.json`: one source spec in [`sources/`](../sources/README.md) ([0021](../docs/adr/0021-source-registry.md)). Now: the id, the name and link, the owner, the tier, the domains, the facilities, the coverage, the maximum age, whether the source is link-only and why, the reading of its licence, how it is asked and the rate limit its owner states. A source that is asked must declare its coverage and have a licence that was read and allows storing. `access` and `limits` come together, and a link-only source has neither. The parameters of a request and the level mapping join in the changes that first use them. Its lists of names must equal the policy vocabulary's, and [`scripts/build-registry.py`](../scripts/build-registry.py) fails when one does not.

Event schemas live with the app, in `app/schemas/events/` ([0008](../docs/adr/0008-event-envelope-cloudevents-json.md)). So do the plan, finding, briefing and suggested-label schemas, which exist: see [app/schemas](../app/schemas/README.md) ([0017](../docs/adr/0017-plan-model-and-assessment-envelope.md), [0019](../docs/adr/0019-findings-in-cap-vocabulary.md), [0020](../docs/adr/0020-briefing-contract.md)). Schemas for policy inputs and outputs live with the policy, in `policy/schemas/` ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)).
