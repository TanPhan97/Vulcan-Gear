"""Explaining figures of the handbook, drawn from the same tooth geometry as the parts.

Every figure is a Sheet (drawing.py): as SVG in the window and as a picture in the Word file. Angles in
degrees, lengths in mm of the example gear; `h` is the height of the letters in the same unit.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable

from .curves import Point, flatten
from .design import Design, design
from .drawing import Arrow, Dim, Entity, Hatch, Layer, Poly, Sheet, Text
from .drives import BELTS, CHAINS, Pulley, Sprocket
from .loops import belt_outline, link
from .model import GearSpec, Project, _standard_key
from .strength import LIFE, Wheel, root
from .words import Lang

G = GearSpec
Box = tuple[float, float, float, float]


def polar(r: float, a: float, c: Point = (0.0, 0.0)) -> Point:
    return c[0] + r * math.cos(math.radians(a)), c[1] + r * math.sin(math.radians(a))


def _part(a: Point, b: Point, box: Box) -> tuple[Point, Point] | None:
    """The piece of a line inside of the box."""
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - box[0]), (dx, box[2] - a[0]), (-dy, a[1] - box[1]), (dy, box[3] - a[1])):
        if p == 0:
            if q < 0:
                return None
        elif p < 0:
            t0 = max(t0, q / p)
        else:
            t1 = min(t1, q / p)
    return ((a[0] + t0 * dx, a[1] + t0 * dy), (a[0] + t1 * dx, a[1] + t1 * dy)) if t0 < t1 else None


def clip(pts: list[Point], box: Box) -> list[list[Point]]:
    out: list[list[Point]] = []
    for a, b in zip(pts, pts[1:], strict=False):
        if piece := _part(a, b, box):
            if out and math.dist(out[-1][-1], piece[0]) < 1e-9:
                out[-1].append(piece[1])
            else:
                out.append(list(piece))
    return out


def clip_area(pts: list[Point], box: Box) -> list[Point]:
    """A closed outline cut off at the box (Sutherland and Hodgman)."""
    for i, limit, sign in ((0, box[0], 1), (0, box[2], -1), (1, box[1], 1), (1, box[3], -1)):
        out: list[Point] = []
        for a, b in zip(pts, [*pts[1:], *pts[:1]], strict=True):
            da, db = sign * (a[i] - limit), sign * (b[i] - limit)
            if da >= 0:
                out.append(a)
            if da * db < 0:
                t = da / (da - db)
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        pts = out
        if not pts:
            return []
    return pts


def turned(pts: Iterable[Point], degrees: float, at: Point = (0.0, 0.0)) -> list[Point]:
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return [(x * c - y * s + at[0], x * s + y * c + at[1]) for x, y in pts]


class Fig:
    def __init__(self, lang: Lang, h: float) -> None:
        self.lang, self.h = lang, h
        self.items: list[Entity] = []

    def t(self, en: str, vi: str) -> str:
        return vi if self.lang == "vi" else en

    def line(self, *pts: Point, layer: Layer = "OUTLINE", closed: bool = False) -> None:
        self.items.append(Poly(list(pts), closed, layer))

    def curve(self, pts: list[Point], box: Box | None = None, layer: Layer = "OUTLINE") -> None:
        for piece in clip(pts, box) if box else [pts]:
            self.items.append(Poly(piece, layer=layer))

    def solid(self, pts: list[Point], box: Box | None = None, line: bool = True, fill: Layer = "SHADE") -> None:
        """A body: light filling and its outline, which stays open where the box cuts it."""
        area = clip_area(pts, box) if box else pts
        if area:
            self.items.append(Poly(area, True, fill))
        if line:
            self.curve([*pts, pts[0]], box)

    def arc(self, r: float, a0: float, a1: float, c: Point = (0.0, 0.0), layer: Layer = "THIN") -> None:
        n = max(8, int(abs(a1 - a0) / 1.5))
        self.items.append(Poly([polar(r, a0 + (a1 - a0) * i / n, c) for i in range(n + 1)], layer=layer))

    def arrow(self, a: Point, b: Point, both: bool = False, layer: Layer = "ACCENT") -> None:
        self.items.append(Arrow(a, b, both, layer))

    def label(self, at: Point, text: str, anchor: str = "left", layer: Layer = "TEXT") -> None:
        self.items.append(Text(at, text, self.h, anchor, layer, True))  # type: ignore[arg-type]

    def lead(self, tip: Point, at: Point, text: str, layer: Layer = "THIN") -> None:
        """A note at `at` with an arrow to `tip`."""
        self.arrow(at, tip, layer=layer)
        left = at[0] < tip[0]
        up = abs(at[1] - tip[1]) > 2 * abs(at[0] - tip[0])
        dy = (0.4 * self.h if at[1] > tip[1] else -1.4 * self.h) if up else -0.4 * self.h
        dx = 0.0 if up else (-0.5 if left else 0.5) * self.h
        self.label((at[0] + dx, at[1] + dy), text, "middle" if up else "right" if left else "left")

    def dim(self, a: Point, b: Point, base: Point, text: str, angle: float = 0.0) -> None:
        self.items.append(Dim(a, b, base, angle, text=text))

    def angle(self, r: float, a0: float, a1: float, text: str, c: Point = (0.0, 0.0), layer: Layer = "BLUE",
              out: float = 0.9, one: bool = False) -> None:
        """An arc with a head at each end (`one`: only at a1) and its symbol outside of the middle."""
        self.arc(r, a0, a1, c, layer)
        step = min(abs(a1 - a0) / 3, math.degrees(1.2 * self.h / r)) * (1 if a1 > a0 else -1)
        for a, b in ((a1 - step, a1),) if one else ((a0 + step, a0), (a1 - step, a1)):
            p, q = polar(r, a, c), polar(r, b, c)
            self.items.append(Arrow(p, q, layer=layer))
        m = math.radians((a0 + a1) / 2)
        x, y = c[0] + (r + out * self.h) * math.cos(m), c[1] + (r + out * self.h) * math.sin(m)
        side = "left" if math.cos(m) > 0.35 else "right" if math.cos(m) < -0.35 else "middle"
        self.label((x, y - self.h * (0.5 - 0.5 * math.sin(m))), text, side, layer)

    def sheet(self) -> Sheet:
        return Sheet(self.items, self.h)


# --- one gear ------------------------------------------------------------------------------------

def _gear(z: int = 20, m: float = 2.0, x: float = 0.0, **more: float) -> Design:
    return design(Project(kind="single", module=m, gear1=G(teeth=z, shift=x, bore_type="none"), **more), 2)


def _on_top(d: Design) -> list[Point]:
    """The outline with a tooth in the middle at the top."""
    g = d.gears[0]
    return turned(g.teeth_loop(), 180 / g.z)


def tooth(f: Fig) -> None:
    d = _gear(24)
    g, m = d.gears[0], 2.0
    assert g.space
    f.h = 0.36 * m
    x = 2.15 * math.pi * m
    box = (-x, g.rf - 1.5 * m, x, g.ra + 0.2 * m)
    f.solid(_on_top(d), box)
    wide = math.degrees(math.asin(x / g.r)) + 1.5
    for r, layer, text in ((g.ra, "THIN", f.t("tip circle d_{a}", "vòng đỉnh d_{a}")),
                           (g.r, "CENTER", f.t("pitch circle d", "vòng chia d")),
                           (g.rb, "GREEN", f.t("base circle d_{b}", "vòng cơ sở d_{b}")),
                           (g.rf, "THIN", f.t("root circle d_{f}", "vòng chân d_{f}"))):
        f.arc(r, 90 - wide, 90 + wide, layer=layer)  # type: ignore[arg-type]
        q = polar(r, 90 - wide)
        down = {g.ra: 0.0, g.r: 0.1, g.rb: 0.6, g.rf: 1.3}[r] * f.h
        f.label((q[0] + 0.5 * f.h, q[1] - 0.4 * f.h - down), text,
                layer="TEXT" if layer == "THIN" else layer)  # type: ignore[arg-type]
    half = math.degrees(math.pi / g.z - g.space.flank.angle(g.r))
    pitch = 360 / g.z
    f.angle(g.r, 90 - half, 90 + half, "s", layer="ACCENT", out=0.5)
    f.angle(g.r, 90 + half, 90 + pitch - half, "e", layer="BLUE", out=0.5)
    out = g.ra + 1.1 * m
    for a in (90 - half, 90 - half - pitch):
        f.line(polar(g.r, a), polar(out + 0.5 * f.h, a), layer="THIN")
    f.angle(out, 90 - half, 90 - half - pitch, "p = π·m")
    left = -x - 1.2 * m
    top = (0.0, g.ra)
    for lo, hi, at, text in ((g.r, g.ra, left, "h_{a}"), (g.rf, g.r, left, "h_{f}"), (g.rf, g.ra, left - 1.6 * m, "h")):
        f.dim((-0.3 * m, lo), (-0.3 * m, hi), (at, 0), text, 90)
    r = g.r + 0.45 * m
    f.lead(polar(r, 90 - math.degrees(math.pi / g.z - g.space.flank.angle(r))), (2.4 * m, g.ra + 2.4 * m),
           f.t("tooth flank (involute)", "mặt răng (thân khai)"))
    q = polar(g.rf + 0.12 * m, 90 + pitch / 2 + 2.3)
    f.lead(q, (q[0] - 0.6 * m, g.rf - 2.6 * m), f.t("root fillet", "góc lượn chân răng"))
    f.lead(top, (-1.6 * m, g.ra + 2.4 * m), f.t("tip", "đỉnh răng"))


def involute(f: Fig) -> None:
    rb, f.h = 20.0, 1.1
    t_end = 1.25

    def at(t: float) -> Point:
        a = math.pi / 2 - t  # the string touches here; the curve starts at the top
        return rb * math.cos(a) - rb * t * math.sin(a), rb * math.sin(a) + rb * t * math.cos(a)

    f.arc(rb, 5, 112, layer="GREEN")
    f.curve([at(t_end * i / 60) for i in range(61)], layer="OUTLINE")
    for t in (0.35, 0.6, 0.85):
        f.line(polar(rb, 90 - math.degrees(t)), at(t), layer="THIN")
    t = 1.08
    foot, p = polar(rb, 90 - math.degrees(t)), at(t)
    f.line(foot, p, layer="ACCENT")
    f.line((0, 0), foot, layer="GREEN")
    f.line((0, 0), p, layer="BLUE")
    f.line((0, 0), (0, rb), layer="THIN")
    way = math.degrees(math.atan2(p[1], p[0]))
    f.angle(6.5, 90 - math.degrees(t), way, "α", layer="ACCENT")
    f.angle(9.5, way, 90, "")
    f.label((-0.4 * f.h, 9.3), "inv α", "right", "BLUE")
    f.lead(((foot[0] + p[0]) / 2, (foot[1] + p[1]) / 2), (foot[0] + 4, p[1] + 2),
           f.t("taut string, as long as the arc", "sợi dây căng, dài bằng cung đã tháo"), "ACCENT")
    f.label((p[0] - 1.6 * f.h, p[1] + 0.6 * f.h), "P")
    q = (foot[0] * 0.55, foot[1] * 0.55)
    f.label((q[0] + 0.4 * f.h, q[1] - 1.3 * f.h), "r_{b}", layer="GREEN")
    f.label((p[0] * 0.72 + 0.6 * f.h, p[1] * 0.72 - 0.6 * f.h), "r", layer="BLUE")
    f.lead(at(0.75), (-9, at(0.75)[1] + 4.5), f.t("involute", "đường thân khai"))
    f.lead(polar(rb, 104), (-11, rb - 3.5), f.t("base circle", "vòng cơ sở"), "GREEN")


def basic_rack(f: Fig) -> None:
    m = 10.0
    d = design(Project(kind="rack", module=m, gear1=G(teeth=20), gear2=G(teeth=6, rim=6)), 3)
    g = d.gears[1]
    f.h = 0.24 * m
    x = 1.05 * math.pi * m
    box = (-x, g.rf - 0.55 * m, x, g.ra + 0.1 * m)
    pts = [(px + g.pitch / 2, py) for px, py in g.teeth_loop()]  # a tooth in the middle
    f.solid(pts, box)
    f.line((-x - 0.2 * m, 0), (x + 0.2 * m, 0), layer="CENTER")
    f.label((-x - 0.3 * m, -0.4 * f.h), f.t("datum line", "đường chia"), "right", "CENTER")
    q = g.pitch / 4
    f.dim((-q, 0), (q, 0), (0, g.ra + 0.45 * m), "s_{P} = p/2")
    f.dim((-q, 0), (-q - g.pitch, 0), (0, g.ra + 1.05 * m), "p = π·m")
    for lo, hi, at, text in ((0, g.ra, x + 0.9 * m, "h_{aP}"), (g.rf, 0, x + 0.9 * m, "h_{fP}")):
        f.dim((x, lo), (x, hi), (at, 0), text, 90)
    edge = (q + math.tan(math.radians(20)) * 0.9 * m, -0.9 * m)
    f.line((q, 0), (q, -1.55 * m), layer="THIN")
    f.angle(1.35 * m, -90, -70, "α_{P}", (q, 0), "ACCENT", 1.0)
    f.lead((-edge[0] - 0.15 * m, g.rf + 0.13 * m), (-q - 0.4 * m, g.rf - 1.2 * m), "ρ_{fP}", "ACCENT")


def shift(f: Fig) -> None:
    m, z = 2.0, 10
    f.h = 0.5
    at = 0.0
    for x in (0.0, 0.3, 0.6):
        d = _gear(z, m, x)
        g = d.gears[0]
        box = (-4.6, g.r - 4.4, 4.6, g.ra + 1)
        area = clip_area(_on_top(d), box)
        f.items.append(Poly([(px + at, py) for px, py in area], True, "SHADE"))
        for piece in clip([*_on_top(d), _on_top(d)[0]], box):
            f.line(*[(px + at, py) for px, py in piece])
        wide = math.degrees(math.asin(4.6 / g.r))
        f.arc(g.r, 90 - wide, 90 + wide, (at, 0), "CENTER")
        f.label((at, g.r - 5.6), f"x = {x:g}", "middle")
        if x == 0:
            q = min((p for p in _on_top(d) if 0 < p[0] < 2.2 and g.rf < p[1] < g.r - 0.5), key=lambda p: p[0])
            f.lead((q[0] + at, q[1]), (at + 3.9, g.ra + 1.6), f.t("undercut", "cắt chân răng"), "ACCENT")
        if x == 0.6:
            f.lead((at, g.ra), (at + 2.6, g.ra + 1.5), f.t("the tip gets thin", "đỉnh răng mỏng đi"), "ACCENT")
        at += 11.0


def helix(f: Fig) -> None:
    wide, high, be = 44.0, 22.0, 25.0
    f.h = 1.15
    box = (0.0, 0.0, wide, high)
    step, tan = 7.0, math.tan(math.radians(be))
    f.items.append(Poly([(0, 0), (wide, 0), (wide, high), (0, high)], True, "SHADE"))
    f.line((0, 0), (wide, 0), (wide, high), (0, high), closed=True)
    for k in range(-3, 8):
        for off in (0.0, step / 2):
            f.curve([(k * step + off, 0), (k * step + off + high * tan, high)], box, "THIN" if off else "OUTLINE")
    f.line((14, -1), (14, high + 2.5), layer="CENTER")
    f.angle(high - 3.5, 90 - be, 90, "β", (14, 0), "ACCENT")
    f.dim((28, 0), (35, 0), (0, -2.6), "p_{t}")
    a = (35 + 4 * tan, 4.0)
    c, s = math.cos(math.radians(be)), math.sin(math.radians(be))
    b = (a[0] + step * c * c, a[1] - step * c * s)
    f.arrow(a, b, True, "ACCENT")
    f.label((wide + 1.0, b[1] - 0.6), "p_{n} = p_{t}·cos β", layer="ACCENT")
    f.dim((0, 0), (0, high), (-2.4, 0), "b", 90)
    f.dim((0, high), (wide, high), (0, high + 4.6), f.t("circumference π·d", "chu vi π·d"))
    f.lead((14, high + 2.4), (22, high + 2.4), f.t("direction of the axis", "hướng trục"), "CENTER")


# --- pairs ---------------------------------------------------------------------------------------

def _pair(f: Fig, d: Design, box: Box) -> None:
    pairs = zip(d.gears, d.placed, strict=True)
    for g, p in sorted(pairs, key=lambda q: q[0].shape != "internal"):  # the ring first: the pinion lies in it
        fill: Layer = "SHADE" if g.index == 1 else "SHADE2"
        pts = turned(g.teeth_loop(), math.degrees(p.phase), (p.at[0], p.at[1]))
        if g.shape == "internal":
            area = clip_area([(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])], box)
            hole = clip_area(pts, box)
            f.items += [Poly(area, True, "SHADE2"), _blank(hole)]
            f.curve([*pts, pts[0]], box)
        else:
            f.solid(pts, box, fill=fill)


def _blank(pts: list[Point]) -> Poly:
    """Takes the filling away again, as inside of a ring gear."""
    return Poly(pts, True, "BLANK")


def mesh(f: Fig) -> None:
    m = 2.0
    d = design(Project(module=m, gear1=G(teeth=18), gear2=G(teeth=30)), 2)
    g1, g2 = d.gears
    a, aw = d.pair["a"], math.radians(d.pair["alpha_w"])
    c = g1.r
    f.h = 0.34 * m
    box = (c - 4.0 * m, -4.3 * m, c + 4.0 * m, 4.3 * m)
    _pair(f, d, box)
    for r, at, layer in ((g1.r, 0.0, "CENTER"), (g2.r, a, "CENTER"), (g1.rb, 0.0, "GREEN"), (g2.rb, a, "GREEN"),
                         (g1.ra, 0.0, "THIN"), (g2.ra, a, "THIN")):
        side = 180 if at else 0
        f.curve([polar(r, side - 60 + i, (at, 0)) for i in range(121)], box, layer)  # type: ignore[arg-type]
    way = (math.sin(aw), math.cos(aw))  # of the line of action, up to the right
    ends = []
    for r, at, sign in ((g2.ra, a, -1), (g1.ra, 0.0, 1)):  # where the tip circles cross it
        u, q = (c - at) * way[0], (c - at) ** 2 - r * r
        t = -u + sign * math.sqrt(u * u - q)
        ends.append((c + t * way[0], t * way[1]))
    long = 6.6 * m
    f.line((c - long * way[0], -long * way[1]), (c + long * way[0], long * way[1]), layer="BLUE")
    f.arrow(*ends, layer="ACCENT")
    f.line((c, -5.2 * m), (c, 6.3 * m), layer="THIN")
    f.angle(5.6 * m, 90 - math.degrees(aw), 90, "α_{wt}", (c, 0), "BLUE", 0.7)
    f.lead((c, 0), (c - 5.4 * m, 0.4 * m), f.t("C pitch point", "C tâm ăn khớp"), "ACCENT")
    f.lead(ends[0], (c - 5.4 * m, ends[0][1] - 0.3 * m), f.t("A contact begins", "A vào khớp"), "ACCENT")
    f.lead(ends[1], (c + 5.4 * m, ends[1][1] + 0.3 * m), f.t("E contact ends", "E ra khớp"), "ACCENT")
    f.lead((c + 5.0 * m * way[0], 5.0 * m * way[1]), (c + 5.4 * m, 5.0 * m), f.t("line of action", "đường ăn khớp"),
           "BLUE")
    q = polar(g1.rb, -10)
    f.lead(polar(g1.rb, -10.5), (c - 5.4 * m, q[1]), f.t("base circle 1", "vòng cơ sở 1"), "GREEN")
    q = polar(g2.rb, 186.5, (a, 0))
    f.lead(q, (c + 5.4 * m, q[1]), f.t("base circle 2", "vòng cơ sở 2"), "GREEN")


def internal(f: Fig) -> None:
    m = 2.0
    d = design(Project(kind="internal", module=m, fillet=0.25, gear1=G(teeth=18, shift=0.5),
                       gear2=G(teeth=42, shift=0.5, rim=6)), 2)
    g1, g2 = d.gears
    a = d.pair["a"]
    f.h = 0.4 * m
    box = (g1.ra - 4.6 * m, -5.2 * m, g2.rf - a + 2.4 * m, 5.2 * m)
    # the ring stands at (-a, 0)
    _pair(f, d, box)
    c = g1.r * math.cos(g1.alpha_t) / math.cos(math.radians(d.pair["alpha_w"]))
    for r, at, layer in ((c, 0.0, "CENTER"), (c + a, -a, "CENTER")):
        f.curve([polar(r, -50 + i, (at, 0)) for i in range(101)], box, layer)  # type: ignore[arg-type]
    right, left = box[2] + 1.0 * m, box[0] - 0.8 * m
    f.lead((g2.rf - a + 1.4 * m, 3.0 * m), (right, 3.0 * m), f.t("ring gear z_{2}", "vành răng z_{2}"))
    f.lead((box[0] + 1.0 * m, 0.0), (left, 0.0), f.t("pinion z_{1}", "bánh nhỏ z_{1}"))
    q = polar(g2.ra, -7.5, (-a, 0))
    f.lead(q, (right, q[1] - 0.6 * m), f.t("tip circle d_{a2} is inside", "vòng đỉnh d_{a2} nằm phía trong"), "ACCENT")
    f.lead((c, 0), (right, 0.2 * m), f.t("working pitch circles", "hai vòng lăn"), "CENTER")


def rack(f: Fig) -> None:
    m = 2.0
    d = design(Project(kind="rack", module=m, gear1=G(teeth=18, bore=12), gear2=G(teeth=14, rim=4)), 2)
    g1, g2 = d.gears
    a = d.pair["a"]
    f.h = 0.55 * m
    x = 8.5 * m
    box = (-x, -a + g2.rf - 4.0, x, g1.ra + 1)
    f.solid(turned(g1.teeth_loop(), math.degrees(d.placed[0].phase)))
    f.solid(turned(g2.teeth_loop(), 0, (d.placed[1].at[0], d.placed[1].at[1])), box, fill="SHADE2")
    f.arc(6, 0, 360, layer="OUTLINE")
    f.arc(g1.r, 0, 360, layer="CENTER")
    f.line((-x, -a), (x, -a), layer="CENTER")
    f.line((-1.5 * f.h, 0), (1.5 * f.h, 0), layer="CENTER")
    f.line((0, -a - 3 * f.h), (0, 1.5 * f.h), layer="CENTER")
    f.dim((0, 0), (0, -a), (-x - 1.5 * f.h, 0), "a", 90)
    f.arrow((3 * m, box[1] - 1.6 * f.h), (9 * m, box[1] - 1.6 * f.h))
    f.label((2.6 * m, box[1] - 2.0 * f.h), f.t("s = π·d per turn", "s = π·d mỗi vòng"), "right", "ACCENT")
    f.angle(0.62 * g1.r, 60, 150, "n_{1}", layer="ACCENT", one=True)
    f.lead((x - 1.0, -a), (x + 2.2 * f.h, -a + 3.0 * f.h), f.t("reference line", "đường chia thanh răng"), "CENTER")


# --- sets ----------------------------------------------------------------------------------------

def planetary(f: Fig) -> None:
    d = design(Project(kind="planetary", module=2, gear1=G(teeth=18, bore=8), gear2=G(teeth=18, bore=8)), 2)
    sun, planet, ring = d.gears
    f.h = 2.6
    outer = [polar(ring.rim_radius, 3 * i) for i in range(120)]
    f.items += [Poly(outer, True, "SHADE2"), _blank(ring.teeth_loop())]
    f.line(*outer, closed=True)
    for q in d.placed:
        if q.part == 3:
            f.line(*turned(ring.teeth_loop(), math.degrees(q.phase)), closed=True)
        else:
            g = d.gears[q.part - 1]
            pts = turned(g.teeth_loop(), math.degrees(q.phase), (q.at[0], q.at[1]))
            f.solid(pts)
            f.arc(4, 0, 360, (q.at[0], q.at[1]), "OUTLINE")
    a = d.summary["a"]
    arms = [math.degrees(math.atan2(q.at[1], q.at[0])) for q in d.placed if q.part == 2]
    for t in arms:
        f.line((0, 0), polar(a, t), layer="ACCENT")
    f.angle(0.75 * sun.r, 30, 150, "", layer="BLUE", one=True)
    t = arms[0]
    for t in arms:
        q = polar(a, t)
        f.angle(0.6 * planet.r, 150, 30, "", q, "GREEN", one=True)  # against the sun
    f.angle(a, 14, 46, "", layer="ACCENT", one=True)  # the carrier turns with the sun
    t = arms[0]
    right = ring.rim_radius + 9
    f.lead(polar(sun.rf - 1, -8), (right, -9), f.t("sun z_{1}, n_{1}", "bánh mặt trời z_{1}, n_{1}"), "BLUE")
    f.lead(polar(a * 0.62, t), (right, 6), f.t("carrier H, n_{H}", "cần dẫn H, n_{H}"), "ACCENT")
    f.lead(polar(ring.rim_radius - 1, 32), (right, 24), f.t("ring gear z_{3}, n_{3}", "vành răng z_{3}, n_{3}"))
    q = d.placed[2].at
    p = polar(planet.rf - 1, 170, (q[0], q[1]))
    f.lead(p, (-right, p[1]), f.t("planet z_{2}", "bánh hành tinh z_{2}"))


def worm(f: Fig) -> None:
    m, d1, z1 = 2.0, 20.0, 2
    turn, lead_ = math.pi * d1, math.pi * m * z1
    f.h = 1.5
    f.items.append(Poly([(0, 0), (turn, 0), (turn, lead_)], True, "SHADE"))
    f.line((0, 0), (turn, 0), (turn, lead_), closed=True)
    f.angle(26, 0, math.degrees(math.atan(lead_ / turn)), "γ", layer="ACCENT")
    f.dim((0, 0), (turn, 0), (0, -4), "π·d_{1}")
    f.dim((turn, 0), (turn, lead_), (turn + 4, 0), "p_{z} = z_{1}·p_{x}", 90)
    f.label((turn / 2 - 4, lead_ / 2 + 3.2), f.t("thread, unrolled", "đường ren khai triển"), "right")
    # axial section of the thread, enlarged
    k, base = 2.2, -34.0
    p, tan = math.pi * m, math.tan(math.radians(20))
    ha, hf = m, 1.2 * m
    pts: list[Point] = [(0.0, base - 5 * k)]
    for i in range(4):
        x0 = (i + 0.5) * p
        w0, w1 = p / 4 + hf * tan, p / 4 - ha * tan
        pts += [(k * (x0 - w0), base - k * hf), (k * (x0 - w1), base + k * ha), (k * (x0 + w1), base + k * ha),
                (k * (x0 + w0), base - k * hf)]
    pts += [(k * 4 * p, base - k * hf), (k * 4 * p, base - 5 * k)]
    pts.insert(1, (0.0, base - k * hf))
    f.solid(pts)
    f.line((-2, base), (4 * p * k + 2, base), layer="CENTER")
    f.label((4 * p * k + 3, base - 0.4 * f.h), f.t("reference line, d_{1}/2", "đường chia, d_{1}/2"), layer="CENTER")
    c = [k * (i + 0.5) * p for i in range(4)]
    f.dim((c[0], base + k * ha), (c[1], base + k * ha), (0, base + k * ha + 3.4), "p_{x} = π·m")
    f.dim((c[1], base + k * ha), (c[3], base + k * ha), (0, base + k * ha + 3.4), "p_{z}  (z_{1} = 2)")
    f.label((c[1], base - 7 * k), f.t("section along the axis of the worm", "mặt cắt dọc trục vít"), "middle")


def bevel(f: Fig) -> None:
    z1, z2, m, b = 20, 30, 2.0, 11.0
    f.h = 1.6
    d1 = math.atan(z1 / z2)
    cone = m / 2 * math.hypot(z1, z2)
    # gear 1 turns about the x axis, gear 2 about the y axis; the pitch line runs at d1 from the x axis
    line = (math.cos(d1), math.sin(d1))
    side = (-line[1], line[0])
    ha, hf = m, 1.2 * m

    def at(along: float, off: float) -> Point:
        return along * line[0] + off * side[0], along * line[1] + off * side[1]

    k = (cone - b) / cone
    one = [at(cone, -hf - 3), at(cone, ha), at(cone * k, ha * k), at(cone * k, -hf * k - 2.2)]
    two = [at(cone, hf + 3), at(cone, -ha), at(cone * k, -ha * k), at(cone * k, hf * k + 2.2)]
    body1 = [one[0], one[1], one[2], one[3], (one[3][0], 0.0), (one[0][0], 0.0)]
    body2 = [two[0], two[1], two[2], two[3], (0.0, two[3][1]), (0.0, two[0][1])]
    for body in (body1, body2):
        f.items.append(Poly(body, True, "SHADE" if body is body1 else "SHADE2"))
        f.line(*body, closed=True)
    f.line((-4, 0), (cone + 9, 0), layer="CENTER")
    f.line((0, -4), (0, cone + 4), layer="CENTER")
    f.line((0, 0), at(cone + 5, 0), layer="ACCENT")
    f.angle(9, 0, math.degrees(d1), "δ_{1}", layer="ACCENT")
    f.angle(6, math.degrees(d1), 90, "δ_{2}")
    way = math.degrees(d1)
    f.dim((0, 0), at(cone, 0), at(0, 13.5), "R", way)
    f.dim(at(cone - b, 0), at(cone, 0), at(0, 10.0), "b", way)
    right = cone + 7
    f.lead(at(cone, 0), (right, at(cone, 0)[1] + 2), f.t("large end: module m", "mặt mút lớn: module m"), "ACCENT")
    f.label((cone + 10, -0.4 * f.h), f.t("axis 1", "trục 1"), layer="CENTER")
    f.label((0, cone + 5), f.t("axis 2", "trục 2"), "middle", "CENTER")
    f.label((-1.0, -2.2 * f.h), f.t("common apex", "đỉnh côn chung"), "right")


# --- belt, chain, spline -------------------------------------------------------------------------

def belt(f: Fig) -> None:
    d = design(Project(kind="belt", belt="htd-5m", gear1=G(teeth=24, width=16), gear2=G(teeth=24, width=16)), 2)
    g, q = d.gears[0], d.loop
    assert isinstance(g, Pulley) and q
    b = BELTS["htd-5m"]
    f.h = 0.62
    # looking at wheel 1 from the left: the belt lies on it there
    outline, inside = (turned(flatten(o, math.radians(1)), -90) for o in belt_outline(q))
    x = 1.62 * b.pitch
    box = (-x, g.ra - b.depth - 2.2, x, g.ra + 3.4)
    f.items.append(Poly(clip_area(outline, box), True, "SHADE2"))
    f.items.append(_blank(clip_area(inside, box)))
    wheel = turned(g.teeth_loop(), math.degrees(d.placed[0].phase) - 90)
    f.solid(wheel, box)
    f.curve([*outline, outline[0]], box)
    f.curve([*inside, inside[0]], box)
    wide = math.degrees(math.asin(x / g.r)) + 1
    f.arc(g.r, 90 - wide, 90 + wide, layer="ACCENT")
    f.arc(g.ra, 90 - wide, 90 + wide, layer="CENTER")
    e = polar(g.r, 90 - wide)
    f.label((e[0] + 0.5 * f.h, e[1]), f.t("pitch line (cords), d", "đường trung hoà (lõi đai), d"), layer="ACCENT")
    e = polar(g.ra, 90 - wide)
    f.label((e[0] + 0.5 * f.h, e[1] - 0.9 * f.h), f.t("outside of the pulley d_{a}", "đỉnh răng puli d_{a}"),
            layer="CENTER")
    # u, beside the picture and enlarged by the arrows
    f.dim(polar(g.ra, 90 + wide), polar(g.r, 90 + wide), (-x - 1.6, 0), "u", 90)
    pitch = 360 / g.z
    gap = min((math.degrees(math.atan2(p[1], p[0])) for p in wheel if math.hypot(*p) < g.rf + 1e-3 and p[1] > 0),
              key=lambda t: abs(t - 90))
    r = g.r + 3.3
    a0, a1 = gap, gap + (pitch if gap < 90 else -pitch)
    for t in (a0, a1):
        f.line(polar(g.r, t), polar(r + 0.4, t), layer="THIN")
    f.angle(r, min(a0, a1), max(a0, a1), "p")
    f.label((0, box[1] - 1.7 * f.h), f.t("pulley", "puli"), "middle")
    f.lead(polar(g.r + 1.4, 90 + wide * 0.8), (-x - 1.6, g.r + 3.2), f.t("belt", "dây đai"))


def drive(f: Fig) -> None:
    """The geometry of an open belt or chain drive."""
    r1, r2, a = 12.0, 24.0, 62.0
    f.h = 2.0
    be = math.degrees(math.acos((r1 - r2) / a))
    for r, x in ((r1, 0.0), (r2, a)):
        f.items.append(Poly([polar(r, 3 * i, (x, 0)) for i in range(120)], True, "SHADE"))
        f.arc(r, 0, 360, (x, 0), "THIN")
        f.line((x - 3, 0), (x + 3, 0), layer="CENTER")
        f.line((x, -3), (x, 3), layer="CENTER")
    f.arc(r1, be, 360 - be, layer="ACCENT")
    f.arc(r2, -be, be, (a, 0), "ACCENT")
    for s in (1, -1):
        f.line(polar(r1, s * be), polar(r2, s * be, (a, 0)), layer="ACCENT")
        f.line((0, 0), polar(r1, s * be), layer="THIN")
    f.angle(6, be, 360 - be, "φ", layer="BLUE")
    f.dim((0, 0), (a, 0), (0, -r2 - 5), "a")
    f.arrow((0, 0), polar(r1, 205), layer="GREEN")
    f.label((-r1 - 1.5, -r1 * 0.75), "d_{1}/2", "right", "GREEN")
    f.arrow((a, 0), polar(r2, 35, (a, 0)), layer="GREEN")
    f.label(polar(r2 + 2, 35, (a, 0)), "d_{2}/2", layer="GREEN")
    m = [(polar(r1, be)[i] + polar(r2, be, (a, 0))[i]) / 2 for i in (0, 1)]
    f.lead((m[0], m[1]), (m[0] - 6, m[1] + 9), f.t("pitch line, length L = n·p", "đường bước, chiều dài L = n·p"),
           "ACCENT")


def chain(f: Fig) -> None:
    c = CHAINS["08b"]
    p = c.pitch
    f.h = 1.25
    r = c.plate / 2
    for i in range(3):
        a, b = (i * p, 0.0), ((i + 1) * p, 0.0)
        pts = flatten(link(a, b, r if i % 2 else 0.9 * r), math.radians(3))
        f.solid(pts)
    for i in range(4):
        f.arc(c.roller / 2, 0, 360, (i * p, 0), "BLUE")
        f.arc(c.pin / 2, 0, 360, (i * p, 0), "OUTLINE")
    f.dim((p, 0), (2 * p, 0), (0, r + 2.6), "p")
    f.dim((3 * p, -r * 0.9), (3 * p, r * 0.9), (3 * p + r + 3, 0), "h_{2}", 90)
    f.lead((-c.roller / 2 * 0.7, -c.roller / 2 * 0.7), (-6, -r - 5), f.t("roller d_{1}", "con lăn d_{1}"), "BLUE")
    f.lead((p, 0), (p, -r - 5), f.t("pin d_{2}", "chốt d_{2}"))
    f.lead((1.5 * p, -r * 0.75), (2 * p + 2, -r - 5), f.t("inner link", "mắt trong"))
    f.lead((2.5 * p, -r * 0.6), (3 * p + 4, -r - 5), f.t("outer link", "mắt ngoài"))


def sprocket(f: Fig) -> None:
    d = design(Project(kind="chain", chain="08b", gear1=G(teeth=17, bore=16), gear2=G(teeth=17, bore=16)), 2)
    g = d.gears[0]
    assert isinstance(g, Sprocket)
    c, rr = g.chain, g.chain.roller / 2
    f.h = 1.15
    x = 1.75 * c.pitch
    box = (-x, g.rf - 5, x, g.ra + 2)
    f.solid(g.teeth_loop(), box)
    step = 360 / g.z
    seats = [polar(g.r, 90 + k * step) for k in range(-1, 2)]
    for q in seats:
        f.arc(rr, 0, 360, q, "BLUE")
    f.curve([polar(g.r, 90 + k * step) for k in range(-3, 4)], box, "ACCENT")
    f.curve([polar(g.r, 90 - 40 + i) for i in range(81)], box, "CENTER")
    f.dim(seats[1], seats[2], (seats[1][0], seats[1][1] + rr + 4.5), "p", 180 + math.degrees(
        math.atan2(seats[2][1] - seats[1][1], seats[2][0] - seats[1][0])))
    right = x + 3
    f.lead((x - 0.6, math.sqrt(g.r**2 - (x - 0.6) ** 2)), (right, g.r - 1.0), f.t("pitch circle d", "vòng chia d"),
           "CENTER")
    q = polar(rr, -30, seats[1])
    f.lead(q, (right, g.rf - 1.6), f.t("roller seat r_{i}", "ổ con lăn r_{i}"))
    m = ((seats[0][0] + seats[1][0]) / 2, (seats[0][1] + seats[1][1]) / 2)
    f.lead(m, (right, g.ra + 2.2), f.t("the chain is a polygon", "dây xích là một đa giác"), "ACCENT")


def spline(f: Fig) -> None:
    d = design(Project(kind="spline", module=2, spline_diameter=40, backlash=0.12, gear1=G(width=20, bore_type="none"),
                       gear2=G(width=20, rim=5)), 3)
    shaft, hub = d.gears
    f.h = 0.62
    x = 6.6
    box = (-x, shaft.rf - 1.6, x, hub.rf + 1.8)
    hub_pts = turned(hub.teeth_loop(), math.degrees(d.placed[1].phase))
    f.items += [Poly([(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])], True, "SHADE2"),
                _blank(clip_area(hub_pts, box))]
    f.solid(turned(shaft.teeth_loop(), math.degrees(d.placed[0].phase)), box)
    f.curve([*hub_pts, hub_pts[0]], box, "BLUE")
    right, left = x + 1.2, -x - 1.2
    for r, y, text, layer in ((shaft.ra, 0.5, "d_{a1}", "THIN"), (hub.ra, -1.0, "d_{a2}", "BLUE"),
                              (shaft.r, 0.5, f.t("pitch circle d", "vòng chia d"), "CENTER")):
        f.curve([polar(r, 60 + i) for i in range(61)], box, layer)  # type: ignore[arg-type]
        e = (x, math.sqrt(r * r - x * x))
        f.lead(e, (right + 0.6, e[1] + y), text, layer)  # type: ignore[arg-type]
    f.label((left, hub.rf + 0.6), f.t("hub", "moay-ơ"), "right", "BLUE")
    f.label((left, shaft.rf - 0.8), f.t("shaft", "trục"), "right")
    a = polar(shaft.ra, 100)
    b = polar(hub.ra, 100)
    f.dim((a[0], b[1]), a, (left - 0.4, 0), "h_{t}", 90)


def key(f: Fig) -> None:
    d = 30.0
    b, h, t1, t2 = _standard_key(d)
    f.h = 1.5
    r, outer = d / 2, 25.0
    shaft = [polar(r, 3 * i) for i in range(120)]
    hub = [polar(outer, 3 * i) for i in range(120)]
    f.items += [Hatch([hub, shaft]), _blank(shaft)]
    f.line(*hub, closed=True)
    slot = [(-b / 2, r - 0.5), (-b / 2, r + t2), (b / 2, r + t2), (b / 2, r - 0.5)]
    f.items.append(_blank(slot))
    edge = math.degrees(math.asin(b / 2 / r))
    f.curve([polar(r, 90 + edge + i * (360 - 2 * edge) / 120) for i in range(121)])
    y = math.sqrt(r * r - b * b / 4)
    f.line((-b / 2, y), (-b / 2, r + t2), (b / 2, r + t2), (b / 2, y))
    f.line((-b / 2, y), (-b / 2, r - t1), (b / 2, r - t1), (b / 2, y))
    box = [(-b / 2, r - t1), (b / 2, r - t1), (b / 2, r - t1 + h), (-b / 2, r - t1 + h)]
    f.solid(box)
    f.line((0, -outer - 2), (0, outer + 2), layer="CENTER")
    f.line((-outer - 2, 0), (outer + 2, 0), layer="CENTER")
    f.dim((-b / 2, r + t2), (b / 2, r + t2), (0, outer + 4), "b")
    f.dim((b / 2, r - t1), (b / 2, r - t1 + h), (outer + 4, 0), "h", 90)
    f.dim((-b / 2, r - t1), (0, r), (-outer - 4, 0), "t_{1}", 90)
    f.dim((0, r), (-b / 2, r + t2), (-outer - 9, 0), "t_{2}", 90)
    f.dim((0, -r), (0, r), (outer + 10, 0), "d", 90)
    f.label((0, -r / 2), f.t("shaft", "trục"), "middle")
    f.lead(polar((r + outer) / 2, -60), (outer * 0.9, -outer - 3), f.t("hub", "moay-ơ"))


# --- measuring and strength ----------------------------------------------------------------------

def span_(f: Fig) -> None:
    from .gear import span

    d = _gear(22)
    g = d.gears[0]
    k, wk = span(g) or (3, 15.0)
    f.h = 0.95
    top = turned(g.teeth_loop(), 180 / g.z if k % 2 else 0)
    x = 0.86 * g.ra
    box = (-x, g.rb - 6.5, x, g.ra + 1)
    f.solid(top, box)
    f.curve([polar(g.rb, 30 + i) for i in range(121)], box, "GREEN")
    y = g.rb
    for s in (1, -1):
        jaw = [(s * wk / 2, y - 2.6), (s * wk / 2, g.ra + 6), (s * (wk / 2 + 2.2), g.ra + 6),
               (s * (wk / 2 + 2.2), y - 2.6)]
        f.items.append(Hatch([jaw]))
        f.line(*jaw, closed=True, layer="BLUE")
    f.line((-wk / 2, y), (wk / 2, y), layer="ACCENT")
    f.dim((-wk / 2, g.ra + 6), (wk / 2, g.ra + 6), (0, g.ra + 8.4), "W_{k}")
    f.lead(polar(g.rb, 52), (x + 3, g.rb - 6), f.t("base circle", "vòng cơ sở"), "GREEN")
    f.lead((0, y), (x + 3, y + 1.2), f.t("touches the base circle", "tiếp tuyến với vòng cơ sở"), "ACCENT")
    f.label((0, g.ra + 2.2), f"k = {k}", "middle")


def pins(f: Fig) -> None:
    from .gear import over_pins

    d = _gear(16)
    g = d.gears[0]
    dm, over = over_pins(g) or (3.5, 40.0)
    f.h = 1.5
    f.solid(g.teeth_loop())
    r = over / 2 - dm / 2
    f.arc(g.r, 0, 360, layer="CENTER")
    for s in (1, -1):
        f.items.append(Hatch([[polar(dm / 2, 5 * i, (0, s * r)) for i in range(72)]]))
        f.arc(dm / 2, 0, 360, (0, s * r), "BLUE")
    f.dim((0, -over / 2), (0, over / 2), (g.ra + 7, 0), "M_{dK}", 90)
    f.lead(polar(dm / 2, 150, (0, r)), (-g.ra - 4, r + 3), f.t("measuring pin D_{M}", "con lăn đo D_{M}"), "BLUE")


def tooth_root(f: Fig) -> None:
    m, z = 2.0, 24
    d = _gear(z, m)
    g = d.gears[0]
    v = root(Wheel(z, 0, 2 * g.ra, 2 * g.r), m, math.radians(20), 0, 1.65, 1.25, 0.38)
    f.h = 0.34
    box = (-2.9, g.rf - 1.7, 2.9, g.ra + 0.3)
    f.solid(_on_top(d), box)
    y0 = g.rb / math.cos(math.radians(v["afe"]))  # where the force crosses the middle of the tooth
    chord, half = y0 - v["hfe"] * m, v["sfn"] * m / 2
    f.line((0, box[1] - 0.4), (0, g.ra + 2.4), layer="CENTER")
    f.line((-half, chord), (half, chord), layer="ACCENT")
    for s in (1, -1):  # tangents at 30 degrees
        up = half / math.tan(math.radians(30))
        f.line((s * half * 1.16, chord - 0.16 * up), (0, chord + up), layer="BLUE")
    f.angle(1.7, -90, -60, "30°", (0, chord + half / math.tan(math.radians(30))), "BLUE", 0.4)
    a = math.radians(v["afe"])
    side = 1  # the force presses on the right flank, along the line of action
    tip = min((p for p in _on_top(d) if p[0] > 0), key=lambda p: abs((p[1] - y0) - p[0] * math.tan(a)))
    f.arrow((tip[0] + side * 1.9 * math.cos(a), tip[1] + 1.9 * math.sin(a)), tip)
    f.line(tip, (0, y0), layer="THIN")
    f.label((tip[0] + 2.0 * math.cos(a), tip[1] + 2.0 * math.sin(a)), "F_{n}", layer="ACCENT")
    f.dim((-half, chord), (half, chord), (0, box[1] - 0.7), "s_{Fn}")
    f.dim((0, chord), (0, y0), (-3.6, 0), "h_{Fe}", 90)
    f.lead((half, chord), (3.6, chord - 0.5), f.t("highest stress σ_{F}", "ứng suất lớn nhất σ_{F}"), "ACCENT")


def hertz(f: Fig) -> None:
    r1, r2 = 9.0, 14.0
    f.h = 1.05
    y = 1.6
    box = (-10.0, -9.5, 10.0, 10.5)
    f.solid([polar(r1, i, (0.0, r1)) for i in range(360)], box)
    f.solid([polar(r2, i, (0.0, -r2)) for i in range(360)], box, fill="SHADE2")
    f.items.append(Poly([(2.6 * math.cos(math.radians(i)), y * 1.25 * math.sin(math.radians(i))) for i in range(181)],
                        layer="ACCENT"))
    f.line((-2.6, 0), (2.6, 0), layer="ACCENT")
    f.lead((0.9, 1.7), (12, 3.2), f.t("pressure, highest σ_{H}", "áp suất, lớn nhất σ_{H}"), "ACCENT")
    f.arrow((0, 14.5), (0, 10.7))
    f.label((0.8, 13), "F_{n}", layer="ACCENT")
    f.arrow((0, -13.5), (0, -9.7))
    f.label((-9.5, 8.6), "ρ_{1}", "right")
    f.label((-10.6, -5.5), "ρ_{2}", "right")
    f.lead(polar(r2, 62, (0, -r2)), (12, -3.6), f.t("flank of gear 2", "mặt răng bánh 2"))
    f.lead(polar(r1, -8, (0, r1)), (12, 8.4), f.t("flank of gear 1", "mặt răng bánh 1"))


def life(f: Fig) -> None:
    """Life factors of case-hardened steel over the number of load cycles."""
    f.h = 1.5
    kx, ky = 8.0, 20.0  # mm per power of ten, per 1
    lo, hi = 3, 10

    def at(n: float, y: float) -> Point:
        return (math.log10(n) - lo) * kx, (y - 0.5) * ky

    flank, foot = LIFE["hard"]
    for e in range(lo, hi + 1):
        x = (e - lo) * kx
        f.line((x, 0), (x, ky * 2.1), layer="THIN")
        up = "⁰¹²³⁴⁵⁶⁷⁸⁹"
        f.label((x, -2.4), "10" + ("¹⁰" if e == 10 else up[e]), "middle")
    for y in (0.5, 1.0, 1.5, 2.0, 2.5):
        f.line((0, (y - 0.5) * ky), ((hi - lo) * kx, (y - 0.5) * ky), layer="THIN")
        f.label((-1, (y - 0.5) * ky - 0.5), f"{y:g}", "right")
    for curve, layer in ((flank, "BLUE"), (foot, "ACCENT")):
        pts = [at(10 ** (lo + (hi - lo) * i / 200), curve.at(10 ** (lo + (hi - lo) * i / 200))) for i in range(201)]
        f.line(*pts, layer=layer)  # type: ignore[arg-type]
    f.lead(at(2e4, foot.at(2e4)), (24, 45), f.t("Y_{NT} root (bending)", "Y_{NT} chân răng (uốn)"), "ACCENT")
    p = at(1e7, flank.at(1e7))
    f.lead(p, (p[0] + 5, p[1] + 9), f.t("Z_{NT} flank (contact)", "Z_{NT} mặt răng (tiếp xúc)"), "BLUE")
    f.label(((hi - lo) * kx / 2, -6), f.t("load cycles N_{L}", "số chu kỳ tải N_{L}"), "middle")


FIGURES: dict[str, Callable[[Fig], None]] = {
    "tooth": tooth, "involute": involute, "basic_rack": basic_rack, "shift": shift, "helix": helix, "mesh": mesh,
    "internal": internal, "rack": rack, "planetary": planetary, "worm": worm, "bevel": bevel, "belt": belt,
    "drive": drive, "chain": chain, "sprocket": sprocket, "spline": spline, "key": key, "span": span_, "pins": pins,
    "root": tooth_root, "hertz": hertz, "life": life,
}  # fmt: skip


def figure(name: str, lang: Lang) -> Sheet:
    f = Fig(lang, 1.0)
    FIGURES[name](f)
    return f.sheet()


__all__ = ["FIGURES", "figure"]
