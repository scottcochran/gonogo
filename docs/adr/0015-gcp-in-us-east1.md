# 0015. Run the GCP infrastructure in us-east1

- Status: Accepted
- Date: 2026-12-09

## Context

[0002](0002-follow-the-multi-cloud-structure.md) put every cloud in multi-cloud's Region: GCP in `us-east5`. multi-cloud runs Cloud Run there, which draws on a different capacity pool from GKE nodes.

On 2026-12-09 the first GKE apply in `us-east5` could not start nodes:

| Attempt | Machine type | Zones without capacity | Result |
| --- | --- | --- | --- |
| 1 | e2-medium (temporary default pool) | us-east5-a, us-east5-b | GKE failed the create after 35 minutes with `GCE_STOCKOUT` |
| 2 | n2-standard-2 | us-east5-a, us-east5-b, us-east5-c | Every zone returned `ZONE_RESOURCE_POOL_EXHAUSTED` within two minutes |

Quota was not the cause: the project had 32 vCPUs in all regions and 200 N2 vCPUs in `us-east5`. A stockout is Google's capacity, not ours, and it cannot be fixed from the project. A cluster stuck in creation cannot be deleted until GKE gives up, which costs 35 minutes each time.

Nothing else ties the cluster to `us-east5`. Claude on Vertex AI is reached through the `global` endpoint ([0011](0011-model-access-claude-per-cloud.md)), which serves any region. The other two clusters are in `us-east-2` (Ohio) and `eastus2` (Virginia).

## Decision

Run everything in `bootstrap/gcp` in `us-east1` (South Carolina): the cluster, the network, Cloud NAT and its address, the state bucket and the Artifact Registry repository. Keep the same GCP project as multi-cloud.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Region | `us-east-2`, unchanged | `us-east1`, was `us-east5` | `eastus2`, unchanged |
| Claude endpoint | Bedrock in `us-east-2` | Vertex AI `global`, unchanged | Foundry in the resource's location |

This supersedes the GCP part of the "Accounts and Regions" row in 0002. The rest of 0002 stands.

## Consequences

- `us-east1` is one of Google's largest regions, with three zones and all the machine families this project uses.
- The cluster is no longer in the same region as multi-cloud's Cloud Run services. Nothing in this project calls them, so nothing crosses regions because of it.
- Moving changes the GCP egress address. No allowlist names it yet; from phase 3 on, a move would mean updating the other two clouds' Kafka allowlists ([0007](0007-cross-cloud-connectivity.md)).
- us-east1 to us-east-2 and to eastus2 are both short East Coast paths for the MirrorMaker 2 flows.
- Prices in us-east1 are at or slightly below us-east5's.
- A stockout can happen in any region. The bootstrap README records how to spot one: a node pool or cluster stuck in creation, with `ZONE_RESOURCE_POOL_EXHAUSTED` in the instance groups' errors.

## Decided against

- **Stay in us-east5 and retry later.** Stockouts often clear in hours, but two failed attempts with two machine families gave no sign of when. Revisit if us-east5 is needed to sit next to multi-cloud's resources.
- **us-east4 (Virginia).** Closest to Azure's eastus2. A smaller region than us-east1; a reasonable second choice if us-east1 runs short.
- **us-central1 (Iowa).** Google's largest region, but further from the other two clouds.
- **A zonal cluster in the zone that had capacity.** Breaks the three-zone rule for Kafka ([0003](0003-run-on-managed-kubernetes-in-each-cloud.md)), and a single zone can run out as well.

## Open questions

- Whether to go back to E2 machine types in us-east1, which cost less than N2. The change to N2 was made for us-east5's shortage.

## References

- [0002](0002-follow-the-multi-cloud-structure.md), [0003](0003-run-on-managed-kubernetes-in-each-cloud.md), [0007](0007-cross-cloud-connectivity.md), [0011](0011-model-access-claude-per-cloud.md)
- Google Cloud documentation: troubleshooting resource availability errors (`ZONE_RESOURCE_POOL_EXHAUSTED`)
