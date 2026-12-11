"""test_finding_schema.py: a candidate is a finding, less where it stands.

The finding schema describes a finding twice: whole, and as the "candidate"
an adapter returns before the finding is placed in the envelope (ADR 0022).
scripts/check-schemas.py proves each form on its examples. It cannot see that
the two forms are one description. These tests do: a field added to the
finding and forgotten in the candidate fails here.
"""

import json
from pathlib import Path
from typing import Any

import pytest

# What placing a candidate adds (ADR 0017).
PLACEMENT = {"relation", "meets"}


@pytest.fixture(scope="module")
def finding(repository: Path) -> dict[str, Any]:
    path = repository / "app" / "schemas" / "finding" / "finding.v1.schema.json"
    schema: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return schema


def test_a_candidate_has_every_part_of_a_finding_but_its_placement(finding: dict[str, Any]) -> None:
    candidate = finding["$defs"]["candidate"]
    assert set(candidate["properties"]) == set(finding["properties"]) - PLACEMENT
    assert set(finding["properties"]) >= PLACEMENT


def test_each_part_of_a_candidate_is_the_findings_own(finding: dict[str, Any]) -> None:
    candidate = finding["$defs"]["candidate"]
    assert candidate["properties"] == {name: {"$ref": f"#/properties/{name}"} for name in candidate["properties"]}


def test_a_candidate_requires_what_a_finding_requires_but_its_placement(finding: dict[str, Any]) -> None:
    candidate = finding["$defs"]["candidate"]
    assert set(candidate["required"]) == set(finding["required"]) - PLACEMENT
    assert set(finding["required"]) >= PLACEMENT


def test_the_same_rules_bind_both(finding: dict[str, Any]) -> None:
    candidate = finding["$defs"]["candidate"]
    assert finding["allOf"], "the finding has no rule to share"
    assert candidate["allOf"] == finding["allOf"]
    assert all(set(rule) == {"$ref"} for rule in finding["allOf"])


def test_a_candidate_is_closed(finding: dict[str, Any]) -> None:
    """Otherwise a candidate that carries a relation would pass, and the
    adapter would have said where a record stands against a plan."""
    assert finding["$defs"]["candidate"]["additionalProperties"] is False
