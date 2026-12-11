# app

The LangGraph multi-agent application. Python 3.13, uv, FastAPI, LangGraph with the Postgres checkpointer. The graph, the api and the worker are built in phase 4.

## What is here

| Path | Holds | From |
| --- | --- | --- |
| [`schemas/`](schemas/README.md) | The plan, the finding, the briefing and the suggested labels | Phase 7 |
| `pyproject.toml`, `uv.lock`, `.python-version` | The Python project: the package `agents`, its dependencies at exact versions, and the settings of the tools that check it | Phase 8 |
| `src/agents/sources/registry.py` | Reads the source registry in [`sources/`](../sources/README.md) into typed, unchangeable records, and refuses a registry with any fault | Phase 8 |
| `tests/` | The tests of the package | Phase 8 |

Nothing here calls a source, a model or policy yet. The adapters join in phase 8, the graph in phase 9.

## Working on the code

`scripts/check.sh` runs four tools in its App step, each at the version in `uv.lock`. By hand, from this directory:

```sh
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest
```

| Tool | Holds the code to |
| --- | --- |
| `ruff format` | One layout, so a diff shows only what changed |
| `ruff check` | The rules listed in `pyproject.toml`, each with its reason |
| `mypy` | Types, in strict mode: every function says what it takes and gives |
| `pytest` | The tests. A warning fails a test |

Rules for the code:

- **Every module opens with a comment that says why it exists,** as every script does.
- **The contracts are the JSON Schemas.** The code validates a document against its schema and holds no second description of it. A name the policy vocabulary lists, such as a domain, is plain text in code.
- **Versions are exact.** A dependency is added to `pyproject.toml` in the change that first imports it. To add or move one, edit the pin and run `uv lock` here.
- **A test never needs the network or a cloud credential.** It reads the repository's own files, or files it writes itself.

## The image

One image, built from this directory in phase 4, with two roles selected by the first argument:

- `api`: accepts runs, serves the read model and SSE event streams.
- `worker`: consumes run requests, runs the supervisor graph, publishes run events.

Planned layout: the graph, a model factory that hides which cloud's Claude endpoint is used, Kafka producer and consumer wrappers that apply the CloudEvents envelope, and `schemas/events/` with one JSON Schema per event type, beside the document schemas already in [`schemas/`](schemas/README.md).

Governed by [0008](../docs/adr/0008-event-envelope-cloudevents-json.md), [0009](../docs/adr/0009-langgraph-app-shape.md), [0010](../docs/adr/0010-agent-state-per-cloud-checkpointer.md) and [0011](../docs/adr/0011-model-access-claude-per-cloud.md).

What the application does is decided in [0016](../docs/adr/0016-the-application-plan-risk-briefings.md): it turns a plan into a risk briefing. Read these before changing the graph or its data:

- The plan and envelope ([0017](../docs/adr/0017-plan-model-and-assessment-envelope.md)), the graph ([0018](../docs/adr/0018-assessment-graph.md)), findings ([0019](../docs/adr/0019-findings-in-cap-vocabulary.md)) and the briefing ([0020](../docs/adr/0020-briefing-contract.md)). Their schemas are in [`schemas/`](schemas/README.md).
- Source access ([0022](../docs/adr/0022-source-access-cache-and-evidence.md)) and the rules for reading fetched text ([0023](../docs/adr/0023-fetched-text-is-untrusted-data.md)).
- The policy decision points the app must ask ([0026](../docs/adr/0026-policy-engine-opa-sidecar.md)). The app holds no prompt text and no thresholds.
- What may leave the home cloud ([0039](../docs/adr/0039-privacy-and-retention.md)), and the tests a change must pass ([0040](../docs/adr/0040-evaluation-scenarios-and-policy-tests.md)).
