# platform/kafka

Helm chart for the Kafka platform in one cluster. Built in phase 2; MirrorMaker 2 and the external listener join in phase 3. It is installed after the Strimzi operator, into namespace `kafka`, one cloud at a time.

| Resource | What it is | From |
| --- | --- | --- |
| `StorageClass` `gonogo-kafka` | The disks of Kafka's volumes. A volume is made in its broker's zone when the broker is placed, and can be grown in place | [0004](../../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md) |
| `Kafka` | Named after the cloud (`aws`, `gcp`, `azure`). KRaft. One listener, `tls` on 9093, internal, with client certificates. `simple` ACLs. Replication factor 3, `min.insync.replicas` 2, no topics made by clients | [0004](../../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md) |
| `KafkaNodePool` `nodes` | 3 nodes, each controller and broker, one per zone on the `kafka` node pool, 20 GiB each | [0004](../../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md) |
| `KafkaTopic` | One for each file in [`topics/`](../../topics/README.md) | [0005](../../docs/adr/0005-topic-classes-local-and-shared.md) |
| `KafkaUser` `ping` | The test client: writes and reads `shared.test.ping.v1`, in the group `<cloud>-ping` | [0006](../../docs/adr/0006-three-way-active-active-mm2-mesh.md) |
| `Kafka` external listener, `KafkaUser mm2-<target>`, `KafkaMirrorMaker2` | Phase 3 | [0006](../../docs/adr/0006-three-way-active-active-mm2-mesh.md), [0007](../../docs/adr/0007-cross-cloud-connectivity.md) |

## Values

`values.yaml` is what Kafka is in every cloud. `values-<cloud>.yaml` names the cloud and its disks, and nothing else. No secrets.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| `cluster` | `aws` | `gcp` | `azure` |
| Disk | gp3, encrypted | pd-balanced | Premium SSD (`Premium_LRS`) |
| Provisioner | `ebs.csi.aws.com`, installed by `bootstrap/aws` | `pd.csi.storage.gke.io` | `disk.csi.azure.com` |

The disks are the ones ADR 0004 names. The chart makes its own class for them, under one name in every cloud, because EKS makes no gp3 class and GKE names its pd-balanced class `standard-rwo`. The Kafka version in `values.yaml` must equal the `kafka` pin in [`../versions.yaml`](../versions.yaml); `scripts/check.sh` fails when it does not.

## Where the brokers run

The `kafka` node pool has one node per zone, labelled `gonogo/pool=kafka` and tainted `dedicated=kafka:NoSchedule` ([bootstrap](../../bootstrap/README.md)). Each broker tolerates the taint, needs that label, never shares a machine with another broker, and the three spread over the zones. Strimzi's rack awareness puts each partition's copies in different zones. The entity operator, which makes topics and users, needs no Kafka node and runs on the untainted pools.

Each broker asks for 500m of CPU and 4 GiB of memory, with a 2 GiB heap, on nodes of 2 vCPUs and 8 GiB.

## Topics

`topics/` in this chart is a link to the repository's [`topics/`](../../topics/README.md), because Helm reads only files inside a chart. Each spec becomes a `KafkaTopic` with its partitions, its retention in milliseconds and its cleanup policy. `scripts/check.sh` fails when the chart makes a different number of topics than `topics/` holds.

## Tearing down

A volume outlives the `Kafka` resource (`deleteClaim: false`), so deleting Kafka keeps its data. A cluster destroyed with its claims still bound can leave its disks behind, billed. Before `tofu destroy` in a cloud:

```sh
helm uninstall kafka --namespace kafka
kubectl delete pvc --namespace kafka --selector strimzi.io/cluster=<cloud>
kubectl get pv   # wait until no volume of gonogo-kafka is left
```

Governed by [0004](../../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md), [0005](../../docs/adr/0005-topic-classes-local-and-shared.md) and [0013](../../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md).
