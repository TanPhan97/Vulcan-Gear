"""Worm wheel that embraces its worm: the exact envelope of the worm in planes at right angles to the wheel.

In the plane at height h from the middle the turning worm is a rack that moves along Y; the wheel rolls on it
with its pitch circle. The hob is the worm with tips that are longer by the clearance.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import cached_property

import numpy as np

from .curves import Point, Segment, Spline, area, polar, rotated
from .gear import Gear, flatten_fine

ROOT, FLANK, LAND = 9, 11, 5  # points of a section; the same number in all of them


def _spread(pts: list[Point], n: int = 17) -> list[Point]:
    """`n` points along the curve, closer together at its start, where it bends most."""
    p = np.asarray(pts)
    s = np.concatenate(([0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))))
    t = s[-1] * np.linspace(0, 1, n) ** 1.5
    return [(float(x), float(y)) for x, y in zip(np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1]), strict=True)]


@dataclass
class ThroatedWheel(Gear):
    """z = 0...width as for every gear; the middle plane is the one of the worm."""

    worm_gear: Gear | None = None
    a: float = 0.0  # centre distance
    hob: float = 0.0  # tip radius of the hob
    outer: float = 0.0  # largest radius
    _sections: dict[float, list[Point]] = field(default_factory=dict, repr=False, compare=False)

    @property
    def throat(self) -> float:
        """Radius of the groove around the worm."""
        return self.a - self.ra

    @property
    def reach(self) -> float:
        return self.outer

    @property
    def chamfer(self) -> float:
        return 0.0

    def tip(self, z: float) -> float:
        h = z - self.spec.width / 2
        if abs(h) >= self.throat:
            return self.outer
        return min(self.a - math.sqrt(self.throat**2 - h * h), self.outer)

    def _side(self, z: float, sign: int, top: float) -> list[Point]:
        """One side of the space, from the middle of the root to radius `top`; (angle, radius)."""
        worm = self.worm_gear
        assert worm and worm.space
        h, k, r2 = z - self.spec.width / 2, worm.twist, self.r
        u0 = math.sqrt(self.hob**2 - h * h)
        low = max(worm.rf - 0.6 * worm.mn, abs(h) * 1.0001, 0.05 * worm.mn)
        u1 = math.sqrt(low * low - h * h)
        u = np.linspace(u0, u1, 80)

        def flank(u: np.ndarray) -> np.ndarray:
            rho = np.hypot(u, h)
            rb = worm.rb
            roll = np.arccos(np.clip(rb / np.maximum(rho, rb), -1, 1))
            half = math.pi / worm.z - (worm.space.flank.base + np.tan(roll) - roll)
            return (np.arctan2(h, u) - sign * half * math.copysign(1, k)) / k

        y = flank(u)
        e = 1e-6 * self.hob
        slope = (flank(u + e) - flank(u - e)) / (2 * e)
        used = np.abs(slope) > 1e-9  # below the base circle the worm has no flank
        u, y, slope = u[used], y[used], slope[used]
        s = (self.a - u - r2) / slope - y

        def turned(x: np.ndarray | float, y: np.ndarray, s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            """Angle and radius in the wheel; `sign` makes both sides grow away from the middle."""
            return np.arctan2(y, x) - s / r2, np.hypot(x, y)

        fa, fr = turned(self.a - u, y + s, s)
        way = -sign
        fa = fa * way
        corner = np.linspace(-y[0], s[0], 60)  # the tip corner of the hob, from the deepest place on
        ca, cr = turned(self.a - u0, y[0] + corner, corner)
        ca = ca * way
        order = np.argsort(fr)
        fr, fa = fr[order], fa[order]

        def limit(r: np.ndarray, own: np.ndarray | None = None) -> np.ndarray:
            by_flank = np.where(r >= fr[0], np.interp(r, fr, fa), -np.inf)
            by_corner = np.interp(r, cr, ca, right=-np.inf) if np.all(np.diff(cr) >= 0) else np.full_like(r, -np.inf)
            out = np.maximum(by_flank, by_corner)
            return out if own is None else np.maximum(out, own)

        t = np.linspace(0, 1, ROOT) ** 0.8
        n = t * (len(corner) - 1)
        rr, ra = np.interp(n, range(len(cr)), cr), np.interp(n, range(len(ca)), ca)
        join = float(rr[-1])
        out = [(float(q), float(r)) for r, q in zip(rr, limit(rr, ra), strict=True)]
        rows = join + (max(top, join * 1.0001) - join) * np.linspace(0, 1, FLANK)[1:]
        out += [(float(q), float(r)) for r, q in zip(rows, limit(rows), strict=True)]
        return out

    def _space(self, z: float, top: float) -> tuple[list[Point], list[Point]]:
        """Right and left side, from the root up, as points around +Y."""
        right, left = self._side(z, 1, top), self._side(z, -1, top)
        return ([polar(r, math.pi / 2 - a) for a, r in right], [polar(r, math.pi / 2 + a) for a, r in left])

    def one_pitch(self, z: float) -> list[Point]:
        """A tooth space and the tip land behind it, counter-clockwise."""
        z = round(z, 6)
        if z not in self._sections:
            top = self.tip(z)
            right, left = self._space(z, top)
            a, b = (math.atan2(p[1], p[0]) for p in (left[-1], right[-1]))
            b += 2 * math.pi / self.z
            land = [polar(top, a + (b - a) * i / LAND) for i in range(1, LAND)]
            self._sections[z] = [*reversed(right), *left, *land]
        return self._sections[z]

    def loop_at(self, z: float) -> list[Point]:
        one = self.one_pitch(z)
        return [p for i in range(self.z) for p in rotated(one, 2 * math.pi * i / self.z)]

    def _teeth_loop(self) -> list[Point]:
        return self.loop_at(self.spec.width / 2)

    @cached_property
    def land(self) -> float:
        """Smallest width of a tooth tip over the whole face."""
        best = math.inf
        for i in range(5):
            z = self.spec.width * i / 4
            one = self.one_pitch(z)
            b, a = one[0], one[-LAND]
            gap = 2 * math.pi / self.z + math.atan2(b[1], b[0]) - math.atan2(a[1], a[0])
            best = min(best, gap * self.tip(z))
        return best

    @property
    def tip_thickness(self) -> float:
        return self.land

    def levels(self, n: int) -> list[float]:
        """Heights for `n` pieces, with the places where the throat meets the outside."""
        w = self.spec.width
        zs = {round(w * i / n, 6) for i in range(n + 1)}
        reach = self.a - self.outer
        if reach < self.throat:
            h = math.sqrt(self.throat**2 - reach * reach)
            if h < w / 2 - 1e-3 * w:
                zs |= {round(w / 2 - h, 6), round(w / 2 + h, 6)}
        return sorted(zs)

    def sections(self) -> list[tuple[float, list[Segment]]]:
        """Closed profiles of one tooth space for the lofted cut, a little beyond both faces."""
        w, over = self.spec.width, 0.03 * self.spec.width
        n = 8
        out = []
        for i in range(n + 1):
            z = -over + (w + 2 * over) * i / n
            right, left = self._space(z, self.outer + 0.1 * self.mn)
            floor = Spline((right[0], polar(math.hypot(*right[0]), (math.atan2(right[0][1], right[0][0])
                            + math.atan2(left[0][1], left[0][0])) / 2), left[0]))
            r = self.outer + 0.1 * self.mn
            mid = polar(r, (math.atan2(right[-1][1], right[-1][0]) + math.atan2(left[-1][1], left[-1][0])) / 2)
            # one curve for each side: the fillet comes and goes over the width, a loft needs equal pieces
            out.append((z, [Spline(tuple(reversed(_spread(right)))), floor, Spline(tuple(_spread(left))),
                            Spline((left[-1], mid, right[-1]))]))
        return out

    def volume(self) -> float:
        zs = self.levels(8 * max(self.detail, 2))
        hole = area(flatten_fine(self.bore)) if self.bore else 0.0
        hole += sum(math.pi * h.r**2 for h in self.holes)  # type: ignore[union-attr]

        def at(z: float) -> float:
            one = self.one_pitch(z)
            end = rotated(one[:1], 2 * math.pi / self.z)
            pts = [*one, *end]
            return self.z * sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:], strict=False)) / 2 - hole

        v = sum((b - a) / 6 * (at(a) + 4 * at((a + b) / 2) + at(b)) for a, b in zip(zs, zs[1:], strict=False))
        return v + ((math.pi * self.hub[0] ** 2 / 4 - self.bore_area()) * self.hub[1] if self.hub else 0.0)
