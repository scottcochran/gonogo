# 0007. Cross-cloud connectivity: public TLS listeners, mTLS and allowlists

- Status: Accepted; load balancer addresses superseded by 0058, heartbeat grants by 0060
- Date: 2026-12-09

## Context

The MM2 in each cloud must reach the Kafka brokers of the two other clouds ([0006](0006-three-way-active-active-mm2-mesh.md)). Nothing else crosses clouds: the app talks only to its local cluster. multi-cloud has no cross-cloud networking to reuse.

A Kafka client first contacts a bootstrap address, then connects directly to the broker that leads each partition. So every broker, not only the bootstrap address, must be reachable from the other clouds, under an address that matches its TLS certificate.

The two realistic options are private connectivity (site-to-site VPN between the three networks) or public endpoints that are locked down.

## Decision

**Public TLS listener on each cluster, open only to the other clouds' egress addresses, with mutual TLS.**

**Listener.** A second listener on each `Kafka` resource:

```yaml
- name: external
  port: 9094
  type: loadbalancer
  tls: true
  authentication:
    type: tls
  configuration:
    loadBalancerSourceRanges:   # the other two clouds' egress IPs, /32 each
      - <gcp egress ip>/32
      - <azure egress ip>/32
```

Strimzi creates one load balancer for bootstrap and one per broker, and adds each address to the broker certificates.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Load balancer | NLB through the AWS Load Balancer Controller; source ranges become security group rules | Passthrough Network Load Balancer; source ranges become firewall rules | Standard Load Balancer; source ranges become NSG rules |
| Address | DNS name assigned by AWS | Reserved regional static IP per service | Static public IP per service |

**Fixed egress addresses.** The allowlists only work if each cloud's outbound address never changes. All outbound traffic from the cluster leaves through one static address per cloud, created in `bootstrap/<cloud>` and exported as an output:

| AWS | GCP | Azure |
| --- | --- | --- |
| NAT gateway with an Elastic IP; nodes in private subnets | Cloud NAT with a reserved address; private nodes | NAT Gateway with a static public IP |

This departs from multi-cloud's AWS network, which uses public subnets and no NAT to save about $32 a month. A NAT gateway is the only way to give EKS nodes one stable outbound address. Each cloud's per-cloud values file lists the other two clouds' egress addresses; they are copied from the bootstrap outputs.

**Authentication.** Mutual TLS. The source cluster decides who may read.

- On each source cluster, the User Operator manages one `KafkaUser` per remote MM2: `mm2-<target>`, for example `mm2-gcp` on the AWS cluster. Its client certificate is signed by the source cluster's clients CA.
- Its ACLs are read-only:

  | Resource | Pattern | Operations |
  | --- | --- | --- |
  | Topic | prefix `shared.` | Read, Describe, DescribeConfigs |
  | Topic | literal `heartbeats` and prefix `aws.heartbeats`, `gcp.heartbeats`, `azure.heartbeats` | Read, Describe |
  | Group | prefix `<source alias>.`, for example `aws.` | Describe (the checkpoint connector reads group offsets) |
  | Cluster | | Describe |

  The source connector assigns partitions itself and keeps its position in the target's Connect offsets topic, so it needs no consumer group on the source.

- MM2 needs no write access to the source cluster, because its offset-sync topic is on the target (`offset-syncs.topic.location=target`, see 0006).
- The local MM2 connects to its own cluster's internal TLS listener as a local `KafkaUser` with write access to the copy topics and its Connect topics.

**Trust.** Each cluster keeps its own Strimzi-managed cluster CA and clients CA. For each flow, the target cloud needs two things from the source cloud:

1. the source **cluster CA certificate**, to trust the brokers;
2. the `mm2-<target>` **user certificate and key**, to authenticate.

`scripts/sync-mm2-certs.sh <source> <target>` reads both from the source cluster's Kubernetes secrets and writes them to the target cloud's secret store (Parameter Store, Secret Manager, Key Vault). External Secrets ([0012](0012-identity-and-secrets.md)) turns them into Kubernetes secrets that the target's `KafkaMirrorMaker2` mounts. No key material is committed or written to OpenTofu state.

**Rotation.** Strimzi renews cluster CA, clients CA and user certificates before they expire (365 days by default for the CAs). After any renewal on a source cluster, run the sync script again for the two flows out of it. The runbook (phase 3) lists the steps and how to check them. Keep Strimzi's default `certificateExpirationPolicy: renew-certificate`. A renewed CA certificate keeps the same key, so targets that still trust the previous certificate keep working until it expires. Replacing a CA key (`replace-key`, or a forced replacement) breaks the flows out of that cluster until the sync script runs.

## Consequences

- No VPN gateways, no CIDR planning across clouds, no BGP.
- The brokers are on the internet. The defences are the IP allowlist, mTLS, read-only ACLs and TLS on every connection. A leaked user certificate is still useless from any other address.
- Load balancers cost money: four per cluster (bootstrap plus three brokers), twelve in all. The AWS NLBs, at about $16 a month each plus traffic, are the largest part. GCP and Azure charge per forwarding rule or rule hour.
- A fourth broker adds a load balancer and changes nothing else.
- Certificate rotation is a manual step every year. Forgetting it stops the flows out of that cluster. MM2 metrics and an alert on certificate expiry cover this ([0014](0014-observability-baseline.md)).
- The egress addresses are now part of the configuration. Recreating a NAT gateway without its reserved address breaks the mesh until the values are updated.

## Decided against

- **Site-to-site IPsec VPN mesh** (AWS Site-to-Site VPN, GCP HA VPN, Azure VPN Gateway) with internal listeners only. The brokers would not be on the internet, but it needs non-overlapping address ranges in all three clouds, BGP, three gateway types and six tunnel pairs. The Azure VPN Gateway alone costs about $140 a month. Revisit if the brokers must not have public addresses, or if mirrored traffic grows enough that the per-load-balancer cost exceeds the gateways.
- **A shared Kafka listener with SNI routing through an ingress controller** (Strimzi `type: ingress` or `type: route`). One load balancer instead of four, but it needs an ingress controller with TLS passthrough in every cloud and DNS names for every broker. Revisit to cut load balancer cost.
- **SCRAM-SHA-512 instead of mTLS.** Simpler to copy (a password instead of a key pair), but still needs the CA certificate copied for TLS, and passwords are easier to leak and harder to scope. mTLS also matches how the app authenticates in-cluster.
- **Allowlisting the remote node addresses.** Node addresses change on every scale or upgrade. NAT addresses do not.

## Open questions

- A shared, offline root CA that signs all three clusters' CAs (Strimzi supports custom CAs). Trust would then be configured once instead of per flow, but CA renewal becomes our job.
- Custom DNS names for the bootstrap addresses, so a load balancer can be replaced without updating the other clouds' values.

## References

- Strimzi documentation, "Configuring listeners to connect to Kafka" (`loadbalancer` type) and "Managing TLS certificates"
- [0004](0004-kafka-per-cloud-with-strimzi-kraft.md), [0006](0006-three-way-active-active-mm2-mesh.md), [0012](0012-identity-and-secrets.md)
