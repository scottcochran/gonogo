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

`values.yaml` is what Kafka is in every cloud. `values-<cloud>.yaml` names the cloud and its disks, and nothing else. No secrets. `values-local.yaml` is laid over `values-aws.yaml` on the local cluster, which plays AWS: kind's own disks of 2 GiB, and brokers of 1 GiB with a 512 MiB heap, because Docker has a few GiB in all.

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

## Trying it locally

On the cluster of [`scripts/local-cluster.sh`](../../scripts/local-cluster.sh), in Docker, at no cost:

```sh
scripts/local-cluster.sh up      # about a minute; sets the context kind-gonogo
scripts/deploy.sh local          # the operators, then Kafka: about five minutes
scripts/secret-ping.sh local     # reads a value through External Secrets
scripts/kafka-ping.sh local      # sends one record and reads it back
scripts/local-cluster.sh down
```

First run on 2026-12-26: Kafka 4.4.0 was ready in four minutes, each broker on its own Kafka worker in its own zone, and the ping read its record back in the group `aws-ping`. The same user was refused in any other group (`GroupAuthorizationException`).

## Applying in a cloud

One cloud at a time, by hand. The cluster first: in `bootstrap/<cloud>`, apply with `kafka_nodes_per_zone = 1` ([bootstrap](../../bootstrap/README.md)), then add its context with `eval "$(tofu output -raw kubeconfig_command)"`. Then:

```sh
kubectl config use-context gonogo-<cloud>
scripts/deploy.sh <cloud>        # shows each change and asks first
scripts/secret-ping.sh <cloud>
scripts/kafka-ping.sh <cloud>
```

Then tear it down as below before the next cloud, unless the mesh of phase 3 is next.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Applied | 2026-12-27 | 2026-12-27 | 2026-12-27 |
| Nodes | 6 Ready; Kafka in us-east-2a, 2b, 2c | 6 Ready; Kafka in us-east1-b, c, d | 6 Ready; Kafka in eastus2-1, 2, 3 |
| Kafka ready | Kafka 4.4.0, one broker per zone on its Kafka node, 20 GiB gp3 each | Kafka 4.4.0, one broker per zone on its Kafka node, 20 GiB pd-balanced each | Kafka 4.4.0, one broker per zone on its Kafka node, 20 GiB Premium SSD each |
| `kafka-ping.sh` | Passed: read back in `aws-ping` | Passed: read back in `gcp-ping` | Passed: read back in `azure-ping` |
| Torn down | Yes; nothing of gonogo left but the budget | Yes; the APIs, the Workload Identity pool `gonogo-github` and the budget stay, by design | Yes; the empty resource group and the budget stay |

## Tearing down

A volume outlives the `Kafka` resource (`deleteClaim: false`), so deleting Kafka keeps its data. A cluster destroyed with its claims still bound can leave its disks behind, billed. Before `tofu destroy` in a cloud:

```sh
helm uninstall kafka --namespace kafka
kubectl delete pvc --namespace kafka --selector strimzi.io/cluster=<cloud>
kubectl get pv   # wait until no volume of gonogo-kafka is left
```

Governed by [0004](../../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md), [0005](../../docs/adr/0005-topic-classes-local-and-shared.md) and [0013](../../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md).
