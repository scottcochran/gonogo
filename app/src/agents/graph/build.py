"""build.py: the assessment graph, its stages joined in order (ADR 0009,
0018).

Each stage names the next itself, so the order reads in stages.py. Two
joins are edges here: the start, and the specialists, which all finish
before sufficiency is asked.

A run is a thread. Its id is `<cloud>-<uuid7>` (ADR 0010); on one machine
the cloud is `local` (ADR 0045). The checkpointer keeps the state after
every step, so a run stopped at an interrupt resumes later, in this process
or another, from where it stopped. On one machine it is SQLite, in a file
outside the repository (ADR 0044).

LangSmith tracing would send prompts and answers to a third party. It is
off wherever user content flows (ADR 0039), and a process that has it
turned on refuses to build the graph.
"""

import os
import secrets
import time
import uuid
from collections.abc import Mapping
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from agents.graph import stages
from agents.graph.services import Services
from agents.graph.state import State, start

# The settings that turn LangSmith tracing on.
TRACING = ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING")

type Graph = CompiledStateGraph[State, Services, State, State]


class Tracing(Exception):  # noqa: N818 - names the setting that is wrong
    """LangSmith tracing is on, and the graph is not built."""


def graph(checkpointer: BaseCheckpointSaver[Any], environment: Mapping[str, str] | None = None) -> Graph:
    """The compiled graph, keeping its checkpoints with this checkpointer."""
    values = os.environ if environment is None else environment
    on = [name for name in TRACING if values.get(name, "").strip().lower() in ("1", "true", "yes")]
    if on:
        raise Tracing(f"{', '.join(on)} would send user content to LangSmith (ADR 0039)")
    builder = StateGraph(State, context_schema=Services)
    for work in (
        stages.admit_request,
        stages.intake,
        stages.complete_plan,
        stages.admit_plan,
        stages.envelope,
        stages.source_plan,
        stages.specialist,
        stages.sufficiency,
        stages.emergency,
        stages.verdict,
        stages.narrate,
        stages.release,
        stages.emergency_briefing,
        stages.not_assessed,
    ):
        builder.add_node(work.__name__, stages.stage(work))  # type: ignore[call-overload]
    builder.add_edge(START, "admit_request")
    builder.add_edge("specialist", "sufficiency")
    builder.add_edge("emergency_briefing", END)
    builder.add_edge("not_assessed", END)
    return builder.compile(checkpointer=checkpointer)


def thread_id(cloud: str = "local") -> str:
    """A run's thread id: the cloud, then a UUID version 7, which sorts by
    the time it was made."""
    return f"{cloud}-{uuid7()}"


def uuid7() -> str:
    """A UUID version 7 (RFC 9562): the time in milliseconds, then random
    bits. Python has one from 3.14."""
    milliseconds = time.time_ns() // 1_000_000
    value = (milliseconds & ((1 << 48) - 1)) << 80 | secrets.randbits(80)
    value = (value & ~(0xF << 76)) | (0x7 << 76)
    value = (value & ~(0x3 << 62)) | (0x2 << 62)
    return str(uuid.UUID(int=value))


async def begin(app: Graph, services: Services, thread: str, request: str, counts: Mapping[str, Any]) -> dict[str, Any]:
    """Start a run. Returns the state where it stopped: at an interrupt, or
    at its end."""
    result: dict[str, Any] = await app.ainvoke(start(thread, request, dict(counts)), _config(thread), context=services)
    return result


async def resume(app: Graph, services: Services, thread: str, answer: Any) -> dict[str, Any]:
    """Resume a run stopped at an interrupt, with the user's answer."""
    result: dict[str, Any] = await app.ainvoke(Command(resume=answer), _config(thread), context=services)
    return result


async def waiting(app: Graph, thread: str) -> list[Any]:
    """What a run stopped at an interrupt is asking. Empty when it is not
    stopped at one."""
    snapshot = await app.aget_state(_config(thread))
    return [pending.value for task in snapshot.tasks for pending in task.interrupts]


def _config(thread: str) -> Any:
    return {"configurable": {"thread_id": thread}}
