"""extraction.py: the checks on what a model reads from a source's words
(ADR 0023).

Some records hold a warning only in prose. A model may read that prose, and
the prose may be hostile. So nothing the model returns is a finding until
code has checked it here. No model is called in this module: it is given the
document, the record it came from and the model's answer.

The model gives the least it can: a quote, and the kind, category, levels
and response it reads there. Code writes the rest from the record the text
belongs to:

| Part                              | From                                |
| --------------------------------- | ----------------------------------- |
| quote, kind, category, severity,  | The model                           |
| urgency, certainty, response      |                                     |
| source, domain, area, times,      | The record, as code mapped it. So   |
| headline, link, evidence          | text cannot move a warning, end it  |
|                                   | early, or send a reader elsewhere   |
| id                                | The record's, and the place of the  |
|                                   | finding in the model's answer       |
| method                            | Always "extracted"                  |

A finding is rejected, and counted, for one of these reasons:

  not-a-finding   it is not a candidate by the finding schema
  baseline        it is of kind baseline, which only a count makes (ADR 0025)
  quote-short     the quote has too few characters or words to anchor anything
  quote-absent    the quote is not one unbroken run of the document

The reasons are fixed names and never hold the text.

Extraction only adds. `added` joins the findings to the source's answer
and has no way to change one that is there, or to say whether the source
answered (ADR 0022).
"""

import dataclasses
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from agents.sources.answer import Answer

# The least a quote may be, so that one common word cannot anchor a finding.
# Provisional, and the project owner's to set (ADR 0023).
MIN_CHARACTERS = 24
MIN_WORDS = 3

# What the finding schema calls a finding that is not yet placed.
CANDIDATE = "urn:gonogo:schema:finding:v1#/$defs/candidate"

NOT_A_FINDING = "not-a-finding"
BASELINE = "baseline"
QUOTE_SHORT = "quote-short"
QUOTE_ABSENT = "quote-absent"

# What the model gives, and what the record gives.
_READ = ("kind", "category", "severity", "urgency", "certainty", "response", "quote")
_RECORD = ("source", "domain", "area", "issued", "effective", "expires", "fetched", "headline", "link", "evidence")

# Where a document departs from a schema: Documents.faults (graph/services.py).
type Faults = Callable[[str, Any], Sequence[str]]


@dataclass(frozen=True, slots=True)
class Extracted:
    """What one document gave: the findings that passed, and why each of the
    others did not, in the order of the model's answer."""

    findings: tuple[Mapping[str, Any], ...]
    rejected: tuple[str, ...]


def checked(document: str, record: Mapping[str, Any], given: Sequence[Any], faults: Faults) -> Extracted:
    """The findings a model read from one document, checked.

    `document` is the text exactly as the model was given it. `record` is the
    candidate code made of the record the text belongs to. `given` is the
    list of findings in the model's answer.
    """
    if record.get("method") != "mapped":
        raise ValueError("a document belongs to a record that code mapped")
    findings: list[Mapping[str, Any]] = []
    rejected: list[str] = []
    for number, one in enumerate(given, 1):
        candidate = _candidate(record, one, number)
        reason = _fault(document, candidate, faults)
        if candidate is None or reason is not None:
            rejected.append(reason or NOT_A_FINDING)
        else:
            findings.append(candidate)
    return Extracted(findings=tuple(findings), rejected=tuple(rejected))


def added(answer: Answer, extracted: Sequence[Extracted]) -> Answer:
    """A source's answer with what was read from its words after what code
    mapped, and the rejections counted. Everything else in it stands."""
    if not extracted:
        return answer
    if not answer.reached or answer.nothing:
        raise ValueError("a source that gave no record has no words to read")
    findings = (*answer.findings, *(found for one in extracted for found in one.findings))
    identifiers = [found["id"] for found in findings]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("two findings have one id: a document was read twice")
    return dataclasses.replace(
        answer,
        findings=findings,
        rejected=(*answer.rejected, *(reason for one in extracted for reason in one.rejected)),
    )


def _candidate(record: Mapping[str, Any], one: Any, number: int) -> dict[str, Any] | None:
    """The model's part and the record's, as one candidate. None if the model
    gave a part that is not its to give, or left one out."""
    if not isinstance(one, Mapping) or set(one) != set(_READ):
        return None
    return {
        "id": f"{record['id']}-read-{number}",
        **{part: record[part] for part in _RECORD if part in record},
        **{part: one[part] for part in _READ},
        "method": "extracted",
    }


def _fault(document: str, candidate: Mapping[str, Any] | None, faults: Faults) -> str | None:
    """Why the candidate is rejected, or None."""
    if candidate is None or faults(CANDIDATE, candidate):
        return NOT_A_FINDING
    if candidate["kind"] == "baseline":
        return BASELINE
    quote = candidate["quote"]
    # Runs of spaces count once, so blank space cannot make a quote long.
    words = quote.split()
    if len(" ".join(words)) < MIN_CHARACTERS or sum(any(map(str.isalnum, word)) for word in words) < MIN_WORDS:
        return QUOTE_SHORT
    # Character for character: no case, space or mark is forgiven.
    if quote not in document:
        return QUOTE_ABSENT
    return None
