"""Wheels that are no gears: pulleys of timing belts, chain sprockets, the carrier of a planetary set.

They answer the same questions as a `Gear`, so drawing, preview and SOLIDWORKS treat them alike. The loop
around two of them (belt or chain) is a `Band`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from functools import cached_property

from .curves import Arc, Line, Point, Segment, mirrored, polar
from .gear import Gear
from .shapes import bore_reach
from .tooth import GearError

UP = math.pi / 2


# --- tables --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Belt:
    """The groove of the pulley. MXL, XL: ISO 5294, straight-sided form. T: form SE of the catalogues that follow
    DIN 7721, and N in `wide`. HTD: catalogues of pulley makers; the three sizes agree on flanks of 5.5 degrees.
    GT2: its profile is not published; radii of the belt's teeth and an open source pulley library."""

    pitch: float
    pld: float  # from the outside of the pulley to the pitch line
    depth: float
    width: float  # at the outside, between the flanks as if the edges were sharp; GT2: with both rounded edges
    edge: float  # radius at the top of the groove
    root: float  # radius of the round bottom, or in the corners of a flat one
    flank: float  # GT2: radius of the flanks; HTD: 0 = straight; trapezoid: degrees against the middle
    form: str  # curved, round, flat
    height: float  # of the whole belt
    tooth: float  # height of its teeth
    wide: tuple[float, float] = (0.0, 0.0)  # depth and width of the form N, for more than 20 teeth

    def groove_for(self, teeth: int) -> Belt:
        return replace(self, depth=self.wide[0], width=self.wide[1]) if teeth > 20 and self.wide[0] else self

    @cached_property
    def half(self) -> float:
        """From the middle of the groove to the centre of its rounded edge."""
        if self.form == "curved":
            return self.width / 2
        t = math.radians(self.flank)
        if self.form == "round":  # the flank that touches the round bottom
            x, y = self.width / 2, self.depth - self.root
            if self.root >= math.hypot(x, y):
                raise GearError("Gear {n}: the tooth form does not close, use more teeth", n=0)
            t = math.acos(self.root / math.hypot(x, y)) - math.atan2(y, x)
        return self.width / 2 + self.edge * (1 - math.sin(t)) / math.cos(t)


BELTS = {
    "gt2-2m": Belt(2, 0.254, 0.764, 1.494, 0.15, 0.555, 1.0, "curved", 1.52, 0.76),
    "gt2-3m": Belt(3, 0.381, 1.169, 2.31, 0.25, 0.85, 1.52, "curved", 2.41, 1.14),
    "gt2-5m": Belt(5, 0.5715, 1.969, 3.952, 0.43, 1.44, 2.57, "curved", 3.81, 1.93),
    "htd-3m": Belt(3, 0.381, 1.28, 1.90, 0.30, 0.91, 0, "round", 2.41, 1.22),
    "htd-5m": Belt(5, 0.5715, 2.16, 3.25, 0.50, 1.56, 0, "round", 3.81, 2.08),
    "htd-8m": Belt(8, 0.686, 3.54, 5.35, 0.80, 2.57, 0, "round", 6.0, 3.38),
    "t2.5": Belt(2.5, 0.26, 0.75, 1.75, 0.3, 0.2, 25, "flat", 1.3, 0.7, (1.0, 1.83)),
    "t5": Belt(5, 0.435, 1.25, 2.96, 0.6, 0.4, 25, "flat", 2.2, 1.2, (1.95, 3.32)),
    "t10": Belt(10, 0.93, 2.6, 6.02, 0.8, 0.6, 25, "flat", 4.5, 2.5, (3.4, 6.57)),
    "mxl": Belt(2.032, 0.254, 0.69, 1.34, 0.13, 0.25, 20, "flat", 1.14, 0.51),
    "xl": Belt(5.08, 0.254, 1.65, 2.86, 0.64, 0.41, 25, "flat", 2.3, 1.27),
}


@dataclass(frozen=True)
class Chain:
    """ISO 606:1982, simple roller chain."""

    pitch: float
    roller: float  # d1, largest
    inside: float  # b1, smallest width between the inner plates
    pin: float  # d2, largest
    plate: float  # h2, largest depth of the inner plates
    inner: float  # b2, width over the inner link
    over: float  # b4, width over the pins
    breaking: float  # N


CHAINS = {
    "05b": Chain(8.0, 5.0, 3.0, 2.31, 7.11, 4.77, 8.6, 4400),
    "06b": Chain(9.525, 6.35, 5.72, 3.28, 8.26, 8.53, 13.5, 8900),
    "08a": Chain(12.7, 7.95, 7.85, 3.96, 12.07, 11.18, 17.8, 13800),
    "08b": Chain(12.7, 8.51, 7.75, 4.45, 11.81, 11.30, 17.0, 17800),
    "10a": Chain(15.875, 10.16, 9.40, 5.08, 15.09, 13.84, 21.8, 21800),
    "10b": Chain(15.875, 10.16, 9.65, 5.08, 14.73, 13.28, 19.6, 22200),
    "12a": Chain(19.05, 11.91, 12.57, 5.94, 18.08, 17.75, 26.9, 31100),
    "12b": Chain(19.05, 12.07, 11.68, 5.72, 16.13, 15.62, 22.7, 28900),
    "16a": Chain(25.4, 15.88, 15.75, 7.92, 24.13, 22.61, 33.5, 55600),
    "16b": Chain(25.4, 15.88, 17.02, 8.28, 21.08, 25.45, 36.1, 42300),
    "20a": Chain(31.75, 19.05, 18.90, 9.53, 30.18, 27.46, 41.1, 86700),
    "20b": Chain(31.75, 19.05, 19.56, 10.19, 26.42, 29.01, 43.2, 64500),
    "24a": Chain(38.1, 22.23, 25.22, 11.10, 36.20, 35.46, 50.8, 124600),
    "24b": Chain(38.1, 25.40, 25.40, 14.63, 33.40, 37.92, 53.4, 97900),
}


# --- one tooth space -----------------------------------------------------------------------------

class _Side:
    """Stands in for the flank of a gear: the angle of the space at a radius."""

    def __init__(self, side: tuple[Segment, ...]) -> None:
        self.side = side

    def angle(self, r: float) -> float:
        """Above the tooth tip the space goes on radially."""
        if r >= math.hypot(*self.side[0].a) - 1e-9:
            return math.atan2(*self.side[0].a)
        piece = next((s for s in self.side if math.hypot(*s.b) <= r), self.side[-1])
        lo, hi = 0.0, 1.0  # the radius falls along every piece
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if math.hypot(*_along(piece, mid)) > r else (lo, mid)
        return math.atan2(*_along(piece, lo))


def _along(s: Segment, t: float) -> Point:
    if isinstance(s, Arc):
        return s.at(s.a0 + t * (s.a1 - s.a0))
    return s.a[0] + t * (s.b[0] - s.a[0]), s.a[1] + t * (s.b[1] - s.a[1])


@dataclass(frozen=True)
class Groove:
    """Tooth space given by the segments of its right half, from the tip to the middle of the root."""

    side: tuple[Segment, ...]
    r_form: float
    undercut: bool = False

    @cached_property
    def flank(self) -> _Side:
        return _Side(self.side)

    def chain(self, r: float) -> list[Segment]:
        *sides, bottom = self.side
        top = sides[0].a
        q = math.hypot(*top)
        if r > q + 1e-9:
            sides.insert(0, Line((top[0] * r / q, top[1] * r / q), top))
        if isinstance(bottom, Arc):
            whole: Segment = Arc(bottom.c, bottom.r, bottom.a0, 2 * bottom.a1 - bottom.a0)
        else:
            whole = Line(bottom.a, (-bottom.a[0], bottom.a[1]))
        return [*sides, whole, *(mirrored(s) for s in reversed(sides))]


def _arc(c: Point, r: float, a: Point, b: Point) -> Arc:
    """The short way from a to b."""
    a0, a1 = (math.atan2(p[1] - c[1], p[0] - c[0]) for p in (a, b))
    a1 = a0 + (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    return Arc(c, r, a0, a1)


def _between(c0: Point, r0: float, c1: Point, r1: float) -> Point:
    """The upper one of the points where two circles meet."""
    d = math.dist(c0, c1)
    a = (d * d + r0 * r0 - r1 * r1) / (2 * d)
    h2 = r0 * r0 - a * a
    if h2 < 0:
        raise GearError("Gear {n}: the tooth form does not close, use more teeth", n=0)
    u = (c1[0] - c0[0]) / d, (c1[1] - c0[1]) / d
    both = [(c0[0] + a * u[0] + s * math.sqrt(h2) * u[1], c0[1] + a * u[1] - s * math.sqrt(h2) * u[0]) for s in (1, -1)]
    return max(both, key=lambda p: p[1])


def _toward(c: Point, to: Point, r: float) -> Point:
    d = math.dist(c, to)
    return c[0] + (to[0] - c[0]) * r / d, c[1] + (to[1] - c[1]) * r / d


def _edge(b: Belt, ra: float) -> Point:
    """Centre of the rounded edge."""
    x = b.half
    if x >= ra - b.edge:
        raise GearError("Gear {n}: the tooth form does not close, use more teeth", n=0)
    return x, math.sqrt((ra - b.edge) ** 2 - x * x)


def belt_groove(b: Belt, ra: float) -> Groove:
    """The edges touch the outside circle, every other piece touches its neighbours."""
    edge = _edge(b, ra)
    if math.atan2(*edge) >= b.pitch / (2 * (ra + b.pld)):  # wider than one tooth
        raise GearError("Gear {n}: the tooth form does not close, use more teeth", n=0)
    side = belt_side(b, edge, (0.0, ra - b.depth + b.root), polar(ra, math.atan2(edge[1], edge[0])))
    return Groove(side, math.hypot(*side[-1 if b.form != "flat" else -2].a))


def belt_side(b: Belt, edge: Point, low: Point, top: Point) -> tuple[Segment, ...]:
    """Right half of a groove from its edge at `top` to the middle: `edge` is the centre of the rounded edge,
    `low` the one of the round bottom. Used for the pulley, and with a flat top for the belt."""
    rf = low[1] - b.root
    if b.form == "flat":
        return _flat_side(b, edge, rf, top)
    if b.form == "curved":
        flank = _between(low, b.flank - b.root, edge, b.flank + b.edge)
        p, q = _toward(flank, edge, b.flank), _toward(flank, low, b.flank)
        middle: Segment = _arc(flank, b.flank, p, q)
    else:  # the line that crosses between the two circles and touches both
        d = math.dist(edge, low)
        if d <= b.edge + b.root:
            raise GearError("Gear {n}: the tooth form does not close, use more teeth", n=0)
        way = math.atan2(low[1] - edge[1], low[0] - edge[0]) + math.acos((b.edge + b.root) / d)
        p = edge[0] + b.edge * math.cos(way), edge[1] + b.edge * math.sin(way)
        q = low[0] - b.root * math.cos(way), low[1] - b.root * math.sin(way)
        middle = Line(p, q)
    return _arc(edge, b.edge, top, p), middle, _arc(low, b.root, q, (0.0, rf))


def _flat_side(b: Belt, edge: Point, rf: float, top: Point) -> tuple[Segment, ...]:
    t = math.radians(b.flank)
    s, c = math.sin(t), math.cos(t)
    # the flank is the line x cos - y sin = k; the width at the top counts from edge to edge
    k = edge[0] * c - edge[1] * s - b.edge
    p = edge[0] - b.edge * c, edge[1] + b.edge * s
    corner = (k + (rf + b.root) * s - b.root) / c, rf + b.root
    if corner[0] < 0:
        raise GearError("Gear {n}: the tooth form does not close, use more teeth", n=0)
    q = corner[0] + b.root * c, corner[1] - b.root * s
    foot = corner[0], rf
    return _arc(edge, b.edge, top, p), Line(p, q), _arc(corner, b.root, q, foot), Line(foot, (0.0, rf))


def chain_groove(c: Chain, z: int) -> tuple[Groove, float, float]:
    """Half way between the smallest and the largest form of ISO 606. Returns also tip and root radius."""
    d1, p = c.roller, c.pitch
    r = p / 2 / math.sin(math.pi / z)
    ri = 0.505 * d1 + 0.069 * d1 ** (1 / 3) / 2
    re = (0.12 * d1 * (z + 2) + 0.008 * d1 * (z * z + 180)) / 2
    seat = math.radians(130 - 90 / z) / 2  # half of the angle that the roller sits in
    ra = r + (1.25 * p + p * (1 - 1.6 / z)) / 4 - d1 / 2
    rf = r - d1 / 2
    low = 0.0, rf + ri
    q = ri * math.sin(seat), low[1] - ri * math.cos(seat)
    side = low[0] + (ri + re) * math.sin(seat), low[1] - (ri + re) * math.cos(seat)
    # the flank ends at the tip circle, or where it meets the one of the next space
    half = math.pi / z

    def at(t: float) -> Point:
        """Along the flank; t = 0 at the seat."""
        a = math.pi / 2 + seat - t
        return side[0] + re * math.cos(a), side[1] + re * math.sin(a)

    lo, hi = 0.0, math.pi / 2
    for _ in range(60):
        mid = (lo + hi) / 2
        x, y = at(mid)
        inside = math.hypot(x, y) < ra and math.atan2(x, y) < half - 0.02 * p / r
        lo, hi = (mid, hi) if inside else (lo, mid)
    top = at(lo)
    ra = min(ra, math.hypot(*top))
    return Groove((_arc(side, re, top, q), _arc(low, ri, q, (0.0, rf))), math.hypot(*q)), ra, rf


# --- wheels --------------------------------------------------------------------------------------

Disc = tuple[float, float, float, float, float, int]  # see Gear.discs


@dataclass
class Pulley(Gear):
    belt: Belt = BELTS["gt2-2m"]
    flanges: tuple[float, float] = (0.0, 0.0)  # thickness in front and at the back
    flange_radius: float = 0.0

    @property
    def r(self) -> float:
        return self.z * self.belt.pitch / (2 * math.pi)

    @property
    def pitch(self) -> float:
        return self.belt.pitch

    @property
    def chamfer(self) -> float:
        return 0.0

    @property
    def ends(self) -> tuple[float, float]:
        return -self.flanges[0], self.spec.width + self.flanges[1]

    @property
    def discs(self) -> list[Disc]:
        z0, z1 = self.ends
        w, r = self.spec.width, self.flange_radius
        out = [(0.0, 0.0, r, a, b, 2) for a, b in ((z0, 0.0), (w, z1)) if b - a > 1e-9]
        return out + ([(0.0, 0.0, self.hub[0] / 2, z1, z1 + self.hub[1], 1)] if self.hub else [])


@dataclass
class Sprocket(Gear):
    chain: Chain = CHAINS["08b"]

    @property
    def r(self) -> float:
        return self.chain.pitch / 2 / math.sin(math.pi / self.z)

    @property
    def pitch(self) -> float:
        return self.chain.pitch

    @property
    def chamfer(self) -> float:
        return 0.0

    @cached_property
    def relief(self) -> list[Point]:
        """The rounded sides of the teeth, from the face inwards: depth and largest radius there."""
        side = self.chain.pitch  # rx
        deep = min(0.13 * self.chain.pitch, 0.4 * self.spec.width)  # ba
        high = math.sqrt(side * side - (side - deep) ** 2)
        start = max(self.ra - high, self.rf - 0.5 * (self.ra - self.rf))
        end = math.asin(min((self.ra - start) / side, 1.0))
        n = 8
        return [(side * (1 - math.cos(end * i / n)), start + side * math.sin(end * i / n)) for i in range(n + 1)]

    def volume(self) -> float:
        rows = [(d, self.area(self.ra - r)) for d, r in self.relief]
        ends = sum((b[0] - a[0]) * (a[1] + b[1]) / 2 for a, b in zip(rows, rows[1:], strict=False))
        v = 2 * ends + self.area() * (self.spec.width - 2 * rows[-1][0])
        return v + ((math.pi * self.hub[0] ** 2 / 4 - self.bore_area()) * self.hub[1] if self.hub else 0.0)


@dataclass
class Carrier(Gear):
    """A round plate with one pin for every planet, standing up from it. r = circle of the pins."""

    pins: list[Point] = field(default_factory=list)
    pin_radius: float = 0.0
    pin_length: float = 0.0
    radius: float = 0.0  # of the pins' circle

    @property
    def r(self) -> float:
        return self.radius

    @property
    def rb(self) -> float:
        return 0.0

    @property
    def chamfer(self) -> float:
        return 0.0

    @property
    def tip_thickness(self) -> float:
        return math.inf

    @property
    def ends(self) -> tuple[float, float]:
        return 0.0, self.spec.width

    @property
    def discs(self) -> list[Disc]:
        w = self.spec.width
        out = [(x, y, self.pin_radius, w, w + self.pin_length, 0) for x, y in self.pins]
        return out + ([(0.0, 0.0, self.hub[0] / 2, -self.hub[1], 0.0, 1)] if self.hub else [])

    def _teeth_loop(self) -> list[Point]:
        n = 180
        return [polar(self.ra, 2 * math.pi * i / n) for i in range(n)]

    def area(self, chamfered: float = 0.0) -> float:
        return math.pi * self.ra**2 - self.bore_area()


# --- belt and chain ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Band:
    """The loop around wheel 1 at the origin and wheel 2 at (a, 0). `s` runs along the pitch line,
    counter-clockwise from where the band meets wheel 1 on top. On a sprocket the pitch line is a
    polygon: `rho` is the radius with which the arc has its length."""

    r1: float
    r2: float
    rho1: float
    rho2: float
    a: float

    @property
    def beta(self) -> float:
        """Direction of the points where the band leaves the wheels, from the line of centres."""
        return math.acos((self.r1 - self.r2) / self.a)

    @property
    def straight(self) -> float:
        return self.a * math.sin(self.beta)

    @property
    def wrap(self) -> tuple[float, float]:
        """Angles over which the band lies on the wheels."""
        return 2 * math.pi - 2 * self.beta, 2 * self.beta

    @property
    def length(self) -> float:
        a1, a2 = self.wrap
        return self.rho1 * a1 + self.rho2 * a2 + 2 * self.straight

    @property
    def stops(self) -> tuple[float, float, float]:
        """s at the end of wheel 1, of the lower strand and of wheel 2."""
        a1, a2 = self.wrap
        one = self.rho1 * a1
        two = one + self.straight
        return one, two, two + self.rho2 * a2

    def at(self, s: float) -> tuple[Point, float]:
        """Point of the pitch line and the direction that looks out of the loop."""
        s %= self.length
        one, two, three = self.stops
        b = self.beta
        if s <= one:
            t = b + s / self.rho1
            return polar(self.r1, t), t
        if s <= two:
            x, y = polar(self.r1, -b)
            return (x + (s - one) * math.sin(b), y + (s - one) * math.cos(b)), -b
        if s <= three:
            t = -b + (s - two) / self.rho2
            x, y = polar(self.r2, t)
            return (x + self.a, y), t
        x, y = polar(self.r2, b)
        return (x + self.a - (s - three) * math.sin(b), y + (s - three) * math.cos(b)), b


def band_for(r1: float, r2: float, rho1: float, rho2: float, length: float) -> Band | None:
    """The centre distance that gives this length; None when the band is too short."""
    lo = abs(r1 - r2) + 1e-6
    if Band(r1, r2, rho1, rho2, lo).length > length:
        return None
    hi = lo + length
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if Band(r1, r2, rho1, rho2, mid).length < length else (lo, mid)
    return Band(r1, r2, rho1, rho2, (lo + hi) / 2)


__all__ = ["BELTS", "CHAINS", "Band", "Belt", "Carrier", "Chain", "Pulley", "Sprocket", "band_for", "belt_groove",
           "belt_side", "bore_reach", "chain_groove"]
