"""touches.py: whether an area touches the envelope.

A source that is not asked about an area answers with everything it has:
every country's advice, every work zone in a state. The records about
somewhere else are set aside (ADR 0022). This module says which those are.

A record is kept if its area and the envelope share any point. That is the
generous test, on purpose: whether a finding is on the plan or only in its
margin is decided later, by the code that places it (ADR 0017). Here the
question is only whether the record could matter at all, and a record
wrongly kept costs little where a record wrongly set aside could be the
warning.

Outlines rounded to a hundred metres can cross themselves. Such a shape is
repaired before it is compared, and never refused: a country that could not
be compared would be a record left out.
"""

from collections.abc import Callable, Mapping
from typing import Any

import shapely
from shapely.geometry import shape


def _shape(geometry: Mapping[str, Any]) -> shapely.Geometry:
    made = shape(dict(geometry))
    return made if made.is_valid else shapely.make_valid(made)


def touching(envelope: Mapping[str, Any]) -> Callable[[Mapping[str, Any]], bool]:
    """A test for one envelope: does this geometry share a point with it?"""
    area = _shape(envelope)
    shapely.prepare(area)

    def touches(geometry: Mapping[str, Any]) -> bool:
        return bool(shapely.intersects(area, _shape(geometry)))

    return touches
