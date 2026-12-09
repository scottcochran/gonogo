# schema

JSON Schemas (draft 2020-12) for the specs in this repository. Nothing here yet.

- `topic.schema.json`: one topic spec in `topics/`. The `name` pattern enforces the topic classes: `^(local|shared)\.[a-z0-9-]+\.[a-z0-9-]+\.v[0-9]+$` ([0005](../docs/adr/0005-topic-classes-local-and-shared.md)).

Event schemas live with the app, in `app/schemas/events/` ([0008](../docs/adr/0008-event-envelope-cloudevents-json.md)).
