# gonogo

A go/no-go planning aid: it takes a plan, asks government and NGO sources about the destination and the way in and out, and returns a risk briefing with a verdict set by policy ([0016](docs/adr/0016-the-application-plan-risk-briefings.md)). The name is that call ([0042](docs/adr/0042-the-project-is-named-gonogo.md)).

It is one LangGraph multi-agent application, deployed the same way to AWS, Google Cloud and Azure. Each cloud has its own Kafka cluster. A three-way MirrorMaker 2 mesh copies the shared topics between them, so every cloud sees what the agents in every cloud did.

It follows the structure of the sibling project `../multi-cloud` (OpenTofu per cloud, plan-only CI, manual applies), and replaces its serverless runtime with Kubernetes so that Kafka and the agents can run the same way everywhere.

**Status:** design. The decisions are recorded in [docs/adr/](docs/adr/README.md); nothing is deployed yet. See [PLAN.md](PLAN.md) for the phases.

## Architecture

[![A1 · One agent app in three clouds, joined by a MirrorMaker 2 mesh](diagrams/A1-architecture-2026.12.09.svg)](diagrams/A1-architecture-2026.12.09.svg)

The inside of one mirror flow, and the rules that keep the mesh from looping, are in [A2](diagrams/A2-mm2-mesh-2026.12.09.svg). Both diagrams follow the viewer's light or dark theme; see [diagrams/](diagrams/README.md).

- **In each cloud:** a managed Kubernetes cluster runs Kafka (Strimzi, KRaft), Postgres for agent checkpoints, and the agents: an `api` that accepts runs and a `worker` that executes the LangGraph graph. Agents call Claude through that cloud's own endpoint.
- **Topics:** `local.*` topics stay in their cloud. `shared.*` topics are copied to the other two, where they appear as `aws.shared.*`, `gcp.shared.*` and `azure.shared.*`.
- **Between clouds:** each cloud's MM2 pulls the other two clouds' shared topics over a public TLS listener that only accepts the other clouds' fixed egress addresses and client certificates.

## Layout

| Path | What it is |
| --- | --- |
| `docs/adr/` | Architecture decision records |
| `diagrams/` | Generated SVG diagrams and their generator |
| `bootstrap/<cloud>` | One-time foundations: state, registry, network with a fixed egress IP, Kubernetes cluster, identities |
| `modules/<cloud>` | Per-cluster cloud resources behind one interface: workload identities, buckets, DNS |
| `stacks/<cloud>` | The root that applies a cloud's module |
| `platform/kafka` | Helm chart for Kafka, topics, users and MirrorMaker 2 |
| `topics/` | Provider-neutral topic specs, one file per topic |
| `schema/` | JSON Schemas for the specs |
| `charts/agents` | Helm chart for the application |
| `app/` | The LangGraph application |
| `web/` | The web app, built into the app image and served by the api |
| `scripts/` | Checks, image push, secrets, certificate sync, deploy |

## Documentation

- [PLAN.md](PLAN.md): goal, approach, decisions in brief, risks, phases and open decisions.
- [docs/adr/](docs/adr/README.md): each decision with its context and the alternatives considered.
- [docs/policy.md](docs/policy.md): how the policy is built, and the contract between the app and the policy.
- [docs/sources.md](docs/sources.md): how a source is asked and read, and what the app will not claim from it.
- [docs/accessibility-checklist.md](docs/accessibility-checklist.md): what a person checks in the web app before a release, and the record of each time.
- [docs/credentials.md](docs/credentials.md): how people, kubectl, CI and workloads sign in to each cloud, and where credentials live.
- [docs/cost-estimate.md](docs/cost-estimate.md): what the clusters cost per hour and per month, and how to tear them down.
- [CLAUDE.md](CLAUDE.md): conventions for working in this repository.
- [SECURITY.md](SECURITY.md): how to report a security or safety problem in private.

## Licence

Code and configuration are Apache-2.0 ([LICENSE](LICENSE)). Documentation, including the diagrams, is CC BY 4.0 ([LICENSE-DOCS](LICENSE-DOCS)). [NOTICE](NOTICE) says how the split applies and what neither licence covers. The reasons are in [0041](docs/adr/0041-licence-apache-2-and-cc-by-4.md).

## Requirements

The same tools as multi-cloud (OpenTofu 1.13, Docker, jq, uv, direnv, and the AWS, Google Cloud and Azure CLIs), plus `kubectl`, `helm` and `kubeconform`. Versions are pinned when phase 1 starts.

Copy `.env.example` to `.env` and fill it in; direnv loads it.
