# 0060. No heartbeat flows in the mesh

- Status: Accepted
- Date: 2027-01-01

## Context

[0006](0006-three-way-active-active-mm2-mesh.md) names three MirrorMaker 2 connectors, one of them the heartbeat connector, which writes to a `heartbeats` topic that every flow copies whatever the filter. 0006 keeps heartbeats to show that a flow is alive and which path it took. [0007](0007-cross-cloud-connectivity.md) gives each remote MirrorMaker 2 read access to the heartbeat topics for that reason.

0006 says its Strimzi field names follow the Strimzi version pinned in phase 2. That version is 1.4.0. Its `KafkaMirrorMaker2` resource, at API version `v1`, has a source connector and a checkpoint connector in each mirror, and no heartbeat connector.

## Decision

The mesh runs no heartbeat connector, and no `heartbeats` topic is made in any cluster.

- Each mirror has the source and checkpoint connectors, with 0006's settings. `heartbeats.topic.replication.factor` is not set.
- Each `mm2-<target>` user has 0007's grants less the two heartbeat rows.
- A flow is shown to be alive by the mesh ping (`scripts/kafka-ping.sh`, phase 3), which sends a record in each cloud and looks for its copy in the other two, and by MirrorMaker 2's own metrics of lag and record age ([0014](0014-observability-baseline.md)).
- Between pings, phase 6 watches each flow with scheduled test messages: in each cloud, a job sends a timestamped record to `shared.test.ping.v1` every few minutes, and a checker reads the two incoming copies and reports the age of the newest from each other cloud, with an alert when it grows too old. Each cloud watches the flows into itself, as 0006 intends, and the test messages stay inside `shared.*`, so they take one hop.

## Consequences

- One connector fewer per mirror, and no topic that crosses the mesh in spite of the filter. Every topic that crosses it now matches `shared\..*`.
- Nothing shows the path of a flow over two hops, because none exists: the filter stops every second hop.
- Until phase 6, a flow with no shared traffic shows nothing between pings. The lag metrics still show a connector that has stopped.
- Diagram A2, dated 2026-12-09, still draws the heartbeat connector. It is a record of the design on that day and is not redrawn.

## Decided against

- **Running the heartbeat connector as a separate `KafkaConnector`.** Strimzi's `KafkaConnector` resource needs a `KafkaConnect` cluster, so this means a fourth deployment in each cloud, to show what the ping and the metrics already show.

## References

- Strimzi 1.4.0, the `KafkaMirrorMaker2` custom resource definition in its chart (`048-Crd-kafkamirrormaker2.yaml`)
- [0006](0006-three-way-active-active-mm2-mesh.md), [0007](0007-cross-cloud-connectivity.md), [0014](0014-observability-baseline.md)
