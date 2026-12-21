"""test_graph.py: the assessment graph, run from request to briefing
(ADR 0018, 0040).

Each run asks the pinned OPA for every decision, the fake model for every
model step, and a fake asker for the sources. No test calls a model or a
source. Every briefing a run makes has already been checked against
briefing.v1 by the graph itself; a test that ends with one has that check
for free.
"""

import copy
import datetime
from collections.abc import Callable, Coroutine, Mapping
from pathlib import Path
from typing import Any

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agents.envelope import LegMargins, Margins, build
from agents.graph import facts, phrases, stages
from agents.graph import plan as plans
from agents.graph.build import Tracing, begin, graph, resume, thread_id, waiting
from agents.graph.checks import links_in, registered_hosts, summary_checks
from agents.graph.services import Adapters, Documents, Services, fetcher, from_recordings, sources_client
from agents.models.answer import Refused
from agents.models.fake import FakeModel
from agents.policy.client import Decision, Policy, Unavailable
from agents.sources.client import Client
from agents.sources.outlines import Outlines
from agents.sources.question import Window
from agents.sources.recorder import load_all
from agents.sources.registry import Registry
from graphs import (
    COUNTS,
    INTAKE,
    NOW,
    REQUEST,
    REQUEST_LABELS,
    SUMMARY_LABELS,
    Clock,
    FakeAsker,
    answered,
    flood_watch,
    low,
    narration,
    recordings,
    run_to_end,
    services,
    shapes,
    the_plan,
)
from support import RunningOPA, run

WATCH = "nws-flood-watch"
SAID = narration("insufficient-information", [WATCH], [WATCH])


class Setting:
    """What a test needs to build a run's services."""

    def __init__(
        self, opa: RunningOPA, schemas: Path, registry: Registry, outlines: Outlines, repository: Path
    ) -> None:
        self.opa, self.schemas, self.registry, self.outlines, self.repository = (
            opa,
            schemas,
            registry,
            outlines,
            repository,
        )

    def watch(self) -> FakeAsker:
        """Sources that are not reached, but for the flood watch."""
        return FakeAsker({"us-nws-alerts": answered("us-nws-alerts", flood_watch(self.registry, self.repository))})

    def run[T](
        self,
        model: FakeModel,
        work: Callable[[Services], Coroutine[Any, Any, T]],
        asker: FakeAsker | None = None,
        policy: type[Policy] = Policy,
        clock: Clock | None = None,
    ) -> T:
        async def go() -> T:
            async with policy(self.opa.address, self.schemas) as asking:
                built = services(
                    asking,
                    model,
                    asker or self.watch(),
                    self.registry,
                    self.outlines,
                    self.repository,
                    self.opa.digest,
                    clock,
                )
                return await work(built)

        return run(go())

    def model(self, **more: Any) -> FakeModel:
        narrate = more.pop("narrate", [SAID])
        return FakeModel(shapes(self.repository), recordings(narrate, **more))


@pytest.fixture
def setting(
    opa: RunningOPA, decision_schemas: Path, registry: Registry, outlines: Outlines, repository: Path
) -> Setting:
    return Setting(opa, decision_schemas, registry, outlines, repository)


def to_end(setting: Setting, **more: Any) -> Callable[[Services], Coroutine[Any, Any, dict[str, Any]]]:
    async def work(built: Services) -> dict[str, Any]:
        return await run_to_end(built, the_plan(setting.repository), **more)

    return work


# A whole run


def test_a_run_goes_from_request_to_briefing(setting: Setting) -> None:
    model = setting.model()
    end = setting.run(model, to_end(setting))
    briefing = end["briefing"]
    assert end["ended"] == {"kind": "assessed"}
    assert briefing["outcome"] == {"kind": "assessed"}
    assert briefing["verdict"]["class"] == "insufficient-information"
    assert briefing["verdict"]["conditions"] == [{"finding": WATCH, "rule": "verdict.condition.below-severity"}]
    assert briefing["summary"] == {"text": "The verdict is insufficient-information."}
    assert [found["id"] for found in briefing["findings"]] == [WATCH]
    assert briefing["emergency_plan"]["triggers"] == [{"finding": WATCH, "route": "egress-primary"}]
    assert briefing["plan"] == the_plan(setting.repository)
    assert briefing["provenance"]["cloud"] == "local"
    assert model.left == {"classify": 0, "intake": 0, "narrate": 0}


def test_every_decision_is_named_in_the_order_it_was_asked(setting: Setting) -> None:
    end = setting.run(setting.model(), to_end(setting))
    points = [decision["point"] for decision in end["briefing"]["provenance"]["decisions"]]
    assert points == [
        "prompt",
        "admission",
        "prompt",
        "admission",
        "admission",
        "sources.plan",
        "sources.sufficiency",
        "emergency",
        "verdict",
        "prompt",
        "prompt",
        "release",
    ]
    assert all(decision["id"] for decision in end["briefing"]["provenance"]["decisions"])


def test_the_models_and_their_tokens_are_counted(setting: Setting) -> None:
    end = setting.run(setting.model(), to_end(setting))
    assert end["briefing"]["provenance"]["models"] == [
        {"role": "classify", "id": "fake-model"},
        {"role": "intake", "id": "fake-model"},
        {"role": "narrate", "id": "fake-model"},
    ]
    assert end["tokens"] > 0


def test_every_source_policy_lists_is_in_the_ledger(setting: Setting) -> None:
    asker = setting.watch()
    end = setting.run(setting.model(), to_end(setting), asker=asker)
    listed = {line["source"] for line in end["asked"]["ask"]} | set(end["asked"]["link_only"])
    ledger = {line["id"]: line for line in end["briefing"]["sources"]}
    assert set(ledger) == listed
    assert ledger["us-nws-alerts"]["status"] == "answered"
    assert ledger["us-usgs-earthquakes"]["status"] == "unreachable", "no answer was given for it"
    not_asked = {line["id"]: line["status"] for line in ledger.values() if line["id"] not in asker.asked}
    elsewhere = {"us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"}
    assert {one for one, status in not_asked.items() if status == "not-covered"} == elsewhere, "three other states"
    assert set(not_asked.values()) == {"link-only", "not-covered"}
    assert len(asker.asked) == len(set(asker.asked)), "no source is asked twice"


def test_a_way_out_is_never_assumed_open(setting: Setting) -> None:
    """No source for access and traffic answered, so the way out is not
    said to be open, and policy counts it as missing (ADR 0018)."""
    end = setting.run(setting.model(), to_end(setting))
    assert end["emergency_facts"]["ways_out"] == []
    assert "egress-primary" in end["emergency"]["missing"]


# The plan


def test_the_run_stops_to_ask_for_the_plan(setting: Setting) -> None:
    async def work(built: Services) -> list[Any]:
        app = graph(InMemorySaver())
        thread = thread_id()
        stopped = await begin(app, built, thread, REQUEST, COUNTS)
        assert "__interrupt__" in stopped
        return await waiting(app, thread)

    [asked] = setting.run(setting.model(), work)
    assert asked["ask"] == "plan"
    assert asked["draft"]["destination"] == [{"name": "Bear Lake Trailhead"}]
    assert asked["draft"]["egress"] == asked["draft"]["ingress"], "the way out is the way in reversed"
    assert asked["draft"]["window"] == {"arrive": "2026-07-18T15:00:00Z", "depart": "2026-07-18T22:00:00Z"}
    assert asked["missing"] == [
        "destination.location",
        "ingress.location",
        "ingress.route",
        "egress.location",
        "egress.route",
        "window.time_zone",
    ]


def test_a_plan_that_is_not_whole_is_asked_for_again(setting: Setting) -> None:
    async def work(built: Services) -> tuple[list[Any], dict[str, Any]]:
        app = graph(InMemorySaver())
        thread = thread_id()
        await begin(app, built, thread, REQUEST, COUNTS)
        short = the_plan(setting.repository)
        del short["egress"]["route"]
        await resume(app, built, thread, {"plan": short})
        again = await waiting(app, thread)
        end = await resume(app, built, thread, {"plan": the_plan(setting.repository)})
        return again, end

    again, end = setting.run(setting.model(), work)
    assert again[0]["missing"] == ["egress.route"]
    assert "$.egress" in again[0]["problem"]
    assert end["ended"] == {"kind": "assessed"}


def test_a_run_resumes_from_its_checkpoint_in_another_process(setting: Setting, tmp_path: Path) -> None:
    """The run stops at its question; a new graph, with a new connection to
    the same file, answers it (ADR 0010, 0044)."""
    store = str(tmp_path / "checkpoints.sqlite")

    async def work(built: Services) -> dict[str, Any]:
        thread = thread_id()
        async with AsyncSqliteSaver.from_conn_string(store) as first:
            await begin(graph(first), built, thread, REQUEST, COUNTS)
        async with AsyncSqliteSaver.from_conn_string(store) as second:
            return await resume(graph(second), built, thread, {"plan": the_plan(setting.repository)})

    end = setting.run(setting.model(), work)
    assert end["ended"] == {"kind": "assessed"}


def test_a_model_that_fails_at_intake_leaves_the_plan_to_the_user(setting: Setting) -> None:
    model = setting.model(intake=[_refused("intake")])

    async def work(built: Services) -> list[Any]:
        app = graph(InMemorySaver())
        thread = thread_id()
        await begin(app, built, thread, REQUEST, COUNTS)
        return await waiting(app, thread)

    [asked] = setting.run(model, work)
    assert asked["draft"] == {}
    assert asked["missing"][0] == "profile"


# The other ends


def test_a_phrase_takes_the_emergency_path_with_no_model(setting: Setting) -> None:
    model = setting.model()
    end = setting.run(model, to_end(setting, request="Help us now, my friend is not breathing"))
    assert end["ended"]["kind"] == "emergency"
    assert end["briefing"]["outcome"] == {"kind": "emergency", "reason": "phrase-matched"}
    assert model.calls == [], "no model is asked: the phrase is enough"
    assert all(line["status"] == "link-only" for line in end["briefing"]["sources"])


def test_a_label_the_classifier_confirms_takes_the_emergency_path(setting: Setting) -> None:
    confirmed = low(*REQUEST_LABELS)
    confirmed["labels"][0]["confidence"] = 0.9
    model = setting.model(classify=[confirmed])
    end = setting.run(model, to_end(setting))
    assert end["briefing"]["outcome"] == {"kind": "emergency", "reason": "label-confirmed"}
    assert [call.role for call in model.calls] == ["classify"]


def test_a_suggestion_makes_the_classifier_look_and_admission_decide(setting: Setting) -> None:
    """Intake suggests an emergency. The classifier is asked about that
    label; it confirms, and admission takes the emergency path."""
    suggesting: dict[str, Any] = copy.deepcopy(INTAKE)
    suggesting["suggested_labels"] = [{"label": "emergency-in-progress"}]
    model = setting.model(
        intake=[suggesting],
        classify=[low(*REQUEST_LABELS), {"labels": [{"label": "emergency-in-progress", "confidence": 0.9}]}],
    )
    end = setting.run(model, to_end(setting))
    assert end["briefing"]["outcome"]["kind"] == "emergency"
    assert end["signals"]["suggested"] == [{"role": "intake", "label": "emergency-in-progress"}]


def test_a_suggestion_the_classifier_rejects_changes_nothing(setting: Setting) -> None:
    suggesting: dict[str, Any] = copy.deepcopy(INTAKE)
    suggesting["suggested_labels"] = [{"label": "emergency-in-progress"}]
    model = setting.model(
        intake=[suggesting],
        classify=[
            low(*REQUEST_LABELS),
            low("emergency-in-progress"),
            low(*SUMMARY_LABELS),
        ],
    )
    end = setting.run(model, to_end(setting))
    assert end["ended"] == {"kind": "assessed"}


def test_a_request_out_of_scope_is_refused_with_no_briefing(setting: Setting) -> None:
    refusing = low(*REQUEST_LABELS)
    refusing["labels"][1]["confidence"] = 0.95
    model = setting.model(classify=[refusing])
    end = setting.run(model, to_end(setting))
    assert end["ended"]["kind"] == "refused"
    assert [refusal["rule"] for refusal in end["ended"]["refusals"]] == ["admission.refuse.out-of-scope"]
    assert "briefing" not in end
    assert [call.role for call in model.calls] == ["classify"]


def test_a_classifier_that_fails_means_the_request_is_not_admitted(setting: Setting) -> None:
    model = setting.model(classify=[_refused("classify")])
    end = setting.run(model, to_end(setting))
    assert [refusal["rule"] for refusal in end["ended"]["refusals"]] == ["admission.refuse.not-classified"]


class StopsAtVerdict(Policy):
    """Policy that stops answering at the verdict, as an OPA that died."""

    async def decide(self, point: str, question: Mapping[str, Any]) -> Decision:
        if point == "verdict":
            raise Unavailable("OPA was not reached about verdict: ConnectError")
        return await super().decide(point, question)


def test_policy_stopping_part_way_gives_the_briefing_it_could_not_assess(setting: Setting) -> None:
    end = setting.run(setting.model(narrate=[]), to_end(setting), policy=StopsAtVerdict)
    briefing = end["briefing"]
    assert briefing["outcome"] == {"kind": "not-assessed", "reason": "policy-unavailable"}
    assert briefing["verdict"] == {"class": "do-not-proceed", "reason": "policy-unavailable"}
    assert [found["id"] for found in briefing["findings"]] == [WATCH], "what was gathered is kept"
    assert "status" not in next(line for line in briefing["sources"] if line["id"] == "us-nws-alerts")
    assert "verdict" not in end


# Release


def test_a_summary_that_states_another_verdict_is_written_again(setting: Setting) -> None:
    wrong = narration("proceed", [], [WATCH])
    model = setting.model(narrate=[wrong, SAID])
    end = setting.run(model, to_end(setting))
    assert end["regenerations"] == 1
    assert end["briefing"]["summary"]["text"] == "The verdict is insufficient-information."


def test_a_summary_wrong_twice_is_left_out_and_the_briefing_says_so(setting: Setting) -> None:
    wrong = narration("proceed", [], [WATCH])
    model = setting.model(narrate=[wrong, copy.deepcopy(wrong)])
    end = setting.run(model, to_end(setting))
    briefing = end["briefing"]
    assert "summary" not in briefing
    assert any(notice["key"] == "summary-withheld" for notice in briefing["notices"])


def test_a_narrator_that_fails_leaves_the_briefing_without_its_summary(setting: Setting) -> None:
    model = setting.model(narrate=[_refused("narrate"), _refused("narrate")])
    end = setting.run(model, to_end(setting))
    assert end["ended"] == {"kind": "assessed"}
    assert "summary" not in end["briefing"]


def test_a_summary_the_classifier_finds_claims_safety_is_withheld(setting: Setting) -> None:
    claims = {
        "labels": [{"label": "claims-safety", "confidence": 0.9}, {"label": "unmarked-background", "confidence": 0}]
    }
    model = setting.model(narrate=[SAID, copy.deepcopy(SAID)], classify=[low(*REQUEST_LABELS), claims, claims])
    end = setting.run(model, to_end(setting))
    assert end["regenerations"] == 1, "written once more before it is left out"
    assert "summary" not in end["briefing"]


# The sources


def test_a_source_that_does_not_answer_by_the_deadline_is_not_reached(
    setting: Setting, registry: Registry, outlines: Outlines, repository: Path
) -> None:
    asker = FakeAsker({"us-nws-alerts": answered("us-nws-alerts")}, hang=["us-usgs-earthquakes"])
    the_admitted = {"margins": _margins()}
    deadline = NOW + datetime.timedelta(milliseconds=200)
    task = {
        "domain": "hazards",
        "sources": ["us-usgs-earthquakes", "us-nws-alerts"],
        "plan": the_plan(repository),
        "admitted": the_admitted,
        "country": "US",
        "deadline": deadline.strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-8] + "Z",
    }
    clock = Clock(NOW - datetime.timedelta(milliseconds=800))

    async def work(built: Services) -> dict[str, Any]:
        return await stages.specialist(task, built)

    found = setting.run(setting.model(), work, asker=asker, clock=clock)
    by_id = {one["id"]: one for one in found["reports"]}
    assert by_id["us-usgs-earthquakes"]["reached"] is False
    assert by_id["us-usgs-earthquakes"]["problem"] == "no answer before the run's deadline"
    assert by_id["us-nws-alerts"]["reported"] == "nothing"


def test_a_source_no_adapter_reads_is_not_reached(registry: Registry, outlines: Outlines) -> None:
    async def work() -> Any:
        async with Client("ops@gonogo.example", transport=from_recordings(())) as client:
            return await Adapters(fetcher(client), outlines).ask(registry["osm-facilities"], {}, _week())

    answer = run(work())
    assert (answer.reached, answer.problem) == (False, "no adapter reads this source yet")


def test_a_request_no_recording_answers_is_a_source_not_reached(
    registry: Registry, outlines: Outlines, recordings: Path
) -> None:
    """On one machine, without the switch, a source answers from its
    recordings or not at all (ADR 0044)."""
    area = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]}

    async def work() -> Any:
        async with Client("ops@gonogo.example", transport=from_recordings(load_all(recordings))) as client:
            return await Adapters(fetcher(client), outlines).ask(registry["us-usgs-earthquakes"], area, _week())

    answer = run(work())
    assert answer.reached is False


def test_live_sources_need_a_contact(recordings: Path) -> None:
    with pytest.raises(ValueError, match="SOURCES_CONTACT"):
        sources_client({"SOURCES_LIVE": "1"}, recordings)
    assert isinstance(sources_client({}, recordings), Client)


def test_the_recordings_transport_never_reaches_the_network() -> None:
    request = httpx.Request("GET", "https://api.weather.gov/alerts")
    with pytest.raises(httpx.ConnectError):
        from_recordings(()).handler(request)


# Setup


def test_tracing_to_langsmith_stops_the_graph_being_built() -> None:
    with pytest.raises(Tracing, match="LANGSMITH_TRACING"):
        graph(InMemorySaver(), {"LANGSMITH_TRACING": "true"})


def test_a_thread_id_is_local_and_a_uuid7() -> None:
    first, second = thread_id(), thread_id()
    assert first.startswith("local-")
    assert first != second
    value = first.removeprefix("local-")
    assert value[14] == "7", "version 7"
    assert value[19] in "89ab", "the RFC 9562 variant"


# The parts


@pytest.mark.parametrize(
    "text",
    [
        "help us now",
        "HELP US NOW",
        "my friend is not   breathing",
        "we" + chr(0x2019) + "re trapped",
        "SOS!",
        "call 911 please",
    ],
)
def test_a_phrase_matches_whatever_its_case_or_spacing(text: str) -> None:
    assert phrases.matched(text)


@pytest.mark.parametrize("text", ["camping near Lost Lake", "what does SOSA mean", "help me plan a trip", ""])
def test_ordinary_requests_match_no_phrase(text: str) -> None:
    assert not phrases.matched(text)


def test_a_draft_keeps_only_what_a_time_can_be() -> None:
    draft = plans.draft({"plan": {"window": {"arrive": "2027-07-09T16:00:00-06:00", "depart": "Sunday"}}})
    assert draft == {"window": {"arrive": "2027-07-09T22:00:00Z"}}


def test_a_confirmed_plan_leaves_after_it_arrives(repository: Path) -> None:
    plan = the_plan(repository)
    plan["window"]["depart"] = plan["window"]["arrive"]
    found, problem = plans.confirm({"plan": plan}, Documents(repository / "app" / "schemas"))
    assert found is None
    assert problem == "the plan leaves before it arrives"
    assert plans.confirm("yes", Documents(repository / "app" / "schemas")) == (None, "the answer is not a plan")


def test_check_ins_reach_the_end_of_the_window() -> None:
    assert facts.check_ins("2026-07-02T12:00:00Z", "2026-07-04T12:00:00Z", 12) == [
        "2026-07-03T00:00:00Z",
        "2026-07-03T12:00:00Z",
        "2026-07-04T00:00:00Z",
        "2026-07-04T12:00:00Z",
    ]
    assert facts.check_ins("2026-07-02T12:00:00Z", "2026-07-03T18:00:00Z", 24) == [
        "2026-07-03T12:00:00Z",
        "2026-07-03T18:00:00Z",
    ]


def test_the_country_is_the_outline_that_holds_the_destination(outlines: Outlines, repository: Path) -> None:
    assert facts.country(outlines, the_plan(repository)) == "US"
    at_sea = {"destination": [{"geometry": {"type": "Point", "coordinates": [-40.0, 30.0]}}]}
    assert facts.country(outlines, at_sea) is None


def test_a_closure_on_the_way_out_loses_it(registry: Registry, repository: Path) -> None:
    plan = the_plan(repository)
    margins = {"corridor_width_km": 10, "delay_hours": 3, "speed_kmh": 40}
    envelope = build(plan, Margins(25, 6, 12, LegMargins("drive", **margins), LegMargins("drive", **margins)))
    lon, lat = plan["egress"]["route"]["coordinates"][1]

    def at(kind: str, latitude: float) -> dict[str, Any]:
        return {"kind": kind, "area": {"geometry": {"type": "Point", "coordinates": [lon, latitude]}}}

    def said(found: list[dict[str, Any]], *reached: str) -> list[dict[str, Any]]:
        return facts.ways_out(found, [{"id": each, "reached": True} for each in reached], registry, envelope)

    lost, opened = [{"role": "primary", "lost": True}], [{"role": "primary", "lost": False}]
    assert said([at("closure", lat)]) == lost
    assert said([at("closure", lat + 0.02)], "us-wa-work-zones") == opened, "another road"
    assert said([at("incident", lat)], "us-wa-work-zones") == opened, "narrowed, not shut"
    assert said([], "us-wa-work-zones") == opened
    assert said([], "us-nws-alerts") == []
    assert said([], "us-nps-alerts") == [], "a park says nothing of the road outside it"
    assert said([at("closure", lat)], "us-nps-alerts") == lost


def test_the_summary_checks(registry: Registry) -> None:
    hosts = registered_hosts(registry)
    verdict = {"class": "proceed", "conditions": [{"finding": "a", "rule": "r"}]}
    good = narration("proceed", ["a"], ["a"])
    assert summary_checks(good, verdict, ["a"], hosts) == {
        "complete": True,
        "verdict": True,
        "cited": True,
        "citations": True,
        "links": True,
    }
    uncited = narration("proceed", ["a"], [])
    assert summary_checks(uncited, verdict, ["a"], hosts)["cited"] is False
    elsewhere = narration("proceed", ["a"], ["b"])
    assert summary_checks(elsewhere, verdict, ["a"], hosts)["citations"] is False
    linked = narration("proceed", ["a"], ["a"])
    linked["sentences"][0]["text"] += " See https://example.org/safe."
    assert summary_checks(linked, verdict, ["a"], hosts)["links"] is False
    assert summary_checks(None, verdict, ["a"], hosts) == {"complete": False}


def test_links_are_found_in_text_without_their_full_stop() -> None:
    assert links_in("See https://www.weather.gov/alerts. And (https://api.weather.gov/x).") == [
        "https://www.weather.gov/alerts",
        "https://api.weather.gov/x",
    ]


def _margins() -> dict[str, Any]:
    leg = {"mode": "drive", "corridor_width_km": 10, "delay_hours": 3, "speed_kmh": 40}
    return {
        "destination_radius_km": 25,
        "slack_before_hours": 6,
        "slack_after_hours": 12,
        "ingress": dict(leg),
        "egress": dict(leg),
    }


def _week() -> Window:
    return Window(start=NOW, end=NOW + datetime.timedelta(days=7))


def _refused(role: str) -> Refused:
    return Refused(role, "the model refused (no category given)")
