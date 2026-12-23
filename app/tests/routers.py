"""routers.py: the router, answering from recorded conversations.

Each is every question one search asked, with its answer (tests/routes). A
question that was not recorded fails the test, so a change to how the search
asks shows there.
"""

import datetime
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import httpx

from agents.routes.client import Router

LEG = {"lon": 1e-5, "lat": 1e-5}


def kept(name: str) -> list[dict[str, Any]]:
    folder = Path(__file__).parent / "routes"
    found: list[dict[str, Any]] = []
    for path in (folder / f"second-{name}.json", folder / f"round-{name}.json"):
        if path.exists():
            found += json.loads(path.read_text(encoding="utf-8"))
    return found


def near(one: Sequence[Mapping[str, float]], other: Sequence[Mapping[str, float]]) -> bool:
    """The same points, to within a metre: another machine's arithmetic may
    round the last digit the other way."""
    return len(one) == len(other) and all(
        abs(a[key] - b[key]) <= LEG[key] for a, b in zip(one, other, strict=True) for key in LEG
    )


def the_router(name: str) -> Router:
    conversation = kept(name)

    def answer(request: httpx.Request) -> httpx.Response:
        asked = json.loads(request.content)
        for each in conversation:
            question = each["question"]
            if near(question["locations"], asked["locations"]) and near(
                question.get("exclude_locations", []), asked.get("exclude_locations", [])
            ):
                return httpx.Response(each["status"], json=each["answer"])
        raise AssertionError("the router was asked something that was not recorded")

    return Router(
        "http://router.test", datetime.date(2026, 12, 20), covers="Minnesota", transport=httpx.MockTransport(answer)
    )
