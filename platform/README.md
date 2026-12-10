# platform

What runs inside every cluster below the application.

- [`versions.yaml`](versions.yaml): every upstream pin, the same in all three clouds. Now: OPA and Regal, with the checksums of their release files ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). To come: chart versions for Strimzi, CloudNativePG, External Secrets and the AWS Load Balancer Controller.
- [`kafka/`](kafka/README.md): the Kafka chart.

Governed by [0004](../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md), [0013](../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md) and, for the policy tools, [0026](../docs/adr/0026-policy-engine-opa-sidecar.md).
