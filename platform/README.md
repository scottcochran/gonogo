# platform

What runs inside every cluster below the application.

- [`versions.yaml`](versions.yaml): every upstream pin, the same in all three clouds. Now: OPA and Regal ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)); Helm and kubeconform, which check and apply the charts; Strimzi 1.4.0 and the Kafka 4.4.0 it runs ([0004](../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md)); External Secrets 3.0.0 ([0012](../docs/adr/0012-identity-and-secrets.md)) and the AWS Load Balancer Controller 3.8.0, for the mesh; and the Kubernetes version the charts are checked against. Each with the checksums of its release files. To come: CloudNativePG.
- [`operators/`](operators/README.md): values for the upstream operators' charts, External Secrets in every cluster and the AWS Load Balancer Controller in AWS.
- [`secret-store/`](secret-store): the one `ClusterSecretStore` in each cluster, pointing at the cloud's own store with External Secrets' own identity, or a fake one on the local cluster ([0012](../docs/adr/0012-identity-and-secrets.md)).
- [`kafka/`](kafka/README.md): the Kafka chart: the cluster, its nodes and disks, the topics from `topics/` and the test client's user. Built in phase 2; the mesh joins in phase 3.

Governed by [0004](../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md), [0012](../docs/adr/0012-identity-and-secrets.md), [0013](../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md) and, for the policy tools, [0026](../docs/adr/0026-policy-engine-opa-sidecar.md).
