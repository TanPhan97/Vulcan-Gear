"""Exact outlines of a timing belt and of a roller chain that lie around their two wheels.

The 3D preview gets one tooth of the belt from here, SOLIDWORKS the whole outline.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from .curves import Arc, Line, Point, Segment, flatten, mirrored
from .drives import BELTS, CHAINS, Band, Belt, belt_side

if TYPE_CHECKING:
    from .design import Loop

WAIST = 0.68  # half height of a link plate in its middle, times the radius of its ends
# Of the pitch: a belt tooth is narrower than the tooth space of the pulley. The steep HTD teeth need more, or
# they would cut into the pulley where the belt runs onto it.
PLAY = {"curved": 0.03, "round": 0.065, "flat": 0.07}
MOST_TEETH = 600  # of a belt that gets real teeth in SOLIDWORKS
MOST_MOVING = 300  # teeth or links that are components of their own and follow the wheels
LOOSE = {"curved": 0.98, "round": 1.0, "flat": 1.0}  # size of a separate tooth, which stays stiff while it runs in
GRIP = 0.1  # of the pitch: so far before and behind its middle a separate tooth is held on the path
HOLE = 1.03  # of an inner link, times the diameter of the pin


def tooth_of(q: Loop) -> list[Segment]:
    """The teeth of this belt. A tooth keeps its straight foot on a pulley and so sits deeper in the groove than
    the belt beside it: where a small pulley has no room for that, the teeth get lower."""
    b = BELTS[q.size]
    half = belt_tooth(b)[-1].b[0]
    lower = 0.0
    for r in (q.path.r1, q.path.r2):
        room = b.groove_for(round(2 * math.pi * r / b.pitch)).depth - b.tooth
        lower = max(lower, half * half / (2 * (r - b.pld)) - room)
    return belt_tooth(replace(b, tooth=b.tooth - lower))


def belt_tooth(b: Belt) -> list[Segment]:
    """One tooth of a belt that lies straight, from left to right: x along the belt, y = height above the
    ground between the teeth. It is the groove of an endlessly large pulley, less the play."""
    play = PLAY[b.form] * b.pitch
    k = 1.0
    if b.form == "curved":
        k = 1 - play / b.width
        b = replace(b, tooth=b.tooth / k)  # narrower, not lower
    else:
        b = replace(b, depth=b.tooth, width=b.width - play, root=b.root - (play / 2 if b.form == "round" else 0))
    half = b.half
    # the groove hangs from y = 0; the tooth stands: turned by half a turn, and a little narrower
    side = belt_side(b, (half, -b.edge), (0.0, -b.tooth + b.root), (half, 0.0))
    right = [_similar(s, k, 0.0) for s in side]
    return [*(_flipped(s) for s in right), *(_flipped(mirrored(s)) for s in reversed(right))]


def _similar(s: Segment, k: float, a: float, at: Point = (0.0, 0.0)) -> Segment:
    """Scaled, turned and shifted."""
    c, n = k * math.cos(a), k * math.sin(a)

    def to(p: Point) -> Point:
        return at[0] + c * p[0] - n * p[1], at[1] + n * p[0] + c * p[1]

    if isinstance(s, Line):
        return Line(to(s.a), to(s.b))
    assert isinstance(s, Arc)
    return Arc(to(s.c), k * s.r, s.a0 + a, s.a1 + a)


def _flipped(s: Segment) -> Segment:
    return _similar(s, 1.0, math.pi)


def strip(path: Band, s0: float, s1: float, off: float) -> list[Segment]:
    """The line beside the pitch line from s0 to s1 (> s0), `off` further out."""
    out: list[Segment] = []
    long = path.length
    turns = math.floor(s0 / long)
    s, end = s0 - turns * long, s1 - turns * long
    b = path.beta
    ends = [*path.stops, long]
    lap = 0.0
    while s < end - 1e-9:
        i = next((i for i, e in enumerate(ends) if s - lap < e - 1e-9), 0)
        if s - lap >= long - 1e-9:
            lap += long
            continue
        to = min(end, lap + ends[i])
        u, v = s - lap, to - lap
        if i == 0:
            out.append(Arc((0.0, 0.0), path.r1 + off, b + u / path.rho1, b + v / path.rho1))
        elif i == 2:
            t0, t1 = (-b + (w - ends[1]) / path.rho2 for w in (u, v))
            out.append(Arc((path.a, 0.0), path.r2 + off, t0, t1))
        else:
            (x, y), t = path.at(ends[0]) if i == 1 else path.at(ends[2])
            way = -math.sin(t), math.cos(t)  # counter-clockwise
            x, y = _beside((x, y), t, off)
            one, two = ((x + way[0] * (w - ends[i - 1]), y + way[1] * (w - ends[i - 1])) for w in (u, v))
            out.append(Line(one, two))
        s = to
    return out


def tooth_places(q: Loop) -> list[float]:
    return [q.start + i * q.pitch for i in range(q.count)]


def belt_outline(q: Loop, teeth: bool = True) -> tuple[list[Segment], list[Segment]]:
    """Outside and inside of the belt, both closed and counter-clockwise. A tooth keeps its shape on the
    pulley; its foot is as wide as the ground of the belt has become there."""
    b, path = BELTS[q.size], q.path
    outside = strip(path, 0.0, path.length, b.height - b.tooth - b.pld)
    if not teeth:
        return outside, strip(path, 0.0, path.length, -b.pld)
    tooth = tooth_of(q)
    half = tooth[-1].b[0]
    inside: list[Segment] = []
    for s in tooth_places(q):
        (p, tp), (r, tr) = path.at(s - half), path.at(s + half)
        p, r = _beside(p, tp, -b.pld), _beside(r, tr, -b.pld)
        k, a = math.dist(p, r) / (2 * half), math.atan2(r[1] - p[1], r[0] - p[0])
        middle = (p[0] + r[0]) / 2, (p[1] + r[1]) / 2
        inside += [_similar(t, k, a, middle) for t in tooth]
        inside += strip(path, s + half, s + q.pitch - half, -b.pld)
    return outside, inside


def _beside(p: Point, out: float, off: float) -> Point:
    return p[0] + off * math.cos(out), p[1] + off * math.sin(out)


@dataclass(frozen=True)
class Layer:
    """Closed outlines that all go from z0 to z1 (from the middle of the chain; z0 < z1)."""

    name: str
    z0: float
    z1: float
    outlines: list[list[Segment]]

    @property
    def volume(self) -> float:
        return (self.z1 - self.z0) * sum(exact_area(o) for o in self.outlines)


def chain_heights(size: str) -> tuple[float, float, float, float, float]:
    """Half of: the rollers' length, over the inner plates, the inside and outside of the outer plates, the pins."""
    c = CHAINS[size]
    a = c.inside / 2
    thick = max((c.inner - c.inside) / 2, 0.05 * c.inside)
    low = a + 1.03 * thick
    return a, a + thick, low, low + thick, max(c.over / 2, low + 1.2 * thick)


def link(p: Point, q: Point, r: float) -> list[Segment]:
    """Outline of the plate over two pins."""
    t = math.atan2(q[1] - p[1], q[0] - p[0])
    a = math.pi - math.asin(WAIST)
    one, two = Arc(q, r, t - a, t + a), Arc(p, r, t + math.pi - a, t + math.pi + a)
    return [one, Line(one.b, two.a), two, Line(two.b, one.a)]


def chain_layers(q: Loop) -> list[Layer]:
    """Every layer lies between two heights, so that nothing overlaps. Needs an even number of links."""
    c = CHAINS[q.size]
    pins = [q.path.at(s)[0] for s in tooth_places(q)]
    pairs = list(zip(pins, pins[1:] + pins[:1], strict=True))
    inner, outer = ([link(p, r, c.plate / 2) for p, r in pairs[k::2]] for k in (0, 1))
    rollers: list[list[Segment]] = [[Arc(p, c.roller / 2, 0, 2 * math.pi)] for p in pins]
    round_pins: list[list[Segment]] = [[Arc(p, c.pin / 2, 0, 2 * math.pi)] for p in pins]
    z = chain_heights(q.size)
    out = [Layer("Rollers", -z[0], z[0], rollers)]
    for front, back, a, b, what in (
            ("Front inner plates", "Back inner plates", z[0], z[1], inner),
            ("Front pins", "Back pins", z[1], z[2], round_pins),
            ("Front outer plates", "Back outer plates", z[2], z[3], outer),
            ("Front pin ends", "Back pin ends", z[3], z[4], round_pins)):
        out += [Layer(front, -b, -a, what), Layer(back, a, b, what)]
    return out


# --- a loop of separate teeth or links, which can move in SOLIDWORKS ------------------------------

def can_move(q: Loop) -> bool:
    return q.count <= MOST_MOVING and (q.kind == "belt" or q.count % 2 == 0)


def guide(q: Loop) -> tuple[Band, float]:
    """The path of a chain pattern and the place of the first tooth or pin on it. SOLIDWORKS measures the pitch
    as a chord: on the pitch circle of a pulley its teeth would run ahead of the grooves."""
    if q.kind == "chain":
        return q.path, q.start
    p = q.path

    def radius(r: float) -> float:
        """Where the chords over one tooth and to the next one make the angle of one pitch."""
        low, high = r, 1.5 * r
        for _ in range(60):
            mid = (low + high) / 2
            angle = 2 * math.asin(GRIP * q.pitch / mid) + 2 * math.asin((0.5 - GRIP) * q.pitch / mid)
            low, high = (mid, high) if angle > q.pitch / r else (low, mid)
        return low

    r1, r2 = radius(p.r1), radius(p.r2)
    out = replace(p, r1=r1, r2=r2)
    return out, q.start + (p.beta - out.beta) * p.rho1


def loose_tooth(q: Loop) -> list[Segment]:
    """Closed outline of one tooth as a part of its own: the path runs through the origin along x, the inside of
    the loop is above. It cannot shrink on the pulleys as the ground of the belt does, so it is a little smaller,
    and its foot is cut off where it would reach into the belt on one of the wheels."""
    b, path, own = BELTS[q.size], q.path, guide(q)[0]
    half = tooth_of(q)[-1].b[0]
    # its middle is a little further in than the path
    feet = [math.sqrt(big**2 - (GRIP * q.pitch) ** 2) - (r - b.pld) * math.cos(half / r)
            for r, big in ((path.r1, own.r1), (path.r2, own.r2))]
    k = min((r - b.pld) * math.sin(half / r) / half for r in (path.r1, path.r2)) * LOOSE[b.form]
    tooth = [_similar(s, k, 0.0, (0.0, min(feet))) for s in tooth_of(q)]
    left = _above(tooth, max(feet))
    tooth = [_back(s) for s in _above([_back(s) for s in reversed(left)], max(feet))]
    return [*reversed(tooth), Line(tooth[0].b, tooth[-1].a)]


def _back(s: Segment) -> Segment:
    if isinstance(s, Line):
        return Line(s.b, s.a)
    assert isinstance(s, Arc)
    return Arc(s.c, s.r, s.a1, s.a0)


def _above(line: list[Segment], y: float) -> list[Segment]:
    """Without the part before the line first gets higher than y."""
    n = next(i for i, s in enumerate(line) if s.b[1] > y)
    first = line[n]

    def rest(t: float) -> Segment:
        if isinstance(first, Line):
            (x0, y0), (x1, y1) = first.a, first.b
            return Line((x0 + t * (x1 - x0), y0 + t * (y1 - y0)), first.b)
        assert isinstance(first, Arc)
        return Arc(first.c, first.r, first.a0 + t * (first.a1 - first.a0), first.a1)

    low, high = 0.0, 1.0
    if first.a[1] < y:
        for _ in range(60):
            mid = (low + high) / 2
            low, high = (mid, high) if rest(mid).a[1] < y else (low, mid)
    return [rest(low), *line[n + 1:]]


def loose_link(q: Loop, outer: bool) -> list[Layer]:
    """One link as a part of its own, with its middle at the origin and its pins on the x axis."""
    c, z = CHAINS[q.size], chain_heights(q.size)
    pins = (-q.pitch / 2, 0.0), (q.pitch / 2, 0.0)

    def rings(r: float) -> list[list[Segment]]:
        return [[Arc(p, r, 0, 2 * math.pi)] for p in pins]

    plate = [link(*pins, c.plate / 2)]
    if outer:
        return [Layer("Pins", -z[4], z[4], rings(c.pin / 2)),
                Layer("Front plate", -z[3], -z[2], plate), Layer("Back plate", z[2], z[3], plate)]
    holes = rings(c.pin / 2 * HOLE)
    return [Layer("Rollers", -z[0], z[0], rings(c.roller / 2) + holes),
            Layer("Front plate", -z[1], -z[0], plate + holes), Layer("Back plate", z[0], z[1], plate + holes)]


def loose_volumes(q: Loop) -> list[float]:
    """mm3 of the parts of a loop that moves: belt and tooth, or inner and outer link."""
    if q.kind == "belt":
        outside, inside = belt_outline(q, False)
        return [q.width * (exact_area(outside) - exact_area(inside)), q.width * abs(exact_area(loose_tooth(q)))]
    c, z = CHAINS[q.size], chain_heights(q.size)
    plates = exact_area(link((0.0, 0.0), (q.pitch, 0.0), c.plate / 2)) * 2 * (z[1] - z[0])
    hole = 2 * math.pi * (c.pin / 2 * HOLE) ** 2
    inner = plates + 2 * math.pi * (c.roller / 2) ** 2 * 2 * z[0] - hole * 2 * z[1]
    return [inner, plates + 2 * math.pi * (c.pin / 2) ** 2 * 2 * (z[4] - z[3] + z[2])]


def reach_of(q: Loop) -> float:
    """From the middle of a tooth or link to the points that run on the path."""
    return (GRIP if q.kind == "belt" else 0.5) * q.pitch


# SOLIDWORKS turns a tooth around when one of its two points has just passed the end of an arc of the path. The
# teeth are then moved on by one of these parts of the pitch, until none is turned around.
ASIDE = (0, 0.013, -0.013, 0.026, -0.026, 0.04, -0.04)


def leaders(q: Loop, turn: float, aside: float = 0.0) -> list[tuple[Point, float]]:
    """Place and direction of the first tooth, or of the first inner and the first outer link, after wheel 1 has
    turned by `turn`; the pattern follows them. They stay within one period from the place where the path
    starts: an element in the middle of the pattern that crosses it can be misplaced. `aside`: see ASIDE.
    VulcanGearAddin.cs does the same."""
    path, start = guide(q)
    way = path.rho1 * turn + aside * q.pitch
    period, reach = (1 if q.kind == "belt" else 2) * q.pitch, reach_of(q)
    out = []
    for k in range(1 if q.kind == "belt" else 2):
        s = start + (way + k * q.pitch) % period
        first = s - reach if q.kind == "belt" else s
        a, b = path.at(first)[0], path.at(first + 2 * reach)[0]
        out.append((((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.atan2(b[1] - a[1], b[0] - a[0])))
    return out


def motion(q: Loop, phase: float) -> str:
    """What the add-in has to know to let the loop follow wheel 1, which stands at `phase` when it starts."""
    path, start = guide(q)
    numbers = path.r1, path.r2, path.rho1, path.rho2, path.a, start, q.pitch, q.z, phase, reach_of(q)
    return ";".join([q.kind, *(repr(float(v)) for v in numbers)])


def exact_area(outline: Iterable[Segment]) -> float:
    """Of lines and arcs, without flattening."""
    total = 0.0
    for s in outline:
        (x0, y0), (x1, y1) = s.a, s.b
        if isinstance(s, Arc):
            total += s.r * (s.r * (s.a1 - s.a0) + s.c[0] * (math.sin(s.a1) - math.sin(s.a0))
                            - s.c[1] * (math.cos(s.a1) - math.cos(s.a0)))
        else:
            total += x0 * y1 - x1 * y0
    return total / 2


def has_teeth(q: Loop) -> bool:
    return q.count <= MOST_TEETH


def volume(q: Loop) -> float:
    """mm3 of what SOLIDWORKS is asked to make."""
    if q.kind == "chain":
        return sum(layer.volume for layer in chain_layers(q))
    outside, inside = belt_outline(q, has_teeth(q))
    return q.width * (exact_area(outside) - exact_area(inside))


def tooth_points(q: Loop) -> list[Point]:
    """One belt tooth for the preview: finer when there are few of them."""
    step = math.radians(5 if q.count <= 250 else 10 if q.count <= 600 else 20)
    return flatten(tooth_of(q), step)


def gaps(outline: list[Segment]) -> float:
    """Largest distance between the end of a piece and the start of the next one."""
    near: Callable[[Segment, Segment], float] = lambda s, t: math.dist(s.b, t.a)  # noqa: E731
    return max(near(s, t) for s, t in zip(outline, outline[1:] + outline[:1], strict=True))
