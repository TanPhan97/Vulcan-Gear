"""Project -> gears that can be drawn and built, where they sit, how they turn, and the warnings.

Pair: gear 1 at the origin; an external mate at +X, a ring gear at -X (contact at +X), a rack below.
Planetary set: sun at the origin, first planet at +Y. Worm: at +X of the wheel, along Y. Bevel gears
share their apex, gear 1 along Z and gear 2 along X. Belt and chain: wheel 2 at +X. Spline: both on Z.
Frames of the parts: see gear.py.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any

from .bevel import Bevel
from .curves import Arc, Point, flatten
from .drives import BELTS, CHAINS, Band, Carrier, Pulley, Sprocket, band_for, belt_groove, chain_groove
from .gear import Gear, Shape, clamp, over_pins, span
from .loops import WAIST, can_move, chain_heights, tooth_points
from .model import GearSpec, Project, TrainGear, auto_values, key_box
from .shapes import bore_reach
from .throat import ThroatedWheel
from .tooth import Cutter, GearError, external_space, internal_space, inv, inverse_inv

# Texts for the user (translated in frontend/src/i18n): code -> (level, template)
ISSUES = {
    "undercut": ("warn", "Undercut: the root of the teeth is cut away. Use a profile shift of at least {x}"),
    "pointed": ("error", "The teeth are pointed: reduce the profile shift or the addendum"),
    "thin_tip": ("warn", "Thin tooth tips: {s} mm (recommended: at least {min} mm)"),
    "bore_thin": ("warn", "Only {t} mm of material between the bore and the tooth roots"),
    "hub_small": ("warn", "The hub is not larger than the bore: it is left out"),
    "holes": ("warn", "The lightening holes do not fit between hub and teeth: they are left out"),
    "contact_ratio": ("warn", "Contact ratio {e}: below 1.2 the gears do not run smoothly"),
    "no_contact": ("error", "Contact ratio {e}: below 1 the teeth lose contact"),
    "clearance": ("warn", "Tip clearance {c} mm: less than 0.1 x module"),
    "interference": ("warn", "The tip of the mating gear reaches the root fillet, the teeth may jam"),
    "ring_tip": ("warn", "The tips of the ring gear reach below its base circle"),
    "trochoid": ("warn", "The tooth tips collide when they leave the ring gear: use a larger tooth difference"),
    "shift_large": ("warn", "The profile shift that follows from the centre distance is unusual: x2 = {x}"),
    "uneven": ("warn", "{n} planets cannot be spaced evenly with these tooth numbers: {angles} degrees"),
    "overlap": ("error", "Gear {a} and gear {b} collide"),
    "same_place": ("warn", "Gear {a} and gear {b} overlap along their shaft"),
    "phase": ("error", "Gear {a} and gear {b} meet tooth on tooth: change an angle or a tooth number"),
    "locked": ("error", "Gear {a} and gear {b} mesh in a closed loop with different speeds: the train is locked"),
    "face": ("warn", "The face width is more than a third of the cone distance ({max} mm)"),
    "lead": ("warn", "Lead angle {g} degrees: above 30 the worm is hard to make"),
    "belt_teeth": ("warn", "Only {n} teeth of the small pulley are in mesh: at least 6 are recommended"),
    "odd_links": ("warn", "{n} links: an odd number needs a cranked link"),
    "few_teeth": ("warn", "Fewer than 17 teeth: the chain runs roughly and wears faster"),
    "spline_shift": ("warn", "Outside DIN 5480: x = {x}, the usual range is -0.05 to 0.45. Change the number of teeth"),
}  # fmt: skip

IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
Vector = tuple[float, float, float]


@dataclass
class Issue:
    code: str
    gear: int  # part, or 0 for all
    vars: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        level, text = ISSUES[self.code]
        return {"level": level, "gear": self.gear, "text": text, "vars": self.vars}


@dataclass
class Placed:
    """One gear in the assembly. Driven by one angle: the turn of the input."""

    part: int
    at: Vector
    phase: float  # turn about its axis
    spin: float = 0.0  # own turn per turn of the input
    orbit: float = 0.0  # turn of a planet carrier about the origin
    slide: float = 0.0  # rack: mm along X per radian
    frame: tuple[Vector, Vector, Vector] = IDENTITY  # x, y, z axis of the part before `phase`


@dataclass
class Mesh:
    """Two gears in contact; `a` and `b` are places in Design.placed."""

    a: int
    b: int
    kind: str  # external, internal, rack, worm, bevel, belt, chain, spline
    system: Project  # the tooth system they share
    values: dict[str, float]


@dataclass(frozen=True)
class Loop:
    """The belt or chain around both wheels."""

    path: Band
    kind: str  # belt, chain
    size: str  # key of BELTS or CHAINS
    count: int  # teeth or links
    pitch: float
    start: float  # place of a tooth or roller on the path while the input stands at 0
    width: float
    z: float  # of its middle


@dataclass
class Design:
    project: Project
    gears: list[Gear]
    issues: list[Issue]
    placed: list[Placed] = field(default_factory=list)
    meshes: list[Mesh] = field(default_factory=list)
    summary: dict[str, float] = field(default_factory=dict)
    loop: Loop | None = None

    @property
    def pair(self) -> dict[str, float]:
        return self.meshes[0].values if self.meshes else {}

    @property
    def phases(self) -> list[float]:
        return [p.phase for p in self.placed]

    @property
    def offsets(self) -> list[Vector]:
        return [p.at for p in self.placed]

    @property
    def ratio(self) -> float:
        """Turn of gear 2 per turn of gear 1; rack: mm per radian."""
        return (self.placed[1].spin or self.placed[1].slide) if len(self.placed) > 1 else 0.0

    def gear(self, place: int) -> Gear:
        return self.gears[self.placed[place].part - 1]


# --- one gear ------------------------------------------------------------------------------------

def _radians(p: Project) -> tuple[float, float, float]:
    """Normal and transverse pressure angle, helix angle."""
    al, be = math.radians(p.pressure_angle), math.radians(p.helix_angle)
    return al, math.atan(math.tan(al) / math.cos(be)), be


def _round_gear(p: Project, i: int, spec: GearSpec, shape: Shape, x: float, k: float,
                hand: int, detail: int, reach: float = 0.0, least: int = 4) -> Gear:
    """`k`: change of the addendum, `hand`: +1 right, `reach`: of the pinion in a ring gear."""
    mn = p.module
    al, _, be = _radians(p)
    thin = p.backlash / 2
    r = spec.teeth * mn / math.cos(be) / 2
    twist = hand * math.tan(be) / r
    double = p.herringbone and be > 0
    if spec.teeth < least:
        raise GearError("Gear {n}: at least {z} teeth", n=i, z=least)
    if shape == "external":
        ra = r + (p.addendum + x + k) * mn
        c = Cutter.make(mn, al, p.dedendum * mn, p.fillet * mn, thin * math.cos(be))
        rf = r - (p.dedendum - x) * mn
        if rf <= 0:
            raise GearError("The teeth reach the axis: use more teeth or less dedendum")
        space = external_space(spec.teeth, mn, al, be, x, ra, c, thin, detail)
        return Gear(i, shape, spec, mn, al, be, x, ra, rf, twist, space, c, detail, double)
    ra = r - (p.addendum - x) * mn
    rf = r + (p.dedendum + x) * mn
    if ra <= 0:
        raise GearError("The teeth reach the axis: use more teeth or less dedendum")
    space = internal_space(spec.teeth, mn, al, be, x, ra, rf, p.fillet * mn, thin, detail, reach)
    return Gear(i, shape, spec, mn, al, be, x, ra, rf, twist, space, None, detail, double)


# --- two gears on parallel shafts ----------------------------------------------------------------

@dataclass(frozen=True)
class Fit:
    a: float  # centre distance
    a0: float  # without profile shift
    aw: float  # operating pressure angle, transverse
    x2: float
    k: float  # tip shortening of an external pair, in modules (<= 0)


def fit(p: Project, z1: int, z2: int, x1: float, x2: float, ring: bool, centre: float = 0.0) -> Fit:
    """`centre` > 0: x2 follows from this centre distance."""
    al, at, be = _radians(p)
    sign = -1 if ring else 1
    zs = z2 + sign * z1  # sum, or difference for a ring gear
    if zs < 1:
        raise GearError("The ring gear needs more teeth than the pinion")
    a0 = zs * p.module / math.cos(be) / 2
    if centre:
        a = centre
        if a <= a0 * math.cos(at):
            raise GearError("Centre distance {a} mm is too small, the minimum is {min} mm",
                            a=round(a, 4), min=round(a0 * math.cos(at), 3))
        aw = math.acos(a0 * math.cos(at) / a)
        x2 = zs * (inv(aw) - inv(at)) / (2 * math.tan(al)) - sign * x1
    else:
        v = inv(at) + 2 * math.tan(al) * (x2 + sign * x1) / zs
        if v < 0:
            raise GearError("The profile shifts are too negative for these tooth numbers")
        aw = inverse_inv(v)
        a = a0 * math.cos(at) / math.cos(aw)
    k = 0.0
    if not ring and p.tip_shortening:
        k = min((a - a0) / p.module - (x1 + x2), 0.0)
    return Fit(a, a0, aw, x2, k)


def _line(g: Gear) -> float:
    """Length of the tangent from the tip circle to the base circle."""
    return math.sqrt(max(g.ra**2 - g.rb**2, 0.0))


def _contact(p: Project, g1: Gear, g2: Gear, f: Fit, both: float) -> tuple[dict[str, float], list[Issue]]:
    """Numbers and warnings of a pair; `both`: face width that both gears have."""
    _, at, be = _radians(p)
    mn = p.module
    ring = g2.shape == "internal"
    pb = math.pi * mn / math.cos(be) * math.cos(at)
    b1, b2 = _line(g1), _line(g2)
    line = f.a * math.sin(f.aw)
    issues: list[Issue] = []
    if ring:
        eps = (b1 - b2 + line) / pb
        clear = [g2.rf - f.a - g1.ra, g2.ra - f.a - g1.rf]
        starts = [b2 - line]
        if g2.ra <= g2.rb:
            issues.append(Issue("ring_tip", g2.index))
        issues += _ring_collision(g1, g2, f.a, f.aw)
    else:
        eps = (b1 + b2 - line) / pb
        clear = [f.a - g1.ra - g2.rf, f.a - g2.ra - g1.rf]
        starts = [line - b2, line - b1]
    values = {"a": f.a, "a0": f.a0, "alpha_w": math.degrees(f.aw), "ratio": g2.z / g1.z}
    more, found = _ratios(p, g1, g2, eps, clear, starts, both)
    return values | more, issues + found


def _ratios(p: Project, g1: Gear, g2: Gear, eps: float, clear: list[float], starts: list[float],
            both: float) -> tuple[dict[str, float], list[Issue]]:
    _, at, be = _radians(p)
    mn, issues = p.module, []
    eb = both * math.sin(be) / (math.pi * mn)  # a herringbone gear has the same sum of overlaps
    if eps + eb < 1:
        issues.append(Issue("no_contact", 0, {"e": round(eps + eb, 2)}))
    elif eps + eb < 1.2:
        issues.append(Issue("contact_ratio", 0, {"e": round(eps + eb, 2)}))
    if min(clear) < 0.1 * mn - 1e-9:
        issues.append(Issue("clearance", 0, {"c": round(min(clear), 3)}))
    for g, start in zip((g1, g2), starts, strict=False):
        # how far down the flank the mate reaches, measured along the line of action
        form = math.sqrt(max(g.space.r_form**2 - g.rb**2, 0.0)) if g.space else 0.0
        if start < form - 0.01 * mn:
            issues.append(Issue("interference", g.index))
    return {"eps_a": eps, "eps_b": eb, "eps": eps + eb, "c1": clear[0], "c2": clear[1],
            "jt": p.backlash, "jn": p.backlash * math.cos(at) * math.cos(be)}, issues


def _wrap(a: float, period: float) -> float:
    return a - period * round(a / period)


def in_mesh(g1: Gear, p1: Placed, g2: Gear, at2: Vector, direction: float) -> float:
    """Phase of gear 2 so that its teeth fit those of gear 1. `direction`: from axis 1 to axis 2."""
    height = at2[2] + g2.spec.width / 2  # both sections are compared in this plane
    first = p1.phase + g1.turned(height - p1.at[2]) if not g1.herringbone else p1.phase + g1.turned(g1.spec.width / 2)
    n1, n2 = 2 * math.pi / g1.z, 2 * math.pi / g2.z
    space, tooth = first + math.pi / 2, first + math.pi / 2 + n1 / 2  # of gear 1
    if g1.shape == "internal":
        phase = direction + _wrap(space - direction, n1) * g1.z / g2.z - math.pi / 2 - n2 / 2
    elif g2.shape == "internal":  # the teeth meet on the far side of gear 1
        side = direction + math.pi
        phase = side + _wrap(tooth - side, n1) * g1.z / g2.z - math.pi / 2
    else:
        phase = direction + math.pi - _wrap(tooth - direction, n1) * g1.z / g2.z - math.pi / 2
    return phase - g2.turned(g2.spec.width / 2)


# --- the kinds -----------------------------------------------------------------------------------

def design(p: Project, detail: int = 1) -> Design:
    """Raises GearError when the numbers make no gear. `detail`: finer curves, for exact areas."""
    make = {"planetary": _planetary, "train": _train, "worm": _worm, "bevel": _bevel,
            "belt": _belt, "chain": _chain, "spline": _spline}.get(p.kind, _pair)
    out = make(p, detail)
    for g in out.gears:
        out.issues += _gear_issues(g, p)
    return out


def _pair(p: Project, detail: int) -> Design:
    hand = 1 if p.hand == "right" else -1
    s1, s2 = p.gear1, p.gear2
    if p.kind == "single":
        g = _round_gear(p, 1, s1, "external", s1.shift, 0, hand, detail)
        return Design(p, [g], [], [Placed(1, (0.0, 0.0, 0.0), 0.0, 1.0)])
    dz = (s1.width - s2.width) / 2  # the narrower gear sits in the middle of the other one
    both = min(s1.width, s2.width)
    first = Placed(1, (0.0, 0.0, 0.0), -math.pi / 2 + math.pi / s1.teeth, 1)
    if p.kind == "rack":
        p = p.model_copy(update={"herringbone": False})
        g1 = _round_gear(p, 1, s1, "external", s1.shift, 0, hand, detail)
        g2, values, issues = _rack(p, g1, hand, both)
        first.phase = math.pi + math.pi / s1.teeth
        second = Placed(2, (g2.turned(dz), -values["a"], dz), 0.0, slide=g1.r)
        return Design(p, [g1, g2], issues, [first, second], [Mesh(0, 1, "rack", p, values)])
    ring = p.kind == "internal"
    f = fit(p, s1.teeth, s2.teeth, s1.shift, s2.shift, ring, p.center if p.center_mode == "fixed" else 0.0)
    g1 = _round_gear(p, 1, s1, "external", s1.shift, f.k, hand, detail)
    if ring:
        g2 = _round_gear(p, 2, s2, "internal", f.x2, 0, hand, detail, f.a + g1.ra)
    else:
        g2 = _round_gear(p, 2, s2, "external", f.x2, f.k, -hand, detail)
    values, issues = _contact(p, g1, g2, f, both)
    values["x2"] = f.x2
    if p.center_mode == "fixed" and abs(f.x2) > 1.5:
        issues.append(Issue("shift_large", 2, {"x": round(f.x2, 3)}))
    at = (-f.a if ring else f.a, 0.0, dz)
    phase = in_mesh(g1, first, g2, at, math.pi if ring else 0.0)
    second = Placed(2, at, phase, s1.teeth / s2.teeth * (1 if ring else -1))
    return Design(p, [g1, g2], issues, [first, second], [Mesh(0, 1, p.kind, p, values)])


def _rack(p: Project, g1: Gear, hand: int, both: float) -> tuple[Gear, dict[str, float], list[Issue]]:
    al, at, be = _radians(p)
    mn, x1 = p.module, g1.x
    c = Cutter.make(mn, al, p.dedendum * mn, p.fillet * mn, p.backlash / 2 * math.cos(be))
    g2 = Gear(2, "rack", p.gear2, mn, al, be, 0.0, p.addendum * mn, -p.dedendum * mn, hand * math.tan(be), None, c)
    a = g1.r + x1 * mn
    reach = (p.addendum - x1) * mn / math.sin(at)
    eps = (_line(g1) - g1.r * math.sin(at) + reach) / (g1.pitch * math.cos(at))
    clear = [a - g1.ra - g2.rf, a - g2.ra - g1.rf]
    more, issues = _ratios(p, g1, g2, eps, clear, [g1.r * math.sin(at) - reach], both)
    return g2, {"a": a, "travel": math.pi * g1.r * 2} | more, issues


def _planetary(p: Project, detail: int) -> Design:
    sun, planet, n = p.gear1, p.gear2, p.planets
    zs, zp = sun.teeth, planet.teeth
    zr = p.ring_teeth or zs + 2 * zp
    hand = 1 if p.hand == "right" else -1
    f = fit(p, zs, zp, sun.shift, planet.shift, False)
    outer = fit(p, zp, zr, planet.shift, 0.0, True, f.a)
    g1 = _round_gear(p, 1, sun, "external", sun.shift, f.k, hand, detail)
    g2 = _round_gear(p, 2, planet, "external", planet.shift, f.k, -hand, detail)
    ring = p.gear3.model_copy(update={"teeth": zr, "shift": outer.x2})
    g3 = _round_gear(p, 3, ring, "internal", outer.x2, 0, -hand, detail, f.a + g2.ra)
    issues: list[Issue] = []

    def level(g: Gear) -> float:
        return (sun.width - g.spec.width) / 2

    # turns, seen from the carrier, then turned back by the carrier
    own = [1.0, -zs / zp, -zs / zr]
    still = {"ring": own[2], "sun": own[0], "carrier": 0.0}[p.fixed]
    spins = [w - still for w in own]
    drive = spins[0] or spins[2]  # the sun drives, or the ring when the sun stands still
    spins, orbit = [w / drive for w in spins], -still / drive
    step = 2 * math.pi / (zs + zr)
    angles = [math.pi / 2 + round(i * (zs + zr) / n) * step for i in range(n)]
    if (zs + zr) % n:
        degrees = ", ".join(f"{math.degrees(a - angles[0]):.1f}" for a in angles)
        issues.append(Issue("uneven", 2, {"n": n, "angles": degrees}))
    gaps = [b - a for a, b in zip(angles, angles[1:] + [angles[0] + 2 * math.pi], strict=True)]
    if n > 1 and 2 * f.a * math.sin(min(gaps) / 2) <= 2 * g2.ra:
        issues.append(Issue("overlap", 2, {"a": 2, "b": 2}))
    placed = [Placed(1, (0.0, 0.0, 0.0), 0.0, spins[0])]
    for a in angles:
        at = (f.a * math.cos(a), f.a * math.sin(a), level(g2))
        placed.append(Placed(2, at, in_mesh(g1, placed[0], g2, at, a), spins[1], orbit))
    top = (0.0, 0.0, level(g3))
    placed.append(Placed(3, top, in_mesh(g2, placed[1], g3, top, angles[0] + math.pi), spins[2]))

    gears = [g1, g2, g3]
    if p.carrier:
        gears.append(_carrier(p, g2, placed[1:-1]))
        low = min(q.at[2] for q in placed[:-1]) - _GAP * p.module
        placed.append(Placed(4, (0.0, 0.0, low - p.gear4.width), 0.0, orbit))

    v1, i1 = _contact(p, g1, g2, f, min(sun.width, planet.width))
    v2, i2 = _contact(p, g2, g3, outer, min(planet.width, ring.width))
    last = n + 1
    meshes = [Mesh(0, i, "external", p, v1) for i in range(1, last)]
    meshes += [Mesh(i, last, "internal", p, v2) for i in range(1, last)]
    # input: the sun, or the ring; output: what is left
    out = orbit if p.fixed != "carrier" else spins[2]
    summary = {"a": f.a, "total": 1 / out, "x3": outer.x2, "z3": zr, "carrier": orbit}
    return Design(p, gears, issues + i1 + i2, placed, meshes, summary)


_GAP = 0.5  # modules between carrier and gears


def _carrier(p: Project, planet: Gear, planets: list[Placed]) -> Carrier:
    """Below the gears; its pins fill the bores of the planets."""
    spec, s = p.gear4, p.gear2
    if s.bore_type != "round" or s.bore <= 0:
        raise GearError("The carrier needs planets with a round bore: its pins go through them")
    pin, r = s.bore / 2, math.hypot(*planets[0].at[:2])
    low = min(0.0, planets[0].at[2])
    long = planets[0].at[2] - low + _GAP * p.module + s.width + (planet.hub[1] if planet.hub else 0.0)
    return Carrier(4, "carrier", spec.model_copy(update={"teeth": len(planets), "holes": 0}), p.module, 0.0, 0.0, 0.0,
                   r + pin + spec.rim, r - pin, 0.0, pins=[(q.at[0], q.at[1]) for q in planets], pin_radius=pin,
                   pin_length=long, radius=r)


def _systems(p: Project) -> list[Project]:
    """Tooth system and hand of every gear of a train."""
    out: list[Project] = []
    for i, g in enumerate(p.train):
        if g.link != "free" and g.to > i:
            raise GearError("Gear {n} has to be linked to a gear above it in the list", n=i + 1)
        if g.link == "mesh":
            q = out[g.to - 1]
            both = "internal" in (g.shape, p.train[g.to - 1].shape)
            if g.shape == p.train[g.to - 1].shape == "internal":
                raise GearError("Gear {n}: two ring gears cannot mesh", n=i + 1)
            hand = q.hand if both else ("left" if q.hand == "right" else "right")
            out.append(q.model_copy(update={"hand": hand}))
        else:
            helix = p.helix_angle if g.helix_angle is None else g.helix_angle
            out.append(p.model_copy(update={"module": g.module or p.module, "helix_angle": helix, "hand": g.hand}))
    return out


def _train(p: Project, detail: int) -> Design:
    systems = _systems(p)
    nodes: list[TrainGear] = p.train
    fits: dict[int, Fit] = {}
    shorten = [0.0] * len(nodes)
    for i, g in enumerate(nodes):
        if g.link == "mesh":
            j = g.to - 1
            pinion, wheel = (i, j) if nodes[j].shape == "internal" else (j, i)
            f = fit(systems[i], nodes[pinion].teeth, nodes[wheel].teeth, nodes[pinion].shift, nodes[wheel].shift,
                    nodes[wheel].shape == "internal")
            fits[i] = f
            shorten[i], shorten[j] = min(shorten[i], f.k), min(shorten[j], f.k)
    gears: list[Gear | None] = [None] * len(nodes)
    for ring in (False, True):  # ring gears have to know how far their pinions reach
        for i, g in enumerate(nodes):
            if (g.shape == "internal") == ring:
                reach = 0.0
                for j, f in fits.items():
                    other = nodes[j].to - 1 if j == i else j if nodes[j].to - 1 == i else None
                    if ring and other is not None and gears[other]:
                        reach = max(reach, f.a + gears[other].ra)
                gears[i] = _round_gear(systems[i], i + 1, g, g.shape, g.shift, 0 if ring else shorten[i],
                                       1 if systems[i].hand == "right" else -1, detail, reach)
    done: list[Gear] = [g for g in gears if g]
    placed: list[Placed] = []
    meshes: list[Mesh] = []
    issues: list[Issue] = []

    def mesh(j: int, i: int, f: Fit) -> None:
        one, two = (i, j) if nodes[j].shape == "internal" else (j, i)
        z = [(placed[k].at[2], placed[k].at[2] + nodes[k].width) for k in (one, two)]
        both = max(min(z[0][1], z[1][1]) - max(z[0][0], z[1][0]), 0.0)
        values, found = _contact(systems[i], done[one], done[two], f, both)
        issues.extend(found)
        meshes.append(Mesh(one, two, "internal" if nodes[two].shape == "internal" else "external", systems[i], values))

    for i, g in enumerate(nodes):
        if g.link == "free":
            placed.append(Placed(i + 1, (g.x, g.y, g.z), math.radians(g.angle), 0.0 if i else 1.0))
            continue
        j = g.to - 1
        base = placed[j]
        if g.link == "shaft":
            at = (base.at[0], base.at[1], base.at[2] + g.z)
            placed.append(Placed(i + 1, at, math.radians(g.angle), base.spin))
            continue
        t, f = math.radians(g.angle), fits[i]
        at = (base.at[0] + f.a * math.cos(t), base.at[1] + f.a * math.sin(t),
              base.at[2] + (nodes[j].width - g.width) / 2 + g.z)
        same = "internal" in (g.shape, nodes[j].shape)
        spin = base.spin * nodes[j].teeth / g.teeth * (1 if same else -1)
        placed.append(Placed(i + 1, at, in_mesh(done[j], base, done[i], at, t), spin))
        mesh(j, i, f)
    issues += _neighbours(done, systems, placed, meshes)
    summary = {"total": 1 / placed[-1].spin} if placed[-1].spin else {}
    return Design(p, done, issues, placed, meshes, summary)


def _neighbours(gears: list[Gear], systems: list[Project], placed: list[Placed], meshes: list[Mesh]) -> list[Issue]:
    """Gears that are not linked but touch: a second mesh that has to fit, or a collision."""
    linked = {(m.a, m.b) for m in meshes} | {(m.b, m.a) for m in meshes}
    issues = []
    for i in range(len(gears)):
        for j in range(i + 1, len(gears)):
            g1, g2, p1, p2 = gears[i], gears[j], placed[i], placed[j]
            apart = max(p1.at[2] - p2.at[2] - g2.spec.width, p2.at[2] - p1.at[2] - g1.spec.width)
            if (i, j) in linked or apart > -1e-6:
                continue
            who = {"a": i + 1, "b": j + 1}
            d = math.dist(p1.at[:2], p2.at[:2])
            rings = [g.shape == "internal" for g in (g1, g2)]
            if d < 1e-6 and not any(rings):
                issues.append(Issue("same_place", 0, who))
                continue
            if all(rings):
                clear = d >= g1.rim_radius + g2.rim_radius
            elif any(rings):
                ring, inside = (g1, g2) if rings[0] else (g2, g1)
                clear = d + inside.ra <= ring.ra or d >= ring.rim_radius + inside.ra
            else:
                clear = d >= g1.ra + g2.ra
            if clear:
                continue
            q1, q2 = systems[i], systems[j]
            f = None
            if (q1.module, q1.helix_angle) == (q2.module, q2.helix_angle) and not all(rings) \
                    and (not q1.helix_angle or (q1.hand == q2.hand) == any(rings)):
                a, b = (g2, g1) if rings[0] else (g1, g2)
                try:
                    f = fit(q1, a.z, b.z, a.x, b.x, any(rings))
                except GearError:
                    f = None
            if f is None or abs(f.a - d) > 2e-3 * q1.module:
                issues.append(Issue("overlap", 0, who))
                continue
            t = math.atan2(p2.at[1] - p1.at[1], p2.at[0] - p1.at[0])
            off = _wrap(in_mesh(g1, p1, g2, p2.at, t) - p2.phase, 2 * math.pi / g2.z) * g2.r
            if abs(off) > 0.01 * g2.mn + systems[j].backlash / 2:
                issues.append(Issue("phase", 0, who))
            elif abs(p2.spin - p1.spin * g1.z / g2.z * (1 if any(rings) else -1)) > 1e-9:
                issues.append(Issue("locked", 0, who))
            else:
                values, found = _contact(q1, *((g2, g1) if rings[0] else (g1, g2)), f, -apart)
                issues += found
                pair = (j, i) if rings[0] else (i, j)
                meshes.append(Mesh(*pair, "internal" if any(rings) else "external", q1, values))
    return issues


def _worm(p: Project, detail: int) -> Design:
    """Cylindrical worm (involute, ZI) and a cylindrical helical wheel: both are helical gears cut by
    the same rack, on crossed shafts, so they touch in points and run exactly."""
    starts, s2 = p.gear1.teeth, p.gear2
    mx = p.module
    d1 = p.worm_diameter or 10 * mx
    lead = math.atan(starts * mx / d1)
    hand = 1 if p.hand == "right" else -1
    issues = []
    if lead > math.radians(30):
        issues.append(Issue("lead", 1, {"g": round(math.degrees(lead), 1)}))
    # both have the normal module mx cos(lead); heights stay multiples of the axial module
    grow = 1 / math.cos(lead)
    same = {"module": mx * math.cos(lead), "addendum": p.addendum * grow, "dedendum": p.dedendum * grow,
            "herringbone": False}
    q1 = p.model_copy(update=same | {"helix_angle": 90 - math.degrees(lead), "backlash": p.backlash / math.tan(lead)})
    q2 = p.model_copy(update=same | {"helix_angle": math.degrees(lead)})
    g1 = _round_gear(q1, 1, p.gear1, "external", 0.0, 0.0, hand, 3 * detail, least=1)
    g1.worm = True
    x2 = s2.shift * grow
    if p.center_mode == "fixed" and p.center > 0:
        x2 = (p.center - d1 / 2 - s2.teeth * mx / 2) / q2.module
    g2 = _round_gear(q2, 2, s2, "external", x2, 0.0, hand, detail)
    a = g1.r + g2.r + x2 * q2.module
    w1, w2 = p.gear1.width, s2.width
    turn = g2.twist * w2 / 2
    if p.throated:
        turn, hob = 0.0, g1.ra + (p.dedendum - p.addendum) * mx
        if w2 > 1.5 * hob:
            raise GearError("The wheel can embrace the worm up to a face width of {w} mm",
                            w=math.floor(15 * hob) / 10)
        g2 = ThroatedWheel(2, "external", s2, g2.mn, g2.alpha, g2.beta, g2.x, g2.ra, a - hob, g2.twist, g2.space,
                           g2.cutter, detail, worm_gear=g1, a=a, hob=hob, outer=g2.ra + mx)
    first = Placed(1, (a, -w1 / 2, w2 / 2), -math.pi / starts - g1.twist * w1 / 2, 1.0,
                   frame=((0.0, 0.0, -1.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0)))
    second = Placed(2, (0.0, 0.0, 0.0), -math.pi / 2 - turn, -1 / (g1.twist * g2.r))
    clear = [a - g1.ra - g2.rf, a - g2.ra - g1.rf]
    if min(clear) < 0.1 * mx - 1e-9:
        issues.append(Issue("clearance", 0, {"c": round(min(clear), 3)}))
    if abs(x2) > 1:
        issues.append(Issue("shift_large", 2, {"x": round(x2 / grow, 3)}))
    rho = math.atan(p.load.friction / math.cos(math.radians(p.pressure_angle)))
    values = {"a": a, "ratio": s2.teeth / starts, "lead_angle": math.degrees(lead), "q": d1 / mx,
              "c1": clear[0], "c2": clear[1], "jt": p.backlash, "x2": x2 / grow,
              "efficiency": math.tan(lead) / math.tan(lead + rho) * 100}
    return Design(p, [g1, g2], issues, [first, second], [Mesh(0, 1, "worm", q2, values)])


def _bevel(p: Project, detail: int) -> Design:
    s1, s2 = p.gear1, p.gear2
    m, al = p.module, math.radians(p.pressure_angle)
    be, hand = math.radians(p.helix_angle), 1 if p.hand == "right" else -1
    mn = m * math.cos(be)  # the module is the transverse one, the heights go with the normal one
    q = p.model_copy(update={"module": mn, "herringbone": False})
    p = p.model_copy(update={"herringbone": False})
    at = math.atan(math.tan(al) / math.cos(be))
    d1 = math.atan(s1.teeth / s2.teeth)
    cone = m * math.hypot(s1.teeth, s2.teeth) / 2
    issues: list[Issue] = []
    if s1.width >= 0.9 * cone:
        raise GearError("The face width reaches the apex: the cone distance is {r} mm", r=round(cone, 2))
    if s1.width > cone / 3 * 1.001:
        issues.append(Issue("face", 0, {"max": round(cone / 3, 1)}))
    gears = []
    x = s1.shift  # equal and opposite shifts keep the cones
    for i, spec, delta, shift in ((1, s1, d1, x), (2, s2, math.pi / 2 - d1, -x)):
        spec = spec.model_copy(update={"width": s1.width, "shift": shift})
        if spec.teeth < 4:
            raise GearError("Gear {n}: at least {z} teeth", n=i, z=4)
        zv = spec.teeth / math.cos(delta)
        ha, hf = (p.addendum + shift) * mn, (p.dedendum - shift) * mn
        c = Cutter.make(mn, al, p.dedendum * mn, p.fillet * mn, p.backlash / 2 * math.cos(be))
        space = external_space(zv, mn, al, be, shift, zv * m / 2 + ha, c, p.backlash / 2, detail)
        spiral = hand * (1 if i == 1 else -1) * math.tan(be) / math.sin(delta)
        b = Bevel(spec.teeth, m, delta, s1.width, ha, hf, spec.rim, bore_reach(spec), space, spiral)
        try:
            _ = b.inner
        except GearError as e:
            raise GearError(e.text, n=i) from e
        g = Gear(i, "bevel", spec, mn, al, be, shift, b.on_back(b.tip)[0], b.on_back(b.root)[0], 0.0, space, c, detail)
        g.bevel = b
        gears.append(g)
    g1, g2 = gears
    b1, b2 = g1.bevel, g2.bevel
    assert b1 and b2
    base = [b.rv * math.cos(at) for b in (b1, b2)]
    pb = math.pi * m * math.cos(at)
    line = (b1.rv + b2.rv) * math.sin(at)
    reach = [math.sqrt(b.tip**2 - rb**2) for b, rb in zip((b1, b2), base, strict=True)]
    form = [math.sqrt(max(b.space.r_form**2 - rb**2, 0.0)) for b, rb in zip((b1, b2), base, strict=True)]
    clear = (p.dedendum - p.addendum) * mn
    # the module shrinks with the teeth: the overlap counts in the middle of the face
    more, found = _ratios(q, g1, g2, (sum(reach) - line) / pb, [clear, clear], [], s1.width / (1 - s1.width / 2 / cone))
    for g, start, lowest in ((g1, line - reach[1], form[0]), (g2, line - reach[0], form[1])):
        if start < lowest - 0.01 * m:
            found.append(Issue("interference", g.index))
    values = {"ratio": s2.teeth / s1.teeth, "cone": cone, "delta1": math.degrees(d1),
              "delta2": 90 - math.degrees(d1)} | more
    placed = [Placed(1, (0.0, 0.0, 0.0), -math.pi / 2 + math.pi / s1.teeth, 1.0),
              Placed(2, (b2.height, 0.0, b1.height), 0.0, -s1.teeth / s2.teeth,
                     frame=((0.0, 1.0, 0.0), (0.0, 0.0, -1.0), (-1.0, 0.0, 0.0)))]
    return Design(p, gears, issues + found, placed, [Mesh(0, 1, "bevel", q, values)])


# --- belt, chain, spline -------------------------------------------------------------------------

def _usual(typed: float, usual: float) -> float:
    return typed if typed > 0 else usual


def _loop_length(p: Project, path: Band, pitch: float, wished: float, even: bool) -> int:
    """Whole number of teeth or links that comes closest to the wished centre distance."""
    if p.loop:
        return p.loop
    n = replace(path, a=max(wished, path.a)).length / pitch
    return 2 * round(n / 2) if even else round(n)


def _around(p: Project, gears: list[Gear], kind: str, pitch: float, rho: list[float], wished: float, size: str,
            width: float) -> tuple[Loop, list[Placed]]:
    g1, g2 = gears
    reach = [max([g.ra, *(d[2] for d in g.discs)]) for g in gears]
    least = Band(g1.r, g2.r, *rho, sum(reach) + 0.02 * pitch)  # the wheels do not touch
    n = _loop_length(p, least, pitch, wished, kind == "chain")
    path = band_for(g1.r, g2.r, *rho, n * pitch)
    if path is None or path.a < sum(reach):
        raise GearError("The belt or chain is too short for these wheels: at least {n}",
                        n=math.ceil(least.length / pitch - 1e-6))
    dz = (g1.spec.width - g2.spec.width) / 2
    # a tooth space of wheel 1 looks away from wheel 2; the middle of the other side is half a loop further
    first = Placed(1, (0.0, 0.0, 0.0), math.pi / 2, 1.0)
    second = Placed(2, (path.a, 0.0, dz), -math.pi / 2 + (math.pi / g2.z if n % 2 else 0.0), g1.z / g2.z)
    start = path.rho1 * (math.pi - path.beta)
    return Loop(path, kind, size, n, pitch, start, width, g1.spec.width / 2), [first, second]


def _belt(p: Project, detail: int) -> Design:
    gears: list[Gear] = []
    for i, s in ((1, p.gear1), (2, p.gear2)):
        if s.teeth < 8:
            raise GearError("Gear {n}: at least {z} teeth", n=i, z=8)
        b = BELTS[p.belt].groove_for(s.teeth)
        ra = s.teeth * b.pitch / (2 * math.pi) - b.pld
        try:
            space = belt_groove(b, ra)
        except GearError as e:
            raise GearError(e.text, n=i) from e
        thick = _usual(s.flange_width, max(round(0.35 * b.height * 2) / 2, 0.8))
        sides = (thick if s.flange in ("both", "front") else 0.0, thick if s.flange in ("both", "back") else 0.0)
        out = s.flange_diameter / 2 or ra + 0.5 * b.height + max(0.5, 0.1 * b.pitch)
        if any(sides) and out <= ra:
            raise GearError("Gear {n}: the flanges have to be larger than the pulley ({d} mm)", n=i, d=round(2 * ra, 3))
        gears.append(Pulley(i, "pulley", s, b.pitch / math.pi, 0.0, 0.0, 0.0, ra, ra - b.depth, 0.0, space,  # type: ignore[arg-type]
                            detail=detail, belt=b, flanges=sides, flange_radius=out))
    g1, g2 = gears
    narrow = min(p.gear1.width, p.gear2.width)
    width = _usual(p.belt_width, round(0.95 * narrow, 2))
    loop, placed = _around(p, gears, "belt", b.pitch, [g1.r, g2.r], _usual(p.wished, 2 * (g1.r + g2.r)), p.belt, width)
    small, wrap = min(zip((g1, g2), loop.path.wrap, strict=True), key=lambda q: q[0].z)
    inside = small.z * wrap / (2 * math.pi)
    issues = [Issue("belt_teeth", small.index, {"n": round(inside, 1)})] if inside < 6 else []
    values = {"a": loop.path.a, "ratio": g2.z / g1.z, "loop": loop.count, "loop_length": loop.count * b.pitch,
              "belt_width": width, "wrap": math.degrees(wrap), "inside": inside}
    return Design(p, gears, issues, placed, [Mesh(0, 1, "belt", p, values)], loop=loop)


def _chain(p: Project, detail: int) -> Design:
    c = CHAINS[p.chain]
    wide = (0.93 if c.pitch <= 12.7 else 0.95) * c.inside
    gears: list[Gear] = []
    for i, s in ((1, p.gear1), (2, p.gear2)):
        if s.teeth < 9:
            raise GearError("Gear {n}: at least {z} teeth", n=i, z=9)
        space, ra, rf = chain_groove(c, s.teeth)
        s = s.model_copy(update={"width": round(wide, 2)})
        gears.append(Sprocket(i, "sprocket", s, c.pitch / math.pi, 0.0, 0.0, 0.0, ra, rf, 0.0, space,  # type: ignore[arg-type]
                              detail=detail, chain=c))
    g1, g2 = gears
    rho = [g.z * c.pitch / (2 * math.pi) for g in gears]
    loop, placed = _around(p, gears, "chain", c.pitch, rho, _usual(p.wished, 30 * c.pitch), p.chain, c.over)
    small, wrap = min(zip((g1, g2), loop.path.wrap, strict=True), key=lambda q: q[0].z)
    issues = [Issue("few_teeth", small.index)] if small.z < 17 else []
    if loop.count % 2:
        issues.append(Issue("odd_links", 0, {"n": loop.count}))
    values = {"a": loop.path.a, "ratio": g2.z / g1.z, "links": loop.count, "loop_length": loop.count * c.pitch,
              "wrap": math.degrees(wrap), "inside": small.z * wrap / (2 * math.pi)}
    return Design(p, gears, issues, placed, [Mesh(0, 1, "chain", p, values)], loop=loop)


def spline_teeth(d: float, m: float) -> int:
    """DIN 5480: the profile shift has to come out between -0.05 and 0.45; even numbers are preferred."""
    top = math.floor(d / m - 1 + 1e-9)
    return top if top % 2 == 0 or top - 1 < d / m - 2 - 1e-9 else top - 1


def _spline(p: Project, detail: int) -> Design:
    """Involute spline after DIN 5480: shaft and hub, centred on their flanks."""
    m, d = p.module, p.spline_diameter
    z = p.spline_teeth or spline_teeth(d, m)
    if z < 6:
        raise GearError("The spline gets {z} teeth, at least 6 are needed: use a smaller module", z=z)
    if z > 500:
        raise GearError("The spline gets {z} teeth, at most {max} are possible: use a larger module", z=z, max=500)
    x = (d / m - z - 1.1) / 2
    q = p.model_copy(update={"pressure_angle": 30.0, "helix_angle": 0.0, "herringbone": False, "addendum": 0.45,
                             "dedendum": 0.55, "fillet": 0.16})
    s1, s2 = (s.model_copy(update={"teeth": z, "shift": x}) for s in (p.gear1, p.gear2))
    g1 = _round_gear(q, 1, s1, "external", x, 0, 1, detail)
    g2 = _round_gear(q, 2, s2, "internal", x, 0, 1, detail, g1.ra)
    issues = [Issue("spline_shift", 0, {"x": round(x, 3)})] if not -0.0501 <= x <= 0.4501 else []
    placed = [Placed(1, (0.0, 0.0, 0.0), 0.0, 1.0),
              Placed(2, (0.0, 0.0, (s1.width - s2.width) / 2), math.pi / z, 1.0)]
    values = {"db_ref": d, "c1": g2.rf - g1.ra, "c2": g2.ra - g1.rf, "bearing_h": g1.ra - g2.ra,
              "bearing_l": min(s1.width, s2.width), "jt": p.backlash}
    return Design(q, [g1, g2], issues, placed, [Mesh(0, 1, "spline", q, values)])


# --- warnings ------------------------------------------------------------------------------------

def _gear_issues(g: Gear, p: Project) -> list[Issue]:
    out = []
    if g.shape != "rack" and g.space and g.space.undercut and not g.worm:
        zv = g.z / math.cos(g.bevel.delta) if g.bevel else g.z
        depth = p.dedendum - g.cutter.rho / g.mn * (1 - math.sin(g.alpha)) if g.cutter else 1
        need = depth - zv * math.sin(g.alpha_t) ** 2 / (2 * math.cos(g.beta))
        out.append(Issue("undercut", g.index, {"x": math.ceil(need * 100) / 100}))
    tip = tip_thickness(g)
    wheel = isinstance(g, (Pulley, Sprocket, Carrier))
    if tip <= 0:
        out.append(Issue("pointed", g.index))
    elif tip < 0.2 * g.mn and not wheel:
        out.append(Issue("thin_tip", g.index, {"s": round(tip, 3), "min": round(0.2 * g.mn, 3)}))
    if g.bore:
        wall = g.rf - bore_reach(g.spec)
        if g.bevel:
            wall *= g.bevel.k
        if wall <= 0:
            raise GearError("Gear {n}: the bore cuts into the teeth", n=g.index)
        if wall < 1.2 * g.mn:
            out.append(Issue("bore_thin", g.index, {"t": round(wall, 2)}))
    s = g.spec
    if g.shape not in ("internal", "rack") and s.hub_diameter and s.hub_length and not g.hub:
        out.append(Issue("hub_small", g.index))
    if s.holes and s.hole_diameter and g.outside and not g.holes:
        out.append(Issue("holes", g.index))
    return out


def tip_thickness(g: Gear) -> float:
    """Normal section."""
    if g.bevel:
        return 2 * g.ra * (math.pi / g.z - g.bevel.tip_angle()) * math.cos(g.beta)
    return g.tip_thickness * math.cos(g.beta)


def _ring_collision(g1: Gear, g2: Gear, a: float, aw: float) -> list[Issue]:
    """Do the pinion's tips hit the ring's tips outside the line of action (trochoid interference)?"""
    def acos(v: float) -> float:
        return math.acos(max(-1.0, min(1.0, v)))

    if g1.ra + a <= g2.ra:
        return []
    al1 = math.acos(g1.rb / g1.ra)
    al2 = math.acos(min(g2.rb / g2.ra, 1.0))
    t1 = acos((g2.ra**2 - g1.ra**2 - a * a) / (2 * a * g1.ra)) + inv(al1) - inv(aw)
    t2 = acos((a * a + g2.ra**2 - g1.ra**2) / (2 * a * g2.ra))
    return [] if t1 * g1.z / g2.z + inv(aw) - inv(al2) >= t2 else [Issue("trochoid", g2.index)]


# --- for the UI ----------------------------------------------------------------------------------

def _flat(pts: list[Any]) -> list[float]:
    return [round(v, 5) for p in pts for v in p]


def gear_values(g: Gear, p: Project) -> dict[str, float]:
    """The table of one gear."""
    from .accuracy import tolerances

    s = g.spec
    v: dict[str, float] = {"z": g.z, "x": g.x, "h": abs(g.ra - g.rf), "volume": g.volume(), "tip": tip_thickness(g)}
    if g.shape == "rack":
        x0, x1 = g.rack_ends()
        return v | {"length": x1 - x0, "pitch": g.pitch, "height": g.ra - g.rf + s.rim}
    if isinstance(g, Carrier):
        return {"volume": g.volume(), "d": 2 * g.r, "outer": 2 * g.ra, "pins": g.z, "pin_d": 2 * g.pin_radius,
                "pin_l": g.pin_length}
    if isinstance(g, (Pulley, Sprocket)):
        del v["x"]
        v |= {"d": 2 * g.r, "da": 2 * g.ra, "df": 2 * g.rf, "pitch": g.pitch}
        if isinstance(g, Pulley):
            return v | ({"flange_d": 2 * g.flange_radius} if any(g.flanges) else {})
        roller = g.chain.roller  # measured over two rollers in opposite spaces
        return v | {"pin": roller, "over_pins": 2 * g.r * (math.cos(math.pi / 2 / g.z) if g.z % 2 else 1) + roller}
    if g.bevel:
        b = g.bevel
        return v | {"h": b.ha + b.hf, "d": 2 * g.r, "da": 2 * g.ra, "df": 2 * g.rf, "delta": math.degrees(b.delta),
                    "delta_a": math.degrees(b.delta + math.atan(b.ha / b.cone)),
                    "delta_f": math.degrees(b.delta - math.atan(b.hf / b.cone)), "zv": b.z / math.cos(b.delta)}
    assert g.space
    v |= {"d": 2 * g.r, "da": 2 * g.ra, "df": 2 * g.rf, "db": 2 * g.rb, "dform": 2 * g.space.r_form}
    if g.beta:
        v["lead"] = 2 * math.pi * g.r / math.tan(g.beta)
    if g.shape == "internal":
        v["outer"] = 2 * g.rim_radius
    if g.worm:
        v["x"] = 0.0
        return v | {"pitch": math.pi * p.module}
    if isinstance(g, ThroatedWheel):  # the measurements belong to cylinders
        return v | {"throat_r": g.throat, "outer": 2 * g.outer, "df": 2 * g.rf}
    limits = p.thick_upper or p.thick_lower
    if p.kind != "spline" and (w := span(g)):
        v |= {"span_k": w[0], "span": w[1]}
        if limits:
            v |= {"span_max": span(g, p.thick_upper / 1000)[1], "span_min": span(g, p.thick_lower / 1000)[1]}
    if m := over_pins(g, p.pin):
        v |= {"pin": m[0], "over_pins": m[1]}
        if limits:
            both = over_pins(g, p.pin, p.thick_upper / 1000), over_pins(g, p.pin, p.thick_lower / 1000)
            if both[0] and both[1]:  # an allowance may leave no tooth to measure
                v |= {"pins_max": both[0][1], "pins_min": both[1][1]}
    if p.kind == "spline":
        return v  # ISO 1328 is for gears
    return v | tolerances(2 * g.r, s.width, g.mn, p.quality)


def _body(g: Gear) -> dict[str, Any]:
    """What the 3D preview needs. Closed loops, x, y, x, y..."""
    circle = [(math.cos(math.radians(2 * i)), math.sin(math.radians(2 * i))) for i in range(180)]
    out: dict[str, Any] = {"holes": []}
    inner: list[Point] = flatten(g.bore, math.radians(2.5))
    if inner and math.dist(inner[0], inner[-1]) < 1e-7:
        inner.pop()
    if isinstance(g, ThroatedWheel):
        zs = g.levels(12)
        out["stack"] = {"z": zs, "loops": [_flat(g.one_pitch(z)) for z in zs]}
    if g.discs:
        out["discs"] = [list(d) for d in g.discs]
    if g.relief:
        out["relief"] = [list(q) for q in g.relief]
    if g.bevel:
        b = g.bevel
        back = b.loop()
        out["bevel"] = {"back": _flat(back), "front": _flat(b.small(back)), "spiral": b.spiral, "k": b.k,
                        "height": b.height, "inner_back": list(b.on_back(b.inner)),
                        "inner_front": list(b.on_front(b.inner))}
        out["outer"] = []
    elif g.shape == "internal":
        out["outer"] = _flat([(g.rim_radius * x, g.rim_radius * y) for x, y in circle])
        out["holes"] = [_flat(g.teeth_loop())]
    else:
        out["outer"] = _flat(g.teeth_loop())
    if inner:
        out["holes"].append(_flat(inner))
    out["holes"] += [_flat(h.flat(math.radians(4))[:-1]) for h in g.holes if isinstance(h, Arc)]
    if key := key_solid(g):
        out["key"] = dict(zip(("width", "y0", "y1", "z", "length"), key, strict=True))
    return out


def key_solid(g: Gear) -> tuple[float, float, float, float, float] | None:
    """Width, bottom, top, start and length of the key of this gear, when it is to be drawn."""
    if not (g.bore and g.spec.bore_type == "keyway" and g.spec.key):
        return None
    z = g.bevel.faces[0] - (g.hub[1] if g.hub else 0) if g.bevel else 0.0
    return *key_box(g.spec), z, g.spec.key_length or auto_values(g.spec)["key_length"]


def hand_of(g: Gear) -> str:
    turn = g.bevel.spiral if g.bevel else g.twist
    return "" if not g.beta else "right" if turn > 0 else "left"


def _loop_data(q: Loop) -> dict[str, Any]:
    path = q.path
    out = {"kind": q.kind, "count": q.count, "pitch": q.pitch, "start": q.start, "width": q.width, "z": q.z,
           "r1": path.r1, "r2": path.r2, "rho1": path.rho1, "rho2": path.rho2, "a": path.a,
           "moves": can_move(q)}
    if q.kind == "belt":
        b = BELTS[q.size]
        return out | {"belt": {"pld": b.pld, "outer": b.height - b.tooth - b.pld, "tooth": _flat(tooth_points(q))}}
    c = CHAINS[q.size]
    return out | {"chain": {"roller": c.roller, "pin": c.pin, "plate": c.plate, "waist": WAIST,
                            "heights": list(chain_heights(q.size))}}


def gear_data(g: Gear, p: Project) -> dict[str, Any]:
    s = g.spec
    return {
        "index": g.index, "shape": g.shape, "teeth": g.z, "width": s.width, "twist": g.twist,
        "herringbone": g.herringbone, "chamfer": g.chamfer, "tip": g.ra, "worm": g.worm,
        "hub": {"d": g.hub[0], "length": g.hub[1]} if g.hub and not g.discs else None,
        "hand": hand_of(g), "color": s.color,
        "circles": {} if g.shape == "rack" else {
            "d": g.r, "da": g.ra, "df": g.rf, "db": g.rb if g.alpha and not g.bevel else 0},
        "auto": auto_values(s), "values": {k: round(v, 6) for k, v in gear_values(g, p).items()}, **_body(g),
    }


def system_of(d: Design, g: Gear) -> Project:
    """The project with the module of this gear (trains mix them)."""
    own = d.project.kind in ("worm", "bevel", "belt", "chain")
    return d.project.model_copy(update={"module": d.project.module if own else g.mn})


def brief(d: Design) -> dict[str, Any]:
    """The results without the shapes, for the command line and the MCP server."""
    full = to_dict(d)
    return {"summary": full["summary"],
            "meshes": [{"gears": [full["placed"][m["a"]]["part"], full["placed"][m["b"]]["part"]], "kind": m["kind"],
                        **m["values"]} for m in full["meshes"]],
            "gears": [{"shape": g["shape"], "hand": g["hand"], **g["values"]} for g in full["gears"]],
            "strength": full["strength"],
            "issues": [{"level": i["level"], "gear": i["gear"], "text": i["text"].format(**i["vars"])}
                       for i in full["issues"]]}


def view_detail(p: Project) -> int:
    """How fine the 3D view gets its curves: round to the eye, and still quick for wheels with many teeth."""
    if p.kind == "train":
        teeth = sum(g.teeth for g in p.train)
    elif p.kind == "spline":
        teeth = 2 * (p.spline_teeth or spline_teeth(p.spline_diameter, p.module))
    elif p.kind == "planetary":
        teeth = 2 * p.gear1.teeth + 3 * p.gear2.teeth
    else:
        teeth = p.gear1.teeth + (p.gear2.teeth if p.kind != "single" else 0)
    return 3 if teeth <= 200 else 2 if teeth <= 450 else 1


def to_dict(d: Design) -> dict[str, Any]:
    from .strength import check

    order = {"error": 0, "warn": 1}
    seen, issues = set(), []
    for i in sorted((i.to_dict() for i in d.issues), key=lambda i: order[i["level"]]):
        key = repr(i)
        if key not in seen:
            seen.add(key)
            issues.append(i)
    return {
        "kind": d.project.kind,
        "gears": [gear_data(g, system_of(d, g)) for g in d.gears],
        "placed": [{"part": p.part, "at": list(p.at), "phase": p.phase, "spin": p.spin, "orbit": p.orbit,
                    "slide": p.slide, "frame": [v for axis in p.frame for v in axis]} for p in d.placed],
        "meshes": [{"a": m.a, "b": m.b, "kind": m.kind, "values": {k: round(v, 6) for k, v in m.values.items()}}
                   for m in d.meshes],
        "summary": {k: round(v, 6) for k, v in d.summary.items()},
        "loop": _loop_data(d.loop) if d.loop else None,
        "strength": check(d) if d.project.load.on else [],
        "issues": issues,
    }


__all__ = ["Design", "Gear", "Issue", "Loop", "Mesh", "Placed", "brief", "clamp", "design", "gear_values", "hand_of",
           "key_solid", "to_dict", "view_detail"]
