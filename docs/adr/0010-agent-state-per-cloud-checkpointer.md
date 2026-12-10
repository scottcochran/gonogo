# 0010. Agent state: a Postgres checkpointer per cloud, threads homed in one cloud

- Status: Proposed
- Date: 2026-12-09

## Context

LangGraph saves a thread's state after every step through a checkpointer. The state is what lets a run resume after a crash, wait for human input, and continue a conversation later. The read model ([0009](0009-langgraph-app-shape.md)) also needs a database.

Checkpoints could, in principle, be shared across clouds: by mirroring them through Kafka, or by one global database. Both mean the same thread can be advanced in two clouds at once, and checkpoints are not designed to merge.

multi-cloud left databases as an open decision ("one shared Postgres or one per cloud, about $40 a month for three") and expected a database to reach workloads as a secret.

## Decision

**One Postgres per cloud, in the cluster, with the CloudNativePG operator.** The app uses `langgraph-checkpoint-postgres`. The same database holds the read model and the processed event ids ([0008](0008-event-envelope-cloudevents-json.md)), in separate schemas.

| Setting | Value |
| --- | --- |
| Operator | CloudNativePG, installed from its Helm chart into namespace `cnpg-system` |
| Cluster | `Cluster` named `agents-db`, 2 instances (primary and one replica) on the `apps` node pool, in different zones |
| Storage | Each cloud's default storage class ([0003](0003-run-on-managed-kubernetes-in-each-cloud.md)), 10 GiB |
| Backups | CloudNativePG's backup to the cloud's object storage (S3, Cloud Storage, Blob Storage), with workload identity ([0012](0012-identity-and-secrets.md)) |
| Credentials | The secret CloudNativePG generates, mounted into the api and worker |

**Threads are homed in one cloud.** A thread id is `<cloud>-<uuid7>`, for example `aws-01937c...`. The thread lives in the cloud that created it, and only that cloud's workers advance it. An api that receives a request for another cloud's thread answers `409` with the home cloud's name. It does not proxy.

**Checkpoints never cross clouds.** Only events do ([0006](0006-three-way-active-active-mm2-mesh.md)). Another cloud can see what happened in a thread from its events, but cannot continue it.

## Consequences

- Each cloud is self-contained: losing the mesh or another cloud does not affect runs in progress.
- No write conflicts on thread state, because each thread has one writer.
- If a cloud is lost, its threads cannot be continued elsewhere until it returns. Their history stays visible from events.
- One more operator to run, and Postgres becomes our job, as Kafka is. The data is small and losing a sandbox's threads is acceptable; backups cover the rest.

## Decided against

- **Managed Postgres in each cloud** (RDS, Cloud SQL, Azure Database for PostgreSQL flexible server). Better durability and no operator, but three products, three private-access setups (subnets, private service access, VNet integration) and three costs. This is the alternative if the data starts to matter; the app reaches either through the same secret.
- **One global database.** A cross-cloud call on every graph step, and a single point of failure.
- **Mirroring checkpoints through Kafka.** Two clouds could advance one thread; checkpoints cannot be merged.
- **Redis or the in-memory saver.** Not durable enough for interrupts that wait on a human.

## Open questions

- Thread failover: if a cloud is lost for a long time, whether to let another cloud adopt its threads from the last backup.
- The retention of old checkpoints (LangGraph keeps every step by default). For threads that hold a user's plan this is settled: they are deleted after the retention period in [0039](0039-privacy-and-retention.md).

## References

- `../multi-cloud/PLAN.md`, "Open decisions" (databases)
- LangGraph documentation: persistence and the Postgres checkpointer
- CloudNativePG documentation: backup to object storage
- [0009](0009-langgraph-app-shape.md), [0012](0012-identity-and-secrets.md), [0039](0039-privacy-and-retention.md)
