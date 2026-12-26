"""Everything of a gear part that is not a tooth: bore, keyway, D flat."""

from __future__ import annotations

import math

from .curves import Arc, Line, Segment, polar
from .model import GearSpec, keyway
from .tooth import GearError

UP = math.pi / 2


def bore(spec: GearSpec) -> list[Segment]:
    """Closed counter-clockwise loop; empty when there is no bore."""
    if spec.bore_type == "none" or spec.bore <= 0:
        return []
    r = spec.bore / 2
    if spec.bore_type == "keyway":
        b, t = keyway(spec)
        if b >= spec.bore:
            raise GearError("The keyway is wider than the bore")
        half = math.asin(b / 2 / r)
        top = r + t
        p, q = polar(r, UP + half), polar(r, UP - half)
        return [
            Arc((0, 0), r, UP + half, UP - half + 2 * math.pi),
            Line(q, (b / 2, top)), Line((b / 2, top), (-b / 2, top)), Line((-b / 2, top), p),
        ]  # fmt: skip
    if spec.bore_type == "dcut":
        y = (spec.flat or 0.9 * spec.bore) - r
        if not 0 < y < r:
            raise GearError("The D flat has to lie between the middle and the edge of the bore")
        half = math.acos(y / r)
        p, q = polar(r, UP + half), polar(r, UP - half)
        return [Arc((0, 0), r, UP + half, UP - half + 2 * math.pi), Line(q, p)]
    return [Arc((0, 0), r, 0, 2 * math.pi)]


def bore_reach(spec: GearSpec) -> float:
    """Largest distance of the bore outline from the axis."""
    if spec.bore_type == "none" or spec.bore <= 0:
        return 0.0
    if spec.bore_type == "keyway":
        b, t = keyway(spec)
        return math.hypot(spec.bore / 2 + t, b / 2)
    return spec.bore / 2
