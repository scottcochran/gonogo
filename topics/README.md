# topics

One file per Kafka topic, provider-neutral, validated against [`../schema/topic.schema.json`](../schema/README.md) and rendered into a `KafkaTopic` in every cluster. Nothing here yet.

```yaml
# yaml-language-server: $schema=../schema/topic.schema.json
name: shared.agent.run-events.v1
partitions: 6
retention: 7d
cleanup: delete
key: thread_id
description: Lifecycle events of every agent run, from every cloud.
```

Names are `<class>.<domain>.<entity>.v<N>`. `local.*` topics stay in their cloud; `shared.*` topics are copied to the other two. Remote copies (`aws.shared.*` and so on) are created by MirrorMaker 2 and are not listed here.

Governed by [0005](../docs/adr/0005-topic-classes-local-and-shared.md). Pattern: `../multi-cloud/workloads/`.
