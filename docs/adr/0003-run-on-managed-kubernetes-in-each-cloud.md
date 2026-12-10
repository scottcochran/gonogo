# 0003. Run on managed Kubernetes in each cloud

- Status: Accepted. The node pool list is extended by [0035](0035-speech-whisper-and-kokoro-in-each-cluster.md).
- Date: 2026-12-09

## Context

multi-cloud decided against Kubernetes:

> Runtime: Managed container platforms. Kubernetes on all three (EKS, GKE, AKS) is more uniform but means paying for and operating three control planes. Revisit only if the managed platforms stop being enough.

For this project the managed platforms are not enough:

- **Kafka.** A Kafka cluster in each cloud, run the same way in each, needs an operator. Strimzi ([0004](0004-kafka-per-cloud-with-strimzi-kraft.md)) runs on Kubernetes. The managed Kafka services differ too much between clouds (see 0004).
- **MirrorMaker 2.** MM2 is a long-running Kafka Connect cluster. Strimzi manages it as one resource, `KafkaMirrorMaker2`.
- **Agent workers.** Workers are long-lived Kafka consumers. Scale-to-zero platforms stop idle containers and rebalance consumer groups each time they wake. Cloud Run and Container Apps can be configured to stay up, but at that point they cost as much as a node and give less control.
- **Uniformity.** With Kubernetes in every cloud, one Helm chart deploys the app everywhere ([0013](0013-delivery-one-image-one-chart-manual-helm.md)). Only storage classes, load balancer annotations and identity annotations differ.

## Decision

Run one managed Kubernetes cluster per cloud. Kafka, MM2 and the agent application share it.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Service | EKS | GKE Standard, regional | AKS |
| Node groups | Managed node groups | Node pools | Node pools |
| Network | VPC with private subnets for nodes and a NAT gateway with an Elastic IP | VPC-native cluster, private nodes, Cloud NAT with a reserved address | VNet, NAT Gateway with a static public IP (`outboundType = userAssignedNATGateway`) |
| Load balancers | AWS Load Balancer Controller, NLB | Built-in, passthrough Network Load Balancer | Built-in, Standard Load Balancer |
| Default storage class | `gp3` (EBS CSI driver) | `pd-balanced` | `managed-csi-premium` |

Three node pools in each cluster:

| Pool | Runs | Taint |
| --- | --- | --- |
| `system` | Cluster add-ons, operators | Provider default |
| `kafka` | Kafka brokers and controllers, one node per zone | `dedicated=kafka:NoSchedule` |
| `apps` | Agent api and workers, MM2, Postgres | None |

Each cluster spans three zones. The `kafka` pool has one node in each zone, so Kafka rack awareness maps to zones.

This decision supersedes multi-cloud's runtime decision for this project only. multi-cloud itself is unchanged.

## Consequences

- One deployment model for everything inside the clusters. The app chart differs per cloud only in a values file.
- Three control planes to pay for. EKS charges about $73 a month per cluster. GKE charges the same fee, but the free tier covers one zonal or Autopilot cluster per billing account; a regional Standard cluster is not covered. AKS Free tier has no control plane fee and no uptime SLA. Nodes, disks, NAT and load balancers cost on top of that. A sandbox needs to be torn down between sessions; PLAN.md records the expected cost.
- Cluster upgrades become our work: three version schedules to follow.
- Kubernetes access becomes part of the human sign-in: each cloud's CLI writes a kube context.

## Decided against

- **multi-cloud's serverless platforms for the app, Kubernetes only for Kafka.** Two deployment models, and the app would need network access into the cluster to reach Kafka. It saves little, because the cluster runs anyway.
- **GKE Autopilot.** It restricts node-level settings, prices per pod request (a poor fit for brokers that should fill a node), and makes dedicated node pools for Kafka awkward. Revisit if the sandbox stays small and cost dominates.
- **Self-managed Kubernetes or VMs.** More work than the managed control planes for no benefit here.
- **One cluster for all three clouds (multi-cloud Kubernetes federation).** Defeats the point of an independent cluster per cloud.

## Open questions

- Node sizes and counts per pool, fixed in phase 1 with the cost estimate.
- Whether Karpenter (EKS) and node auto-provisioning (GKE) are worth enabling for the `apps` pool.

## References

- `../multi-cloud/PLAN.md`, section "Design decisions", row "Runtime"
- [0004](0004-kafka-per-cloud-with-strimzi-kraft.md), [0007](0007-cross-cloud-connectivity.md), [0013](0013-delivery-one-image-one-chart-manual-helm.md)
