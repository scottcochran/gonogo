# platform/kafka

Helm chart for the Kafka platform in one cluster. Built in phase 2; the mesh, with the external listener and MirrorMaker 2, joins in phase 3. It is installed after the Strimzi operator, into namespace `kafka`, one cloud at a time.

| Resource | What it is | From |
| --- | --- | --- |
| `StorageClass` `gonogo-kafka` | The disks of Kafka's volumes. A volume is made in its broker's zone when the broker is placed, and can be grown in place | [0004](../../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md) |
| `Kafka` | Named after the cloud (`aws`, `gcp`, `azure`). KRaft. One listener, `tls` on 9093, internal, with client certificates. `simple` ACLs. Replication factor 3, `min.insync.replicas` 2, no topics made by clients | [0004](../../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md) |
| `KafkaNodePool` `nodes` | 3 nodes, each controller and broker, one per zone on the `kafka` node pool, 20 GiB each | [0004](../../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md) |
| `KafkaTopic` | One for each file in [`topics/`](../../topics/README.md) | [0005](../../docs/adr/0005-topic-classes-local-and-shared.md) |
| `KafkaUser` `ping` | The test client: writes and reads `shared.test.ping.v1`, in the group `<cloud>-ping` | [0006](../../docs/adr/0006-three-way-active-active-mm2-mesh.md) |
| `Kafka` listener `external` | With the mesh. Port 9094, TLS with client certificates. A load balancer for bootstrap and one per broker, reachable only from the other two clouds' egress addresses | [0007](../../docs/adr/0007-cross-cloud-connectivity.md), [0058](../../docs/adr/0058-kafka-load-balancer-addresses-are-assigned.md) |
| `KafkaUser` `mm2-<target>` | With the mesh, one for each other cloud's MirrorMaker 2: reads `shared.*` and their configs, and describes the groups `<this cloud>.*`. Nothing else | [0007](../../docs/adr/0007-cross-cloud-connectivity.md), [0060](../../docs/adr/0060-no-heartbeat-connector.md) |
| `KafkaUser` `mm2` | With the mesh: this cloud's MirrorMaker 2, over the internal listener. Writes the copies `<alias>.shared.*`, its checkpoints and offset syncs, the translated offsets of the groups `<alias>.*`, and Kafka Connect's `mm2-connect*` | [0006](../../docs/adr/0006-three-way-active-active-mm2-mesh.md) |
| `ExternalSecret` `mm2-from-<source>` | For each other cloud whose bootstrap is known: its cluster CA and the certificate of its user `mm2-<this cloud>`, from this cloud's store | [0007](../../docs/adr/0007-cross-cloud-connectivity.md), [0012](../../docs/adr/0012-identity-and-secrets.md) |
| `KafkaMirrorMaker2` `mm2` | For the same clouds: one mirror from each, into this cluster, with 0006's settings. Only `shared.*` is copied, so nothing travels two hops | [0006](../../docs/adr/0006-three-way-active-active-mm2-mesh.md), [0060](../../docs/adr/0060-no-heartbeat-connector.md) |

## Values

`values.yaml` is what Kafka is in every cloud. `values-<cloud>.yaml` names the cloud, its disks and how its load balancers are named and tagged, and nothing else. No secrets. `values-local.yaml` is laid over `values-aws.yaml` on the local cluster, which plays AWS: kind's own disks of 2 GiB, and brokers of 1 GiB with a 512 MiB heap, because Docker has a few GiB in all.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| `cluster` | `aws` | `gcp` | `azure` |
| Disk | gp3, encrypted | pd-balanced | Premium SSD (`Premium_LRS`) |
| Provisioner | `ebs.csi.aws.com`, installed by `bootstrap/aws` | `pd.csi.storage.gke.io` | `disk.csi.azure.com` |

The mesh's addresses are not in these files. [`scripts/render-values.sh`](../../scripts/README.md) writes them to `values-mesh.yaml`, which is not committed, because they name the accounts and change with every rebuild. It lists all three clouds, each with its egress address and, once its Kafka is up, its external bootstrap; each cloud's chart uses the other two. `deploy.sh` lays it over a cloud's values when it exists. So a session goes in two passes ([0058](../../docs/adr/0058-kafka-load-balancer-addresses-are-assigned.md)):

1. With the egress addresses only: Kafka gets its external listener and the `mm2-<target>` users, and the load balancers get their addresses.
2. With the bootstraps too, after `scripts/sync-mm2-certs.sh`: the `ExternalSecret`s and MirrorMaker 2.

Without `values-mesh.yaml`, as on the local cluster, the chart is phase 2's: no external listener and no MirrorMaker 2. [`values-check.yaml`](values-check.yaml) is its stand-in in `scripts/check.sh`, with documentation addresses.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| External load balancers | Network load balancers from the AWS Load Balancer Controller, public, sending to the broker pods | GKE's passthrough network load balancers | Public IPs on the AKS load balancer |
| Allowlist becomes | Rules of the load balancers' security group | Firewall rules | Network security group rules |
| Names and tags | `gonogo-kafka-bootstrap`, `gonogo-kafka-<id>`, with the project's tags | Named by GKE, with no labels: GKE takes none for them | `gonogo-kafka-bootstrap`, `gonogo-kafka-<id>`, with the project's tags |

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

### The mesh, locally

Two local clusters, `local` playing AWS and `local-gcp` playing GCP, both on Docker's network `kind`. Docker needs 12 GiB for both. They have no load balancers, so the external listener is a node port, and each reaches the other's nodes, with no allowlist. Strimzi does not put node addresses in the brokers' certificates, so there MirrorMaker 2 does not check the broker's name; it still checks the CA and presents its certificate. Their store is Kubernetes secrets in the namespace `secret-store` ([platform/secret-store](../secret-store/README.md)). Everything else is as in the clouds, and the same scripts run:

```sh
scripts/local-cluster.sh up local
scripts/local-cluster.sh up local-gcp
scripts/render-values.sh --local
kubectl config use-context kind-gonogo
scripts/deploy.sh local
kubectl config use-context kind-gonogo-gcp
scripts/deploy.sh local-gcp
scripts/render-values.sh --local
scripts/sync-mm2-certs.sh --local
scripts/deploy.sh local-gcp kafka
kubectl config use-context kind-gonogo
scripts/deploy.sh local kafka
scripts/kafka-ping.sh local
kubectl config use-context kind-gonogo-gcp
scripts/kafka-ping.sh local-gcp
scripts/local-cluster.sh down local
scripts/local-cluster.sh down local-gcp
```

First run on 2027-01-01:

- Both Kafkas were ready with their external listener, `mm2` and the other's `mm2-<target>` user.
- The synced CA, certificate and key were the same, byte for byte, as Strimzi's. MirrorMaker 2 was ready in each, with two tasks per source connector.
- Each ping's record arrived in the other cluster, as `aws.shared.test.ping.v1` and `gcp.shared.test.ping.v1`, in about a minute.
- Each cluster held only the other's `shared.*` as a copy, and MirrorMaker 2's own topics. There was no `aws.gcp.*` or `gcp.aws.*`: nothing came back or took a second hop.
- Syncing again made External Secrets read the new values at once.

The checkpoint connectors had no tasks, because no group named after a cloud existed yet. Group offset sync waits for the app's consumers in phase 4.

## Applying in a cloud

One cloud at a time, by hand. The cluster first: in `bootstrap/<cloud>`, apply with `kafka_nodes_per_zone = 1` ([bootstrap](../../bootstrap/README.md)), then add its context with `eval "$(tofu output -raw kubeconfig_command)"`. Then:

```sh
kubectl config use-context gonogo-<cloud>
scripts/deploy.sh <cloud>        # shows each change and asks first
scripts/secret-ping.sh <cloud>
scripts/kafka-ping.sh <cloud>
```

Then tear it down as below before the next cloud, unless the mesh of phase 3 is next.

### The mesh, in the clouds

All three clouds at once, since every flow needs two. After `bootstrap/<cloud>` is applied in all three, and with each context added:

```sh
scripts/render-values.sh
scripts/deploy.sh <cloud>
scripts/render-values.sh
scripts/sync-mm2-certs.sh
scripts/deploy.sh <cloud> kafka
scripts/kafka-ping.sh <cloud>
```

The first `render-values.sh` writes the egress addresses; `deploy.sh <cloud>` in each cloud then makes Kafka with its external listener and the users. The second writes the bootstraps the load balancers got. `sync-mm2-certs.sh` copies the six flows' certificates, and `deploy.sh <cloud> kafka` in each cloud adds MirrorMaker 2. `kafka-ping.sh` in each cloud covers its two flows out. Switch the context to each cloud before its `deploy.sh` and `kafka-ping.sh`.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Applied | 2026-12-27 | 2026-12-27 | 2026-12-27 |
| Nodes | 6 Ready; Kafka in us-east-2a, 2b, 2c | 6 Ready; Kafka in us-east1-b, c, d | 6 Ready; Kafka in eastus2-1, 2, 3 |
| Kafka ready | Kafka 4.4.0, one broker per zone on its Kafka node, 20 GiB gp3 each | Kafka 4.4.0, one broker per zone on its Kafka node, 20 GiB pd-balanced each | Kafka 4.4.0, one broker per zone on its Kafka node, 20 GiB Premium SSD each |
| `kafka-ping.sh` | Passed: read back in `aws-ping` | Passed: read back in `gcp-ping` | Passed: read back in `azure-ping` |
| Torn down | Yes; nothing of gonogo left but the budget | Yes; the APIs, the Workload Identity pool `gonogo-github` and the budget stay, by design | Yes; the empty resource group and the budget stay |

## Tearing down

A volume outlives the `Kafka` resource (`deleteClaim: false`), so deleting Kafka keeps its data. A cluster destroyed with its claims still bound can leave its disks behind, billed. The mesh's load balancers are made by controllers in the cluster, not by OpenTofu: destroyed with the cluster, they stay, billed, and in AWS they stop the VPC from being deleted. Before `tofu destroy` in a cloud:

```sh
helm uninstall kafka --namespace kafka
kubectl get service --namespace kafka
kubectl delete pvc --namespace kafka --selector strimzi.io/cluster=<cloud>
kubectl get pv
```

Wait until `get service` lists no `LoadBalancer` and `get pv` no volume of `gonogo-kafka`. In AWS, keep the Load Balancer Controller running until then: it is what deletes the load balancers.

Governed by [0004](../../docs/adr/0004-kafka-per-cloud-with-strimzi-kraft.md), [0005](../../docs/adr/0005-topic-classes-local-and-shared.md), [0006](../../docs/adr/0006-three-way-active-active-mm2-mesh.md), [0007](../../docs/adr/0007-cross-cloud-connectivity.md), [0013](../../docs/adr/0013-delivery-one-image-one-chart-manual-helm.md), [0058](../../docs/adr/0058-kafka-load-balancer-addresses-are-assigned.md) and [0060](../../docs/adr/0060-no-heartbeat-connector.md).
