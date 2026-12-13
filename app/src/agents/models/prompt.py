"""prompt.py: a role's prompt, from policy (ADR 0028).

The app holds no prompt text. Before each model step it asks the prompt
decision for the role and, once the plan has one, the profile. The decision
is recorded in the briefing's provenance with the others, so a briefing can
be tied to the words its models were given (ADR 0020, 0027).

No prompt means no model call. A decision that gives none fails the step as
policy failing does (ADR 0026): a model is never called with a prompt that
is short of a part.
"""

from agents.policy.client import Decision, Policy, PolicyFailure


class NoPrompt(PolicyFailure):
    """The prompt decision gave no prompt for this role and profile."""


async def prompt_for(policy: Policy, role: str, profile: str | None = None) -> tuple[str, Decision]:
    """The prompt for a role, and the decision that gave it."""
    question = {"role": role} if profile is None else {"role": role, "profile": profile}
    decision = await policy.decide("prompt", question)
    if decision.result["ok"] is not True:
        raise NoPrompt(f"the prompt decision gave no prompt for {role}")
    return str(decision.result["prompt"]), decision
