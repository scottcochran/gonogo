# schema

JSON Schemas (draft 2020-12) for the specs in this repository. Nothing here yet.

- `topic.schema.json`: one topic spec in `topics/`. The `name` pattern enforces the topic classes: `^(local|shared)\.[a-z0-9-]+\.[a-z0-9-]+\.v[0-9]+$` ([0005](../docs/adr/0005-topic-classes-local-and-shared.md)).

- `source.schema.json`: one source spec in `sources/`, with its tier, coverage, licence and level mapping ([0021](../docs/adr/0021-source-registry.md)).

Event schemas live with the app, in `app/schemas/events/` ([0008](../docs/adr/0008-event-envelope-cloudevents-json.md)). So do the plan, finding, briefing and suggested-label schemas, which exist: see [app/schemas](../app/schemas/README.md) ([0017](../docs/adr/0017-plan-model-and-assessment-envelope.md), [0019](../docs/adr/0019-findings-in-cap-vocabulary.md), [0020](../docs/adr/0020-briefing-contract.md)). Schemas for policy inputs and outputs live with the policy, in `policy/schemas/` ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)).
