"""Plane curves in mm. One description serves the 3D preview (flattened) and the SOLIDWORKS sketch."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

Point = tuple[float, float]


def polar(r: float, a: float) -> Point:
    return r * math.cos(a), r * math.sin(a)


@dataclass(frozen=True)
class Line:
    a: Point
    b: Point

    def flat(self) -> list[Point]:
        return [self.a, self.b]


@dataclass(frozen=True)
class Arc:
    """From angle a0 to a1 (radians); counter-clockwise when a1 > a0."""

    c: Point
    r: float
    a0: float
    a1: float

    def at(self, a: float) -> Point:
        return self.c[0] + self.r * math.cos(a), self.c[1] + self.r * math.sin(a)

    @property
    def a(self) -> Point:
        return self.at(self.a0)

    @property
    def b(self) -> Point:
        return self.at(self.a1)

    def flat(self, step: float = math.radians(5)) -> list[Point]:
        n = max(1, math.ceil(abs(self.a1 - self.a0) / step))
        return [self.at(self.a0 + (self.a1 - self.a0) * i / n) for i in range(n + 1)]


@dataclass(frozen=True)
class Spline:
    """Smooth curve through the points."""

    pts: tuple[Point, ...]

    @property
    def a(self) -> Point:
        return self.pts[0]

    @property
    def b(self) -> Point:
        return self.pts[-1]

    def flat(self) -> list[Point]:
        return list(self.pts)


Segment = Line | Arc | Spline


def mirrored(s: Segment) -> Segment:
    """Mirrored about the Y axis and reversed, so that a chain goes on on the other side."""
    if isinstance(s, Line):
        return Line((-s.b[0], s.b[1]), (-s.a[0], s.a[1]))
    if isinstance(s, Arc):
        return Arc((-s.c[0], s.c[1]), s.r, math.pi - s.a1, math.pi - s.a0)
    return Spline(tuple((-x, y) for x, y in reversed(s.pts)))


def rotated(pts: Iterable[Point], a: float) -> list[Point]:
    c, s = math.cos(a), math.sin(a)
    return [(x * c - y * s, x * s + y * c) for x, y in pts]


def flatten(chain: Iterable[Segment], step: float = math.radians(5)) -> list[Point]:
    """Polyline of a connected chain, without the points that two segments share."""
    out: list[Point] = []
    for s in chain:
        pts = s.flat(step) if isinstance(s, Arc) else s.flat()
        if out and math.dist(out[-1], pts[0]) < 1e-7:
            pts = pts[1:]
        out += pts
    return out


def area(loop: list[Point]) -> float:
    return sum(
        a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1], strict=True)
    ) / 2
