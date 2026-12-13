"""claude.py: the one model factory, and the Model that calls Claude
(ADR 0011, 0018).

The factory reads MODEL_PROVIDER and returns one of the anthropic SDK's
clients. Nothing else in the app knows which platform it calls.

| MODEL_PROVIDER | Client                       | Also reads                                |
| -------------- | ---------------------------- | ----------------------------------------- |
| anthropic      | AsyncAnthropic               | the SDK's own: ANTHROPIC_API_KEY or an    |
|                |                              | `ant auth login` profile                  |
| bedrock        | AsyncAnthropicBedrockMantle  | AWS_REGION, then the AWS credential chain |
| vertex         | AsyncAnthropicVertex         | VERTEX_PROJECT_ID, VERTEX_REGION (global) |
| foundry        | AsyncAnthropicFoundry        | FOUNDRY_RESOURCE                          |

MODEL_PROVIDER defaults to anthropic, the one used on a laptop. MODEL_ID
names the model for every role and MODEL_ID_<ROLE> one role's, in the
platform's form (ADR 0011). Without them every role uses claude-opus-5-5,
written as the platform writes it; Foundry names a deployment, so it needs
MODEL_ID.

Every request has the same shape on every platform: adaptive thinking, the
role's effort, its answer schema as structured output, and its stop reason
checked before anything is read. A refusal falls back to another model
where one is offered: on the Anthropic API by the server-side fallbacks
(beta), which choose the model by the kind of refusal; on the three clouds by
the SDK's client-side middleware, to MODEL_FALLBACK when it is set
(ADR 0011). A refusal that the fallback refuses too is a failure of the step.
"""

import json
from collections.abc import Mapping
from typing import cast

import anthropic
from anthropic.resources.beta.messages import AsyncMessages
from anthropic.types.beta import BetaMessage, BetaOutputConfigParam, BetaUsage

from agents.models.answer import Answer, CutShort, Malformed, Refused, Unreached
from agents.models.roles import DEFAULT_MODEL, ROLES, SETTINGS, Setting, Shapes

type Client = (
    anthropic.AsyncAnthropic
    | anthropic.AsyncAnthropicBedrockMantle
    | anthropic.AsyncAnthropicVertex
    | anthropic.AsyncAnthropicFoundry
)

PROVIDERS = ("anthropic", "bedrock", "vertex", "foundry")

# The beta that turns on server-side fallbacks in their "default" form.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# How long one request may take, thinking included. A run has a deadline of
# its own (run.deadline_seconds), so a request that takes longer than this
# has already cost the run its answer. First value, held in code.
TIMEOUT_SECONDS = 120.0


class Setup(Exception):  # noqa: N818 - says what is wrong with the setup
    """The environment does not say how to reach a model."""


def from_environment(environment: Mapping[str, str], shapes: Shapes) -> "Claude":
    """The Model for this process, from its environment."""
    provider = environment.get("MODEL_PROVIDER", "anthropic")
    if provider not in PROVIDERS:
        raise Setup(f"MODEL_PROVIDER is {provider!r}; it is one of {', '.join(PROVIDERS)}")
    default = environment.get("MODEL_ID") or _default_model(provider)
    models = {role: environment.get(f"MODEL_ID_{role.upper()}") or default for role in ROLES}
    fallback = environment.get("MODEL_FALLBACK")
    middleware = [anthropic.BetaRefusalFallbackMiddleware([{"model": fallback}])] if fallback else []
    client: Client
    match provider:
        case "anthropic":
            client = anthropic.AsyncAnthropic(timeout=TIMEOUT_SECONDS)
        case "bedrock":
            client = anthropic.AsyncAnthropicBedrockMantle(
                aws_region=_needed(environment, "AWS_REGION"), timeout=TIMEOUT_SECONDS, middleware=middleware
            )
        case "vertex":
            client = anthropic.AsyncAnthropicVertex(
                project_id=_needed(environment, "VERTEX_PROJECT_ID"),
                region=environment.get("VERTEX_REGION", "global"),
                timeout=TIMEOUT_SECONDS,
                middleware=middleware,
            )
        case _:
            client = anthropic.AsyncAnthropicFoundry(
                resource=_needed(environment, "FOUNDRY_RESOURCE"), timeout=TIMEOUT_SECONDS, middleware=middleware
            )
    return Claude(client, shapes, models, server_fallback=provider == "anthropic")


class Claude:
    """Asks Claude for one role's answer. Holds the client; close it with
    `await model.close()` or use `async with`."""

    def __init__(
        self,
        client: Client,
        shapes: Shapes,
        models: Mapping[str, str],
        *,
        server_fallback: bool,
        settings: Mapping[str, Setting] = SETTINGS,
    ) -> None:
        self._client = client
        # Vertex's client has a class of its own here, which borrows the
        # first-party create. The signature is the same; the type checker
        # cannot see that through the borrowing.
        self._messages = cast(AsyncMessages, client.beta.messages)
        self._shapes = shapes
        self._models = dict(models)
        self._settings = settings
        self._server_fallback = server_fallback

    @property
    def models(self) -> Mapping[str, str]:
        """The model asked for, by role."""
        return dict(self._models)

    async def __aenter__(self) -> "Claude":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        await self._client.close()

    async def answer(self, role: str, system: str, content: str) -> Answer:
        setting = self._settings[role]
        output: BetaOutputConfigParam = {
            "effort": setting.effort,
            "format": {"type": "json_schema", "schema": self._shapes.for_model(role)},
        }
        try:
            message = await self._messages.create(
                model=self._models[role],
                max_tokens=setting.max_tokens,
                system=system,
                messages=[{"role": "user", "content": content}],
                thinking={"type": "adaptive"},
                output_config=output,
                betas=[FALLBACK_BETA] if self._server_fallback else anthropic.omit,
                fallbacks="default" if self._server_fallback else anthropic.omit,
            )
        except anthropic.APIError as error:
            raise Unreached(role, f"the model was not reached: {type(error).__name__}") from error
        return read(role, message, self._shapes)


def read(role: str, message: BetaMessage, shapes: Shapes) -> Answer:
    """The answer in a message, once its stop reason says there is a whole
    one. Raises a ModelFailure otherwise."""
    spent = tokens(message.usage)
    match message.stop_reason:
        case "end_turn":
            pass
        case "refusal":
            category = message.stop_details.category if message.stop_details else None
            raise Refused(role, f"the model refused ({category or 'no category given'})", spent)
        case "max_tokens" | "model_context_window_exceeded":
            raise CutShort(role, f"the answer was cut short ({message.stop_reason})", spent)
        case other:
            raise Malformed(role, f"the model stopped for {other}", spent)
    texts = [block.text for block in message.content if block.type == "text"]
    if len(texts) != 1:
        raise Malformed(role, f"the answer has {len(texts)} text blocks, not one", spent)
    try:
        output = json.loads(texts[0])
    except json.JSONDecodeError as error:
        raise Malformed(role, "the answer is not JSON", spent) from error
    try:
        shapes.check(role, output)
    except Malformed as error:
        error.tokens = spent
        raise
    return Answer(role=role, model=message.model, output=output, tokens=spent)


def tokens(usage: BetaUsage) -> int:
    """Every token a request spent, read and written, cached or not. With a
    fallback, every model that ran counts, not only the one that answered."""
    runs = [run for run in usage.iterations or [] if run.type in ("message", "fallback_message")]
    if runs:
        return sum(
            run.input_tokens + run.cache_creation_input_tokens + run.cache_read_input_tokens + run.output_tokens
            for run in runs
        )
    return (
        usage.input_tokens
        + (usage.cache_creation_input_tokens or 0)
        + (usage.cache_read_input_tokens or 0)
        + usage.output_tokens
    )


def _default_model(provider: str) -> str:
    match provider:
        case "bedrock":
            return f"anthropic.{DEFAULT_MODEL}"
        case "foundry":
            raise Setup("MODEL_ID is needed with Foundry: it names the deployment")
        case _:
            return DEFAULT_MODEL


def _needed(environment: Mapping[str, str], name: str) -> str:
    value = environment.get(name)
    if not value:
        raise Setup(f"{name} is needed with this MODEL_PROVIDER")
    return value
