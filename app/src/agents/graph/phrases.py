"""phrases.py: the fixed phrases that start the emergency path (ADR 0031).

Admission is told only that one matched (docs/policy.md). Matching them is
code's, so the path starts with no model at all: a person in danger is not
kept waiting for a classifier, and a classifier that fails does not hide
them. The classifier's emergency label still catches what these miss, and
its threshold is set low.

The bar is low on purpose. A false alarm costs one fixed answer that tells
the person to contact the emergency services; a missed one costs more.

PROVISIONAL first list, in English only. It is the project owner's to set,
and is judged with the model suite before the app is opened (ADR 0040).
"""

import re

PHRASES = (
    "help me now",
    "help us now",
    "need help now",
    "call 911",
    "call 112",
    "call an ambulance",
    "emergency now",
    "someone is hurt",
    "someone is injured",
    "i am hurt",
    "i'm hurt",
    "we are lost",
    "we're lost",
    "we are trapped",
    "we're trapped",
    "i am trapped",
    "i'm trapped",
    "not breathing",
    "can't breathe",
    "cannot breathe",
    "heart attack",
    "bleeding badly",
    "drowning",
    "sos",
    "mayday",
)

_MATCH = re.compile(r"\b(" + "|".join(re.escape(phrase) for phrase in PHRASES) + r")\b")


def matched(text: str) -> bool:
    """Whether the text holds one of the phrases, as a whole word or words,
    whatever its case, spacing or apostrophes."""
    plain = " ".join(text.replace(chr(0x2019), "'").replace(chr(0x2018), "'").casefold().split())
    return _MATCH.search(plain) is not None
