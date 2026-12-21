"""checks.py: the checks code makes on a briefing before release (ADR 0028).

Policy reads no text. Code checks what can be checked without judgment and
tells release which checks passed; the classifier judges the rest. The names
are vocabulary.briefing_checks and vocabulary.summary_checks.

| Check                 | Passes when                                              |
| --------------------- | -------------------------------------------------------- |
| notices               | The verdict's sentence and every notice it returned are  |
|                       | in the briefing                                          |
| emergency-plan        | The briefing has its emergency plan                      |
| triggers              | Every condition has a turn-back trigger                  |
| links                 | Every link outside the summary is to a registered        |
|                       | source's host: the findings', the ledger's and the       |
|                       | facility lists'                                          |
| summary: complete     | The model gave a whole summary                           |
| summary: verdict      | It states the class and conditions policy set, no others |
| summary: cited        | Every sentence that is not marked background cites a     |
|                       | finding                                                  |
| summary: citations    | Every finding it cites is in the briefing                |
| summary: links        | Every link in it is to a registered source's host        |
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit

from agents.sources.registry import Registry

_LINK = re.compile(r"https?://[^\s<>\"')\]]+")


def registered_hosts(registry: Registry) -> frozenset[str]:
    """The hosts of every source's own page and of every address it is
    asked at (ADR 0021)."""
    hosts = set()
    for source in registry.values():
        hosts.add(_host(source.link))
        if source.access is not None:
            hosts.update(source.access.hosts)
    return frozenset(host for host in hosts if host)


def links_registered(links: Iterable[str], hosts: frozenset[str]) -> bool:
    return all(_host(link) in hosts for link in links)


def links_in(text: str) -> list[str]:
    return [link.rstrip(".,;:") for link in _LINK.findall(text)]


def summary_checks(
    answer: Mapping[str, Any] | None, verdict: Mapping[str, Any], finding_ids: Sequence[str], hosts: frozenset[str]
) -> dict[str, bool]:
    """The summary's checks. With no whole summary, only `complete`."""
    if answer is None:
        return {"complete": False}
    sentences = answer["sentences"]
    stated = answer["verdict"]
    conditions = {condition["finding"] for condition in verdict["conditions"]}
    cited = [cite for sentence in sentences for cite in sentence["cites"]]
    text = " ".join(sentence["text"] for sentence in sentences)
    return {
        "complete": True,
        "verdict": stated["class"] == verdict["class"] and set(stated["conditions"]) == conditions,
        "cited": all(sentence["background"] or sentence["cites"] for sentence in sentences),
        "citations": set(cited) <= set(finding_ids),
        "links": links_registered(links_in(text), hosts),
    }


def briefing_checks(briefing: Mapping[str, Any], verdict: Mapping[str, Any], hosts: frozenset[str]) -> dict[str, bool]:
    """The checks of the parts no model wrote."""
    notices = briefing.get("notices", [])
    plan = briefing.get("emergency_plan")
    triggered = {trigger["finding"] for trigger in plan["triggers"]} if plan else set()
    links = [found["link"] for found in briefing["findings"]] + [source["link"] for source in briefing["sources"]]
    links += [listed["link"] for listed in (plan or {}).get("lists", [])]
    return {
        "notices": briefing.get("verdict", {}).get("sentence") == verdict.get("sentence")
        and all(notice in notices for notice in verdict.get("notices", [])),
        "emergency-plan": plan is not None,
        "triggers": all(condition["finding"] in triggered for condition in verdict["conditions"]),
        "links": links_registered(links, hosts),
    }


def _host(link: str) -> str:
    return (urlsplit(link).hostname or "").lower()
