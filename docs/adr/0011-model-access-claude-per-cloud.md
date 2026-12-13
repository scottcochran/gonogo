# 0011. Model access: Claude through each cloud's own endpoint

- Status: Proposed
- Date: 2026-12-09

## Context

The agents call a large language model. The app is the same in every cloud, so the model should be too: the same model family and the same request shape, so that a graph behaves the same in all three.

Claude is offered by Anthropic directly and through each of the three clouds:

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Service | Amazon Bedrock | Vertex AI | Microsoft Foundry |
| Anthropic SDK client (Python) | `AnthropicBedrockMantle(aws_region=...)` | `AnthropicVertex(project_id=..., region=...)` | `AnthropicFoundry(resource=...)` |
| Model id form | `anthropic.<model id>`, for example `anthropic.claude-opus-5-5` | The plain model id, `claude-opus-5-5` | The deployment name chosen when the model is deployed |
| Region | A Region is required | `global` (recommended) or a multi-region such as `us`. Specific regions only for older models | The Foundry resource's location |
| Credentials | The AWS credential chain | Application Default Credentials | Microsoft Entra ID token or an API key |
| Billing | AWS bill, Bedrock prices | Google Cloud bill, Vertex prices | Azure bill, Anthropic list prices |

Using each cloud's own endpoint means each cloud's workloads authenticate with the identity they already have ([0012](0012-identity-and-secrets.md)), there is no API key to store, and model cost lands on the same bill as the infrastructure.

## Decision

**Each cloud calls Claude through its own platform.** The Anthropic API directly is the fallback.

| | AWS | GCP | Azure |
| --- | --- | --- | --- |
| Platform | Bedrock, in `us-east-2` | Vertex AI, region `global` | Foundry, in the Azure location |
| Identity | EKS Pod Identity role for the `worker` service account, allowed `bedrock:InvokeModel*` on the chosen models | GKE Workload Identity, service account with `roles/aiplatform.user` | AKS Workload Identity, managed identity with the Foundry user role on the resource |

**One model factory.** `app/` has one module that reads `MODEL_PROVIDER` (`bedrock`, `vertex`, `foundry`, `anthropic`) and the model ids from the environment and returns the client the graph uses: one of the `anthropic` SDK's four clients, for the Anthropic API, Bedrock, Vertex AI and Foundry. There is no LangChain model layer between them and the graph. Nothing else in the app knows which cloud it runs in. The chart's per-cloud values set these variables.

**Models.** The default for every agent is `claude-opus-5-5`, with `effort` set per agent role. The values file can name another model per role, for example a cheaper one for routing; that is a cost decision taken per role, with evaluation ([0040](0040-evaluation-scenarios-and-policy-tests.md)), not a default. The application's roles are listed in [0018](0018-assessment-graph.md). Model ids are written in each cloud's form in its values file.

**Request shape.** The same in every cloud: adaptive thinking (the only mode on current models), `effort` per role, streaming for long outputs, and a check of `stop_reason` before reading content. On Bedrock, Vertex and Foundry, refusal fallback is done client-side with the SDK's fallback middleware, because server-side `fallbacks` is a first-party API feature.

**Fallback to the Anthropic API.** `MODEL_PROVIDER=anthropic` uses the Anthropic API. Its credential is a workload identity federation rule that accepts the cluster's projected service account token (`ANTHROPIC_IDENTITY_TOKEN_FILE`), so no key is stored. An `ANTHROPIC_API_KEY` from the secret store is the last resort.

## Consequences

- No model API keys in any cloud, in the normal case.
- Model usage is billed and visible per cloud.
- Feature support is not identical across platforms (for example fast mode, some server tools, and Managed Agents are not on all of them). The app uses only what all three offer. Check Anthropic's platform availability documentation before using a new feature.
- Three sets of quotas and model enablement steps, one per cloud, listed in each cloud's README.

## Decided against

- **The Anthropic API everywhere with one key.** Simplest, and features arrive there first, but a long-lived secret is copied to three clouds, and model cost is separate from each cloud's bill. Kept as the fallback.
- **LangChain's per-platform chat model classes as the only path** (`ChatAnthropic`, `ChatBedrockConverse`, `ChatAnthropicVertex`). Three different classes with different parameter names, and Bedrock's Converse API maps the request into a different shape. The factory may still return a LangChain chat model if the graph needs one; the requirement is that it passes adaptive thinking, `effort` and the stop reason through unchanged in every cloud. Checked in phase 5.
- **A different model provider per cloud.** Defeats the point of one app behaving the same everywhere.

## Open questions

- **Bedrock and the single-Region rule.** multi-cloud's AWS project may only use `us-east-2`. Some Claude models on Bedrock are served only through cross-Region inference profiles (`us.` or `global.` prefixes), which route requests to other Regions. Confirm which models the Mantle endpoint serves in `us-east-2` before relying on it; if the chosen model needs an inference profile, decide whether that is allowed or use the Anthropic API in AWS.
- **Foundry authentication from Python with Entra ID.** Confirm the SDK path for a workload identity token, as opposed to an API key, in phase 5.
- Whether a structured output feature is offered on all three platforms, for the extraction and classifier roles ([0028](0028-prompts-and-guardrails-as-policy.md)). Answered 2026-12-13: Anthropic's platform availability documentation lists structured outputs, adaptive thinking and effort on Bedrock, Vertex AI and Foundry. Every role's answer uses it (app/README.md, "Asking a model").

LangSmith tracing, which sends prompts and outputs to a third party, is settled in [0039](0039-privacy-and-retention.md): off wherever user content flows.

## References

- Anthropic documentation: Claude on Amazon Bedrock, Vertex AI and Microsoft Foundry; workload identity federation
- [0009](0009-langgraph-app-shape.md), [0012](0012-identity-and-secrets.md), [0014](0014-observability-baseline.md), [0018](0018-assessment-graph.md), [0039](0039-privacy-and-retention.md), [0040](0040-evaluation-scenarios-and-policy-tests.md)
- `../multi-cloud/CLAUDE.md`, AWS constraints
