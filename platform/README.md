# platform

What runs inside every cluster below the application.

- `versions.yaml` (to come): pinned chart versions for Strimzi, CloudNativePG, External Secrets and the AWS Load Balancer Controller, the same in all three clouds.
- [`kafka/`](kafka/README.md): the Kafka chart.

Governed by [0004](../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md) and [0013](../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md).
