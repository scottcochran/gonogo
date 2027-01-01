# 0058. Kafka's load balancer addresses are assigned by each cloud

- Status: Accepted
- Date: 2027-01-01

## Context

Each cluster's external listener gets one load balancer for bootstrap and one per broker ([0007](0007-cross-cloud-connectivity.md)): four per cloud, twelve in all. 0007 gives each a fixed address: a reserved regional IP in GCP and a static public IP in Azure, and the DNS name AWS assigns.

A fixed address is worth having when a load balancer is deleted and made again while the other clouds keep running, since their MirrorMaker 2 configuration names it. In this project every session builds the clusters from nothing and tears them down after ([platform/kafka](../../platform/kafka/README.md#applying-in-a-cloud)). A reserved address made in that session is as new as an assigned one.

## Decision

Each cloud assigns the addresses of Kafka's load balancers when Kafka is deployed. None is reserved in OpenTofu.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Address | DNS name assigned by AWS, as 0007 says | Regional IP assigned by GCP | Public IP assigned by Azure |

`scripts/render-values.sh` reads each cloud's bootstrap address once its Kafka is up, and writes it into the other two clouds' values. MirrorMaker 2 is deployed after. Strimzi puts each broker's address in that broker's certificate itself, whatever the address is.

The allowlists are unchanged: they name the other clouds' egress addresses, which are fixed ([0007](0007-cross-cloud-connectivity.md)).

## Consequences

- No reserved address to make, pay for or release, and nothing in OpenTofu for the load balancers.
- The order of a session is fixed: Kafka in all three clouds, then the values, then MirrorMaker 2.
- A load balancer that is made again gets a new address. The flows into it stop until `render-values.sh` runs and MirrorMaker 2 is deployed again in the other two clouds. Deleting the `Kafka` resource, or changing its external listener, does that.

## Decided against

- **Reserved addresses, as 0007 says.** Twelve more resources, a little more cost, and no gain while every session rebuilds. Revisit when a cluster is kept running while the others are rebuilt.

## References

- [0006](0006-three-way-active-active-mm2-mesh.md), [0007](0007-cross-cloud-connectivity.md), [0013](0013-delivery-one-image-one-chart-manual-helm.md)
