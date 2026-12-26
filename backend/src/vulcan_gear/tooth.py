"""Tooth spaces in the transverse section.

Every space is symmetric about the +Y axis and described by its right half, from the tip to the
root. The external one is the exact envelope of a rack-type cutter with rounded tips: involute
flank and trochoidal root fillet, with the undercut of small gears. The ring gear has an involute
flank and a circular root fillet; the rack is the cutter profile itself.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .curves import Arc, Line, Point, Segment, Spline, mirrored

FLANK_POINTS = 12  # of a spline; `detail` multiplies them where a polyline has to be exact
FILLET_POINTS = 9


class GearError(ValueError):
    """The numbers make no gear. `text` is a template for the UI's translation, `vars` fills it."""

    def __init__(self, text: str, **values: float | int | str) -> None:
        super().__init__(text.format(**values))
        self.text = text
        self.vars = values


def inv(a: float) -> float:
    return math.tan(a) - a


def inverse_inv(value: float) -> float:
    """Angle whose involute function is `value` (>= 0)."""
    if value < 0:
        raise ValueError("involute function below 0")
    lo, hi = 0.0, math.radians(89)
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if inv(mid) < value else (lo, mid)
    return (lo + hi) / 2


@dataclass(frozen=True)
class Flank:
    """Right side of an involute space: angle from the space centre at radius r.

    sign +1: space of an external gear (gets wider outwards); -1: of a ring gear."""

    rb: float
    base: float  # angle at the base circle
    sign: int
    detail: int = 1

    def angle(self, r: float) -> float:
        a = math.acos(self.rb / r) if r > self.rb else 0.0
        return self.base + self.sign * inv(a)

    def at(self, r: float) -> Point:
        s = self.angle(r)
        return r * math.sin(s), r * math.cos(s)

    def curve(self, r0: float, r1: float) -> list[Segment]:
        """From radius r0 to r1; radial below the base circle, where no involute exists."""
        lo, hi = min(r0, r1), max(r0, r1)
        parts: list[Segment] = []
        if hi > self.rb:
            # equal steps of the roll angle = even spacing along the curve
            t0, t1 = (math.sqrt(max((r / self.rb) ** 2 - 1, 0)) for r in (max(lo, self.rb), hi))
            n = FLANK_POINTS * self.detail
            ts = [t0 + (t1 - t0) * i / (n - 1) for i in range(n)]
            parts.append(Spline(tuple(self.at(self.rb * math.hypot(1, t)) for t in ts)))
        if lo < self.rb - 1e-9:
            parts.insert(0, Line(self.at(lo), self.at(min(self.rb, hi))))
        return parts if r0 <= r1 else [_reversed(s) for s in reversed(parts)]


def _reversed(s: Segment) -> Segment:
    if isinstance(s, Line):
        return Line(s.b, s.a)
    if isinstance(s, Arc):
        return Arc(s.c, s.r, s.a1, s.a0)
    return Spline(tuple(reversed(s.pts)))


@dataclass(frozen=True)
class Space:
    """Round gear: `chain(r)` runs from the right flank at radius r over the root to the left one."""

    flank: Flank
    root: tuple[Segment, ...]  # right half, from the form radius to the space centre
    r_form: float  # the involute is used from here
    undercut: bool

    def chain(self, r: float) -> list[Segment]:
        right = [*self.flank.curve(r, self.r_form), *self.root]
        *sides, bottom = right
        assert isinstance(bottom, Arc)  # half of the root land; both halves make one arc
        land = Arc(bottom.c, bottom.r, bottom.a0, math.pi - bottom.a0)
        middle = [land] if land.a1 - land.a0 > 1e-6 else []
        return [*sides, *middle, *(mirrored(s) for s in reversed(sides))]


@dataclass(frozen=True)
class Cutter:
    """Tooth of the rack-type cutter in the normal section; y = 0 is its datum line, tip downwards."""

    w0: float  # half width at the datum line
    tan: float
    alpha: float
    depth: float
    rho: float
    xc: float  # centre of the tip rounding

    @classmethod
    def make(cls, mn: float, alpha: float, depth: float, rho: float, thinning: float) -> Cutter:
        """`thinning`: how much thinner the gear tooth gets (normal section), for backlash."""
        w0, tan = math.pi * mn / 4 + thinning / 2, math.tan(alpha)
        flat = w0 - depth * tan
        if flat <= 0:
            raise GearError("The dedendum is too deep for this pressure angle")
        rho = min(rho, flat / (1 / math.cos(alpha) - tan), depth / (1 - math.sin(alpha)))
        xc = max(w0 + (rho - depth) * tan - rho / math.cos(alpha), 0.0)
        return cls(w0, tan, alpha, depth, rho, xc)

    def tip(self, t: float) -> tuple[Point, Point]:
        """Point and normal on the rounding; t = 0 at the bottom, 90 deg - alpha at the flank."""
        n = math.sin(t), -math.cos(t)
        return (self.xc + self.rho * n[0], self.rho - self.depth + self.rho * n[1]), n

    @property
    def t_end(self) -> float:
        return math.pi / 2 - self.alpha


def external_space(z: int, mn: float, alpha: float, beta: float, x: float, ra: float,
                   cutter: Cutter, thinning: float, detail: int = 1) -> Space:
    """`thinning`: circumferential, in the transverse section."""
    cos_b = math.cos(beta)
    at = math.atan(math.tan(alpha) / cos_b)
    r = z * mn / cos_b / 2
    rb = r * math.cos(at)
    s = mn * (math.pi / 2 + 2 * x * math.tan(alpha)) / cos_b - thinning
    flank = Flank(rb, math.pi / z - s / (2 * r) - inv(at), +1, detail)

    def trochoid(t: float) -> tuple[float, float]:
        """Radius and angle from the space centre of the envelope of the cutter's rounded tip."""
        (px, py), (nx, ny) = cutter.tip(t)
        px, nx, py = px / cos_b, nx * cos_b, py + x * mn
        qx = py * nx / ny  # contact: the normal passes through the pitch point
        roll = (qx - px) / r  # turns clockwise = to the right in the gear
        return math.hypot(qx, r + py), math.atan2(qx, r + py) - roll

    n = 200
    ts = [cutter.t_end * i / n for i in range(n + 1)]
    t_end, undercut = cutter.t_end, False
    before: float | None = None
    for a, t in zip([0.0, *ts], ts, strict=False):
        rt, sigma = trochoid(t)
        # > 0: the fillet cuts into the involute, or below the base circle into its radial extension.
        # Both count for `before`: the crossing can lie right behind the base circle.
        gap = sigma - flank.angle(rt)
        if rt > rb and gap <= 0 and before is not None and before > 1e-9:
            lo, hi = a, t
            for _ in range(60):
                mid = (lo + hi) / 2
                rm, sm = trochoid(mid)
                lo, hi = (mid, hi) if sm > flank.angle(rm) else (lo, mid)
            t_end, undercut = lo, True
            break
        before = gap
    r_form = trochoid(t_end)[0]
    if r_form >= ra:
        raise GearError("The root fillet reaches the tooth tip: no involute is left")

    m = FILLET_POINTS * detail
    pts = [trochoid(t_end * i / (m - 1)) for i in range(m)]
    if undercut:
        pts[-1] = r_form, flank.angle(r_form)
    xy = [(q * math.sin(a), q * math.cos(a)) for q, a in pts]
    rf, land = pts[0]
    bottom = Arc((0, 0), rf, math.pi / 2 - max(land, 0.0), math.pi / 2)
    if math.dist(xy[0], xy[-1]) > 1e-6 * mn:
        root: tuple[Segment, ...] = (Spline(tuple(reversed(xy))), bottom)
    else:
        root = (bottom,)
    return Space(flank, root, r_form, undercut)


def internal_space(z: int, mn: float, alpha: float, beta: float, x: float, ra: float, rf: float,
                   rho: float, widening: float, detail: int = 1, reach: float = 0.0) -> Space:
    """Space of a ring gear (`ra` < `rf`); `widening`: circumferential, for backlash.

    `reach`: radius that the tips of the pinion come to; the rounding starts behind it."""
    cos_b = math.cos(beta)
    at = math.atan(math.tan(alpha) / cos_b)
    r = z * mn / cos_b / 2
    rb = r * math.cos(at)
    s = mn * (math.pi / 2 + 2 * x * math.tan(alpha)) / cos_b + widening
    flank = Flank(rb, s / (2 * r) + inv(at), -1, detail)
    if rf <= rb or flank.angle(rf) <= 0:
        raise GearError("The tooth spaces of the ring gear end in a point")

    def rounding(rho: float) -> tuple[float, Point]:
        """Radius of the tangent point on the flank, and the centre."""

        def centre(q: float) -> Point:
            a, sg = math.acos(min(rb / q, 1.0)), flank.angle(q)
            # unit normal into the space
            nx = -(math.cos(sg) + math.tan(a) * math.sin(sg)) * math.cos(a)
            ny = (math.sin(sg) - math.tan(a) * math.cos(sg)) * math.cos(a)
            p = flank.at(q)
            return p[0] + rho * nx, p[1] + rho * ny

        lo, hi = max(ra, rb), rf
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if math.hypot(*centre(mid)) < rf - rho else (lo, mid)
        return lo, centre(lo)

    rho = min(rho, (rf - max(ra, rb)) * 0.8)
    q, c = rounding(rho)
    reach = min(reach, rf - 0.02 * mn)

    def fits(q: float, c: Point) -> bool:
        return c[0] >= 0 and q >= reach

    if not fits(q, c):  # the largest rounding that still does
        lo, hi = 0.0, rho
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if fits(*rounding(mid)) else (lo, mid)
        rho = lo
        q, c = rounding(rho)
    land = math.atan2(c[1], c[0])
    bottom = Arc((0, 0), rf, land, math.pi / 2)
    if rho < 1e-6 * mn:
        return Space(flank, (Arc((0, 0), rf, math.pi / 2 - flank.angle(rf), math.pi / 2),), rf, False)
    p = flank.at(q)
    a0 = math.atan2(p[1] - c[1], p[0] - c[0])
    return Space(flank, (Arc(c, rho, a0, land), bottom), q, False)


def rack_space(cutter: Cutter, cos_b: float, top: float) -> list[Segment]:
    """Closed on the root side; from the right flank at height `top` to the left one."""

    def out(p: Point) -> Point:
        return p[0] / cos_b, p[1]

    pts = [out(cutter.tip(cutter.t_end * i / 8)[0]) for i in range(8, -1, -1)]
    side: list[Segment] = [Line(out((cutter.w0 + top * cutter.tan, top)), pts[0])]
    if cutter.rho > 0:
        side.append(Spline(tuple(pts)))
    end = pts[-1]
    land: list[Segment] = [Line(end, (-end[0], end[1]))] if end[0] > 1e-7 else []
    return [*side, *land, *(mirrored(s) for s in reversed(side))]


