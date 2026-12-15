"""stamp.py: when a pack stops being reliable, said the same way in every
file (ADR 0037). Old packs will be relied on past their date; the stamp is
the only defence, so the first thing a reader sees is to check again.
"""

import datetime
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

CHECK_AGAIN = "Check again before you go."

# The basemap and the routes are OpenStreetMap data (ADR 0024, 0036).
OSM = "© OpenStreetMap contributors"
OSM_LICENCE = "https://www.openstreetmap.org/copyright"


@dataclass(frozen=True, slots=True)
class Stamp:
    generated: str
    valid_until: str | None
    digest: str
    packed: str

    def lines(self) -> list[str]:
        """The stamp in words, first line first."""
        until = (
            f"Stops being reliable at {self.valid_until} (UTC)."
            if self.valid_until
            else "It gives no time it stays reliable until, because no plan was assessed."
        )
        return [
            CHECK_AGAIN,
            f"Briefing made at {self.generated} (UTC). {until}",
            f"Policy {self.digest}. Pack made at {self.packed} (UTC).",
        ]

    def text(self) -> str:
        return " ".join(self.lines())

    def fields(self) -> dict[str, str]:
        """The stamp as metadata."""
        found = {"check": CHECK_AGAIN, "generated": self.generated, "policy": self.digest, "packed": self.packed}
        if self.valid_until:
            found["valid_until"] = self.valid_until
        return found


def stamp(briefing: Mapping[str, Any], packed: datetime.datetime) -> Stamp:
    return Stamp(
        generated=briefing["generated"],
        valid_until=briefing.get("valid_until"),
        digest=briefing["provenance"]["policy"]["digest"],
        packed=packed.astimezone(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
