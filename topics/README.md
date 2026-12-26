# topics

One file per Kafka topic, provider-neutral, validated against [`../schema/topic.schema.json`](../schema/README.md) and rendered into a `KafkaTopic` in every cluster by the [Kafka chart](../platform/kafka/README.md). Each file is named after its topic.

| Topic | Partitions | Retention | Carries |
| --- | --- | --- | --- |
| [`shared.test.ping.v1`](shared.test.ping.v1.yaml) | 3 | 1 day | One record per test run, from the cloud that sent it. The test of phases 2 and 3 |

The shape of a file:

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
