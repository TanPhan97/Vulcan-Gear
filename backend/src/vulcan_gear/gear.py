"""One gear: its section, its body and the numbers that belong to it alone.

Frame of a part: gear axis = Z through the origin, front face at z = 0, tooth space 0 centred on +Y.
A rack lies along X with its reference line at y = 0, teeth upwards, tooth space 0 at x = 0.
A bevel gear has its large pitch circle at z = 0 and its apex at +Z.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

from .bevel import Bevel
from .curves import Arc, Line, Point, Segment, area, flatten, polar, rotated
from .model import GearSpec
from .shapes import bore, bore_reach
from .tooth import Cutter, Space, inv, inverse_inv, rack_space

Shape = Literal["external", "internal", "rack", "bevel", "pulley", "sprocket", "carrier"]


@dataclass
class Gear:
    index: int  # of the part, from 1
    shape: Shape
    spec: GearSpec
    mn: float
    alpha: float
    beta: float
    x: float
    ra: float  # rack: height of the tip above the reference line
    rf: float  # rack: height of the root (negative)
    twist: float  # radians per mm of width, > 0 = right hand; rack: shift in mm per mm
    space: Space | None = None
    cutter: Cutter | None = None
    detail: int = 1
    herringbone: bool = False  # the second half of the width is the mirror image of the first
    worm: bool = False
    bevel: Bevel | None = None
    _outline: tuple[tuple[float, ...], list[Point]] | None = field(default=None, repr=False, compare=False)

    @property
    def outside(self) -> bool:
        """A cylinder with teeth around it."""
        return self.shape not in ("internal", "rack", "bevel")

    @property
    def z(self) -> int:
        return self.spec.teeth

    @property
    def r(self) -> float:
        return self.z * self.mn / math.cos(self.beta) / 2

    @property
    def rb(self) -> float:
        return self.r * math.cos(self.alpha_t)

    @property
    def alpha_t(self) -> float:
        return math.atan(math.tan(self.alpha) / math.cos(self.beta))

    @property
    def pitch(self) -> float:  # transverse
        return math.pi * self.mn / math.cos(self.beta)

    @property
    def ends(self) -> tuple[float, float]:
        """Both faces of the body, without the hub."""
        return 0.0, self.spec.width

    @property
    def discs(self) -> list[tuple[float, float, float, float, float, int]]:
        """Round pieces next to the teeth (drives.py): x, y, radius, from z, to z, and what goes
        through them (0 nothing, 1 the bore, 2 the lightening holes too)."""
        return []

    @property
    def relief(self) -> list[Point]:
        """Teeth that get lower towards both faces: depth below the face, largest radius there."""
        return []

    @property
    def reach(self) -> float:
        """Radius of everything that turns."""
        return max([self.rim_radius if self.shape == "internal" else self.ra, *(d[2] for d in self.discs)])

    @property
    def length(self) -> tuple[float, float]:
        """z of both ends, with the hub and all other pieces."""
        a, b = self.ends
        if self.discs:
            return min(a, *(d[3] for d in self.discs)), max(b, *(d[4] for d in self.discs))
        return a, b + (self.hub[1] if self.hub else 0.0)

    def tip(self, z: float) -> float:
        """Tip radius at height z."""
        _ = z
        return self.ra

    def loop_at(self, z: float) -> list[Point]:
        """Toothed outline at height z."""
        a = self.turned(z)
        return rotated(self.teeth_loop(), a) if a else self.teeth_loop()

    @property
    def rim_radius(self) -> float:
        return self.rf + self.spec.rim

    def turned(self, h: float) -> float:
        """Angle (rack: shift) of the section at height h."""
        return self.twist * (min(h, self.spec.width - h) if self.herringbone else h)

    @property
    def thickness(self) -> float:
        """Transverse at the reference circle: of a tooth, or of a tooth space of a ring gear."""
        assert self.space
        base = self.space.flank.base
        if self.shape == "internal":
            return 2 * self.r * (base - inv(self.alpha_t))
        return 2 * self.r * (math.pi / self.z - base - inv(self.alpha_t))

    @property
    def tip_thickness(self) -> float:
        """Transverse, along the tip circle or line."""
        if self.shape == "rack":
            assert self.cutter
            w = (self.cutter.w0 + self.ra * self.cutter.tan) / math.cos(self.beta)
            return self.pitch - 2 * w
        assert self.space
        return 2 * self.ra * (math.pi / self.z - self.space.flank.angle(self.ra))

    @property
    def bore(self) -> list[Segment]:
        return bore(self.spec) if self.shape not in ("internal", "rack") else []

    @property
    def hub(self) -> tuple[float, float] | None:
        """Diameter and length."""
        s = self.spec
        if self.shape in ("internal", "rack") or not s.hub_diameter or not s.hub_length:
            return None
        return (s.hub_diameter, s.hub_length) if s.hub_diameter / 2 > bore_reach(s) else None

    @property
    def holes(self) -> list[Segment]:
        """Lightening holes, full circles; empty when they do not fit."""
        s = self.spec
        if not self.outside or not s.holes or not s.hole_diameter:
            return []
        inside = max(bore_reach(s), self.hub[0] / 2 if self.hub else 0)
        c, r = (s.hole_circle or inside + self.rf) / 2, s.hole_diameter / 2
        apart = 2 * c * math.sin(math.pi / s.holes) if s.holes > 1 else math.inf
        if c - r <= inside or c + r >= self.rf or apart <= 2 * r:
            return []
        return [Arc(polar(c, math.pi / 2 + 2 * math.pi * i / s.holes), r, 0, 2 * math.pi) for i in range(s.holes)]

    @property
    def chamfer(self) -> float:
        """Never more than half of the width or 90 % of the tooth height."""
        if self.shape in ("rack", "bevel"):
            return 0.0
        return min(self.spec.chamfer, 0.45 * self.spec.width, 0.9 * abs(self.ra - self.rf))

    # --- one tooth space -------------------------------------------------------------------------

    def cut(self) -> list[Segment]:
        """Closed loop of one tooth space, a little longer than the teeth: the SOLIDWORKS cut."""
        over = 0.1 * self.mn
        if self.bevel:
            return self.bevel.cut()
        if self.shape == "rack":
            assert self.cutter
            chain = rack_space(self.cutter, math.cos(self.beta), self.ra + over)
            return [*chain, Line(chain[-1].b, chain[0].a)]
        assert self.space
        r = self.ra + over if self.outside else self.ra - over
        a = self.space.flank.angle(r)
        return [*self.space.chain(r), Arc((0, 0), r, math.pi / 2 + a, math.pi / 2 - a)]

    # --- whole section ---------------------------------------------------------------------------

    def teeth_loop(self) -> list[Point]:
        """Toothed outline, counter-clockwise. Asked for many times and kept: not to be changed."""
        now = (self.ra, self.rf, self.detail)
        if self._outline is None or self._outline[0] != now:
            self._outline = now, self._teeth_loop()
        return self._outline[1]

    def _teeth_loop(self) -> list[Point]:
        if self.shape == "rack":
            assert self.cutter
            one = flatten(rack_space(self.cutter, math.cos(self.beta), self.ra))  # right to left
            x0, x1 = self.rack_ends()
            bottom = self.rf - self.spec.rim
            top = [(x + i * self.pitch, y) for i in reversed(self.rack_spaces()) for x, y in one]
            return [(x0, bottom), (x1, bottom), (x1, self.ra), *top, (x0, self.ra)]
        assert self.space
        one = flatten(self.space.chain(self.ra), math.radians(5 / self.detail))
        half = math.pi / self.z
        a = self.space.flank.angle(self.ra)
        tip = Arc((0, 0), self.ra, math.pi / 2 + a, math.pi / 2 + 2 * half - a)
        one += tip.flat(max(2 * half / 6, math.radians(1)) / self.detail)[1:-1]
        return [p for i in range(self.z) for p in rotated(one, 2 * half * i)]

    def rack_spaces(self) -> range:
        n = self.z
        return range(-(n // 2), n - n // 2)

    def rack_ends(self) -> tuple[float, float]:
        s = self.rack_spaces()
        return (s[0] - 0.5) * self.pitch, (s[-1] + 0.5) * self.pitch

    def area(self, chamfered: float = 0.0) -> float:
        """Transverse section without the hub, mm2; `chamfered`: how much the tips are cut back."""
        loop = self.teeth_loop()
        if chamfered:
            limit = self.ra - chamfered if self.outside else self.ra + chamfered
            loop = [clamp(p, limit, self.outside) for p in loop]
        a = area(loop)
        if self.shape == "internal":
            return math.pi * self.rim_radius**2 - a
        return a - self.bore_area() - sum(math.pi * h.r**2 for h in self.holes if isinstance(h, Arc))

    def bore_area(self) -> float:
        return area(flatten_fine(self.bore)) if self.bore else 0.0

    def volume(self) -> float:
        if self.bevel:
            z0, z1 = self.bevel.faces
            v = self.bevel.volume(self.detail) - self.bore_area() * (z1 - z0)
        else:
            c, n = self.chamfer, 8
            holes = sum(math.pi * h.r**2 for h in self.holes if isinstance(h, Arc))
            through = (0.0, self.bore_area(), self.bore_area() + holes)
            v = sum((math.pi * r * r - through[kind]) * (b - a) for _, _, r, a, b, kind in self.discs)
            v += self.area() * (self.spec.width - 2 * c)
            if c:  # Simpson over the height of the chamfer, twice
                f = [self.area(c * (1 - i / n)) for i in range(n + 1)]
                v += 2 * c / (3 * n) * (f[0] + f[-1] + 4 * sum(f[1:-1:2]) + 2 * sum(f[2:-1:2]))
        if self.hub and not self.discs:  # there it is one of them
            v += (math.pi * self.hub[0] ** 2 / 4 - self.bore_area()) * self.hub[1]
        return v


def clamp(p: Point, limit: float, outside: bool) -> Point:
    """Moves a point beyond the circle `limit` radially onto it."""
    r = math.hypot(*p)
    return (p[0] * limit / r, p[1] * limit / r) if (r > limit) == outside and r else p


def flatten_fine(chain: list[Segment]) -> list[Point]:
    out: list[Point] = []
    for s in chain:
        out += (s.flat(math.radians(0.5)) if isinstance(s, Arc) else s.flat())[:-1]
    return out


def span(g: Gear, thinner: float = 0.0) -> tuple[int, float] | None:
    """Base tangent length W over k teeth, measured near the middle of the tooth height.
    `thinner`: allowance of the normal tooth thickness, mm."""
    if g.shape != "external" or not g.space or g.worm:
        return None
    best = None
    bb = math.asin(math.sin(g.beta) * math.cos(g.alpha))  # base helix
    for k in range(1, g.z // 2 + 2):
        # transverse: k-1 base pitches and the tooth thickness at the base circle
        w = (k - 1) * g.pitch * math.cos(g.alpha_t) + 2 * g.rb * (g.thickness / (2 * g.r) + inv(g.alpha_t))
        w *= math.cos(bb)
        q = math.hypot(g.rb, w * math.cos(bb) / 2)
        face = g.spec.width / (2 if g.herringbone else 1)
        if g.space.r_form < q < g.ra and w * math.sin(bb) <= face:
            off = abs(q - (g.r + g.x * g.mn))
            if best is None or off < best[0]:
                best = off, k, w + thinner * math.cos(g.alpha)
    return (best[1], best[2]) if best else None


def over_pins(g: Gear, pin: float = 0.0, thinner: float = 0.0) -> tuple[float, float] | None:
    """Pin diameter and the measurement over two pins (ring gear: between them)."""
    if g.shape not in ("external", "internal") or g.worm or not g.space:
        return None
    ring = g.shape == "internal"
    pin = pin or (1.68 if ring else 1.728) * g.mn
    arc = pin / (g.mn * g.z * math.cos(g.alpha))
    st = g.thickness / (2 * g.r)
    change = thinner / math.cos(g.beta) / (2 * g.r)
    v = inv(g.alpha_t) + (st - change - arc if ring else st + change + arc - math.pi / g.z)
    if not 0 < v < 50:  # the pin falls to the ground, or is far bigger than the gear
        return None
    c = 2 * g.rb / math.cos(inverse_inv(v))  # diameter of the circle of the pin centres
    c *= math.cos(math.pi / 2 / g.z) if g.z % 2 else 1
    return (pin, c - pin) if ring else (pin, c + pin)
