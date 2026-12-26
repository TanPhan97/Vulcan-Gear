"""2D views of a design: orthographic projections and a section, with basic dimensions and a table of
the gear data, as DXF (ezdxf) and as SVG for the preview.

Everything is drawn 1:1 in mm. `sheet()` returns a Sheet: plain entities that both writers understand.
Teeth: their true shape (closed polylines, good for laser cutting) or the convention of ISO 2203
(tip circle, pitch circle as a chain line, root circle thin).
"""

from __future__ import annotations

import html
import math
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

import numpy as np

from .bevel import Point3
from .curves import Arc, Point, flatten
from .design import Design, Gear, Placed, design, gear_values, hand_of, key_solid, system_of
from .drives import BELTS, CHAINS, Pulley
from .model import Project, keyway
from .throat import LAND, ThroatedWheel
from .words import Lang, fmt, gear_name, module_name, w

ViewName = Literal["front", "back", "left", "right", "top", "bottom", "section"]
# the last six only in the figures of the handbook (figures.py)
Layer = Literal["OUTLINE", "THIN", "HIDDEN", "CENTER", "DIM", "TEXT", "HATCH", "ACCENT", "BLUE", "GREEN", "SHADE",
                "SHADE2", "BLANK"]
# to the right, up and towards the eye
VIEWS: dict[str, tuple[Point3, Point3, Point3]] = {
    "front": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "back": ((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
    "right": ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
    "left": ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
    "top": ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
    "bottom": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
}
UP = math.pi / 2


# --- entities ------------------------------------------------------------------------------------

@dataclass
class Poly:
    pts: list[Point]
    closed: bool = False
    layer: Layer = "OUTLINE"


@dataclass
class Circle:
    c: Point
    r: float
    layer: Layer = "OUTLINE"


@dataclass
class Text:
    at: Point
    text: str
    h: float
    anchor: Literal["left", "middle", "right"] = "left"
    layer: Layer = "TEXT"
    rich: bool = False  # "d_{a1}": with letters below the line


@dataclass
class Hatch:
    loops: list[list[Point]]  # the outer one first


@dataclass
class Dim:
    """Linear dimension between a and b, measured along `angle` (degrees), its line through `base`."""

    a: Point
    b: Point
    base: Point
    angle: float = 0.0
    prefix: str = ""
    text: str = ""  # a symbol (rich) in place of the length


@dataclass
class Arrow:
    """From a to b, with a head at b or at both ends."""

    a: Point
    b: Point
    both: bool = False
    layer: Layer = "ACCENT"


@dataclass
class Round:
    """Diameter dimension with its text outside of the circle, in the direction `angle` (degrees)."""

    c: Point
    r: float
    angle: float
    out: float  # distance of the text from the centre


Entity = Poly | Circle | Text | Hatch | Dim | Round | Arrow
SMALL = 0.72  # size of the letters below the line


def runs(text: str) -> list[tuple[str, bool]]:
    """"d_{a1} = 5" -> [("d", False), ("a1", True), (" = 5", False)]."""
    out = []
    for plain, group, one in re.findall(r"([^_]+)|_\{([^}]*)\}|_(.)", text):
        out.append((plain, False) if plain else (group or one, True))
    return out


def letters(text: str, rich: bool) -> float:
    """How many letters of full size are as wide."""
    return sum(len(t) * (SMALL if low else 1) for t, low in runs(text)) if rich else len(text)


@dataclass
class Sheet:
    items: list[Entity] = field(default_factory=list)
    h: float = 2.5  # text height
    scale: float = 1.0  # that a print on A3 would have

    def box(self) -> tuple[float, float, float, float]:
        return bounds(self.items, self.h)


@dataclass(frozen=True)
class Options:
    views: tuple[str, ...] = ("front", "section")
    gear: int = 0  # part number; 0 = the whole set
    teeth: Literal["true", "simple"] = "true"
    angle: Literal["first", "third"] = "first"
    dims: bool = True
    table: bool = True
    hidden: bool = True
    centers: bool = True
    lang: Lang = "en"


def bounds(items: Iterable[Entity], h: float) -> tuple[float, float, float, float]:
    xs, ys = [], []
    for e in items:
        if isinstance(e, Poly):
            pts = e.pts
        elif isinstance(e, Circle):
            pts = [(e.c[0] - e.r, e.c[1] - e.r), (e.c[0] + e.r, e.c[1] + e.r)]
        elif isinstance(e, Hatch):
            pts = e.loops[0]
        elif isinstance(e, Arrow):
            pts = [e.a, e.b]
        elif isinstance(e, Text):
            wide = 0.75 * e.h * letters(e.text, e.rich)
            left = {"left": 0.0, "middle": wide / 2, "right": wide}[e.anchor]
            pts = [(e.at[0] - left, e.at[1]), (e.at[0] - left + wide, e.at[1] + e.h)]
        elif isinstance(e, Dim):
            p, q = ends(e)
            pts = [e.a, e.b, p, q, (p[0], p[1] + 1.6 * h), (q[0] - 1.6 * h, q[1])]
        else:
            t = math.radians(e.angle)
            x, y = e.c[0] + e.out * math.cos(t), e.c[1] + e.out * math.sin(t)
            pts = [(x, y), (x + (6 if math.cos(t) >= 0 else -6) * h, y + h)]
        xs += [p[0] for p in pts]
        ys += [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, 0.0, 0.0)


def ends(d: Dim) -> tuple[Point, Point]:
    """Both ends of the dimension line."""
    c, s = math.cos(math.radians(d.angle)), math.sin(math.radians(d.angle))

    def foot(p: Point) -> Point:
        t = (p[0] - d.base[0]) * c + (p[1] - d.base[1]) * s
        return d.base[0] + t * c, d.base[1] + t * s

    return foot(d.a), foot(d.b)


# --- hidden lines --------------------------------------------------------------------------------

def _inside(pts: np.ndarray, polygon: np.ndarray) -> np.ndarray:
    a, b = polygon, np.roll(polygon, -1, axis=0)
    if len(pts) > 200:  # points of one height at a time, with the edges at that height
        out = np.empty(len(pts), bool)
        order = np.argsort(pts[:, 1])
        low, high = np.minimum(a[:, 1], b[:, 1]), np.maximum(a[:, 1], b[:, 1])
        for i in range(0, len(pts), 200):
            some = order[i:i + 200]
            near = (high >= pts[some[0], 1]) & (low <= pts[some[-1], 1])
            out[some] = _crossings(pts[some], a[near], b[near])
        return out
    return _crossings(pts, a, b)


def _crossings(pts: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    x, y = pts[:, None, 0], pts[:, None, 1]
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        at = a[:, 0] + (y - a[:, 1]) / (b[:, 1] - a[:, 1]) * (b[:, 0] - a[:, 0])
    return (np.sum(cross & (x < at), axis=1) % 2).astype(bool)


def outside(pts: list[Point], polygon: list[Point]) -> list[list[Point]]:
    """The pieces of a polyline that the polygon does not cover."""
    p, poly = np.asarray(pts, float), np.asarray(polygon, float)
    low, high = poly.min(0), poly.max(0)
    if len(p) < 2 or (p.max(0) < low).any() or (p.min(0) > high).any():
        return [pts]
    b = np.roll(poly, -1, axis=0)
    e, edge_low, edge_high = b - poly, np.minimum(poly, b), np.maximum(poly, b)
    whole = np.array([0.0, 1.0])
    cut: list[np.ndarray] = []
    for i, (p0, p1) in enumerate(zip(p[:-1], p[1:], strict=True)):
        # only the edges that the box of this piece touches can cut it; first for 50 pieces together
        if i % 50 == 0:
            some = p[i:i + 51]
            near = np.flatnonzero(((edge_high >= some.min(0)) & (edge_low <= some.max(0))).all(1))
        if not len(near):
            cut.append(whole)
            continue
        ok = near[((edge_high[near] >= np.minimum(p0, p1)) & (edge_low[near] <= np.maximum(p0, p1))).all(1)]
        if not len(ok):
            cut.append(whole)
            continue
        d, f = p1 - p0, e[ok]
        den = d[0] * f[:, 1] - d[1] * f[:, 0]
        some = np.abs(den) > 1e-15
        f, den, rel = f[some], den[some], poly[ok][some] - p0
        t = (rel[:, 0] * f[:, 1] - rel[:, 1] * f[:, 0]) / den
        u = (rel[:, 0] * d[1] - rel[:, 1] * d[0]) / den
        t = t[(t > 1e-9) & (t < 1 - 1e-9) & (u >= 0) & (u <= 1)]
        cut.append(np.unique(np.concatenate((whole, t))) if len(t) else whole)
    if all(c is whole for c in cut):
        s, q = p[:-1], p[1:]
    else:
        starts, stops = [], []
        for p0, p1, ts in zip(p[:-1], p[1:], cut, strict=True):
            starts.append(p0 + np.outer(ts[:-1], p1 - p0))
            stops.append(p0 + np.outer(ts[1:], p1 - p0))
        s, q = np.concatenate(starts), np.concatenate(stops)
    middle = (s + q) / 2
    hidden = _inside(middle, poly)
    out: list[list[Point]] = []
    open_piece = False
    for one, two, gone in zip(s, q, hidden, strict=True):
        if gone:
            open_piece = False
            continue
        if not open_piece:
            out.append([(float(one[0]), float(one[1]))])
            open_piece = True
        out[-1].append((float(two[0]), float(two[1])))
    return out


# --- one gear in one view ------------------------------------------------------------------------

@dataclass
class Look:
    """A gear seen in a view. (u, v) = position on the sheet, depth grows towards the eye."""

    items: list[Entity]
    shadow: list[Point]  # what it covers
    depth: float
    ends: tuple[float, float]  # depth range


class Seen:
    """Maps points of a placed gear to the sheet."""

    def __init__(self, g: Gear, p: Placed, view: tuple[Point3, Point3, Point3]) -> None:
        self.g, self.p, self.view = g, p, view
        c, s = math.cos(p.phase), math.sin(p.phase)
        x, y, z = p.frame
        self.axes = ([c * x[i] + s * y[i] for i in range(3)], [c * y[i] - s * x[i] for i in range(3)], list(z))
        # rows: across the sheet, up, towards the eye; columns: x, y, z of the part, and its place
        self._map = [(*(self._dot(a, way) for a in self.axes), self._dot(p.at, way)) for way in view]

    def _dot(self, v: Iterable[float], axis: Point3) -> float:
        return sum(a * b for a, b in zip(v, axis, strict=True))

    def __call__(self, x: float, y: float, z: float) -> Point:
        (a, b, c, d), (e, f, g, h), _ = self._map
        return a * x + b * y + c * z + d, e * x + f * y + g * z + h

    def depth(self, x: float, y: float, z: float) -> float:
        a, b, c, d = self._map[2]
        return a * x + b * y + c * z + d

    @property
    def axial(self) -> float:
        """+1: the eye is on the side of the part's +Z; 0: it looks at the gear from the side."""
        return round(self._dot(self.axes[2], self.view[2]))

    @property
    def middle(self) -> Point:
        return self(0, 0, 0)

    def across(self) -> tuple[Point3, Point3]:
        """In the part frame: radial directions that lie in the sheet, and towards the eye."""
        eye = [self._dot(a, self.view[2]) for a in self.axes]
        return (-eye[1], eye[0], 0.0), (eye[0], eye[1], 0.0)


def _circle_points(r: float, n: int = 180) -> list[Point]:
    return [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _bore_ends(g: Gear) -> tuple[float, float]:
    """The bore runs through the body, but not between the pins of a carrier."""
    if g.bevel:
        return g.bevel.faces[0] - (g.hub[1] if g.hub else 0), g.bevel.faces[1]
    a, b = body_ends(g)
    return a, g.spec.width if g.shape == "carrier" else b


def body_ends(g: Gear) -> tuple[float, float]:
    """z of both faces, hub included."""
    if g.bevel:
        z0, z1 = g.bevel.faces
        low = min(z0, g.bevel.on_back(g.bevel.tip)[1])
        return min(low, z0 - g.hub[1]) if g.hub else low, max(z1, g.bevel.on_front(g.bevel.tip)[1])
    return g.length


def _ring(e: list[Entity], s: Seen, r: float, z: float, layer: Layer) -> None:
    e.append(Circle(s(0, 0, z), r, layer))


def _loop(s: Seen, pts: Iterable[Point], z: float, layer: Layer = "OUTLINE") -> Poly:
    return Poly([s(x, y, z) for x, y in pts], True, layer)


def _turned(pts: list[Point], a: float) -> list[Point]:
    c, n = math.cos(a), math.sin(a)
    return [(x * c - y * n, x * n + y * c) for x, y in pts]


def end_view(s: Seen, o: Options) -> Look:
    """Looking along the axis."""
    g, spec, e = s.g, s.g.spec, []  # type: Gear, Any, list[Entity]
    from_top = s.axial > 0
    z0, z1 = body_ends(g)
    face = spec.width if from_top else 0.0
    true = o.teeth == "true"
    if g.shape == "rack":
        loop = [(x + g.turned(face), y) for x, y in g.teeth_loop()]
        if not true:
            x0, x1 = g.rack_ends()
            x0, x1 = x0 + g.turned(face), x1 + g.turned(face)
            low = g.rf - spec.rim
            loop = [(x0, low), (x1, low), (x1, g.ra), (x0, g.ra)]
            e.append(Poly([s(x0, g.rf, 0), s(x1, g.rf, 0)], layer="THIN"))
        e.append(_loop(s, loop, face))
        x0, x1 = g.rack_ends()
        if o.centers:
            e.append(Poly([s(x0, 0, 0), s(x1, 0, 0)], layer="CENTER"))
        shadow = [s(x, y, face) for x, y in loop]
    else:
        outer = g.rim_radius if g.shape == "internal" else g.ra
        if g.bevel:
            b = g.bevel
            back = b.loop()
            if true:
                e.append(Poly([s(*q) for q in back], True))
                if from_top:
                    e.append(Poly([s(*q) for q in b.small(back)], True))
            else:
                _ring(e, s, g.ra, 0, "OUTLINE")
                if from_top:
                    _ring(e, s, b.on_front(b.tip)[0], 0, "OUTLINE")
            shadow = [s(*q) for q in back] if true else [s(x, y, 0) for x, y in _circle_points(g.ra)]
            if from_top:
                _ring(e, s, b.on_front(b.inner)[0], 0, "OUTLINE")
        else:
            if g.shape == "internal":
                _ring(e, s, outer, face, "OUTLINE")
            if true:
                loop = g.loop_at(spec.width / 2 if g.relief else face)
                e.append(_loop(s, loop, face))
                shadow = [s(x, y, face) for x, y in (loop if g.shape != "internal" else _circle_points(outer))]
            else:
                _ring(e, s, g.ra, face, "OUTLINE")
                _ring(e, s, g.rf, face, "THIN")
                shadow = [s(x, y, face) for x, y in _circle_points(outer)]
            if isinstance(g, Pulley) and any(g.flanges):
                outer = g.reach
                shadow = [s(x, y, face) for x, y in _circle_points(outer)]
                if g.flanges[1 if from_top else 0]:  # it hides the teeth
                    e = [replace(q, layer="HIDDEN") for q in e if o.hidden and isinstance(q, (Poly, Circle))]
                _ring(e, s, outer, face, "OUTLINE")
            for x, y, r, _, top, through in g.discs:
                if not through:  # pins
                    seen = from_top == (top > spec.width)
                    if seen or o.hidden:
                        e.append(Circle(s(x, y, face), r, "OUTLINE" if seen else "HIDDEN"))
        if o.centers:
            _ring(e, s, g.r, 0, "CENTER")
            for a, b_ in (((-1, 0), (1, 0)), ((0, -1), (0, 1))):
                u, v = s.middle
                r = 1.08 * outer
                e.append(Poly([(u + a[0] * r, v + a[1] * r), (u + b_[0] * r, v + b_[1] * r)], layer="CENTER"))
        if g.bore:
            loop = flatten(g.bore, math.radians(3))
            if spec.bore_type == "round" or not loop:
                _ring(e, s, spec.bore / 2, face, "OUTLINE")
            else:
                e.append(_loop(s, loop[:-1] if math.dist(loop[0], loop[-1]) < 1e-7 else loop, face))
        for h in g.holes:
            if isinstance(h, Arc):
                e.append(Circle(s(*h.c, face), h.r))
        if g.hub:
            on_view = from_top != (bool(g.bevel) or g.shape == "carrier")
            if on_view or o.hidden:
                _ring(e, s, g.hub[0] / 2, face, "OUTLINE" if on_view else "HIDDEN")
        if key := key_solid(g):
            b, y0, y1, *_ = key
            e.append(_loop(s, [(-b / 2, y0), (b / 2, y0), (b / 2, y1), (-b / 2, y1)], 0))
    d = sorted((s.depth(0, 0, z0), s.depth(0, 0, z1)))
    return Look(e, shadow, d[1], (d[0], d[1]))


def _tip_lines(g: Gear) -> list[list[Point3]]:
    """The long edges of the tooth tips, in the part frame."""
    out: list[list[Point3]] = []
    if g.bevel:
        b, a = g.bevel, g.bevel.tip_angle()
        r0, z0 = b.on_back(b.tip)
        n = 12 if b.spiral else 1
        for i in range(g.z):
            for t in (UP + 2 * math.pi * i / g.z + a, UP + 2 * math.pi * i / g.z - a):
                first = (r0 * math.cos(t), r0 * math.sin(t), z0)
                out.append([b.scaled(first, 1 + (b.k - 1) * j / n) for j in range(n + 1)])
        return out
    if g.shape == "carrier":
        return out
    if isinstance(g, ThroatedWheel):
        zs = g.levels(12)
        rows = [g.one_pitch(z) for z in zs]
        for i in range(g.z):
            for k in (0, -LAND):
                line = [_turned([row[k]], 2 * math.pi * i / g.z)[0] for row in rows]
                out.append([(x, y, z) for (x, y), z in zip(line, zs, strict=True)])
        return out
    assert g.space
    a, width, c = g.space.flank.angle(g.ra), g.spec.width, g.relief[-1][0] if g.relief else g.chamfer
    turn = abs(g.turned(width / 2 if g.herringbone else width))
    n = min(max(2, math.ceil(turn / math.radians(4))), 600) * (2 if g.herringbone else 1) if g.beta else 1
    zs = [c + (width - 2 * c) * i / n for i in range(n + 1)]
    for i in range(g.z):
        for t in (UP + 2 * math.pi * i / g.z + a, UP + 2 * math.pi * i / g.z - a):
            out.append([(g.ra * math.cos(t + g.turned(z)), g.ra * math.sin(t + g.turned(z)), z) for z in zs])
    return out


def _contour(g: Gear) -> list[Point]:
    """Half of the silhouette from the side: (radius, z) from one face to the other. The front face of
    a bevel gear lies deeper than its tooth tips."""
    width = g.spec.width
    if g.bevel:
        b = g.bevel
        pts = [(b.on_back(b.inner)[0], b.faces[0]), b.on_back(b.tip), b.on_front(b.tip)]
        if g.hub:
            h = g.hub[0] / 2
            pts = [(h, b.faces[0] - g.hub[1]), (h, b.faces[0]), *pts]
        return pts
    if g.shape == "internal":
        return [(g.rim_radius, 0.0), (g.rim_radius, width)]
    if isinstance(g, ThroatedWheel):
        pts = [(g.tip(z), z) for z in g.levels(24)]
        return pts + ([(g.hub[0] / 2, width), (g.hub[0] / 2, width + g.hub[1])] if g.hub else [])
    if g.shape == "carrier":
        return [*([(g.hub[0] / 2, -g.hub[1]), (g.hub[0] / 2, 0.0)] if g.hub else []), (g.ra, 0.0), (g.ra, width)]
    if g.shape == "pulley":
        a, b_ = g.ends
        r = g.reach
        pts = [(r, a), (r, 0.0)] if a < 0 else []
        pts += [(g.ra, 0.0), (g.ra, width), *([(r, width), (r, b_)] if b_ > width else [])]
        return pts + ([(g.hub[0] / 2, b_), (g.hub[0] / 2, b_ + g.hub[1])] if g.hub else [])
    if g.relief:
        pts = [*((r, z) for z, r in g.relief), *((r, width - z) for z, r in reversed(g.relief))]
        return pts + ([(g.hub[0] / 2, width), (g.hub[0] / 2, width + g.hub[1])] if g.hub else [])
    c = g.chamfer
    pts = [(g.ra - c, 0.0), (g.ra, c), (g.ra, width - c), (g.ra - c, width)] if c else [(g.ra, 0.0), (g.ra, width)]
    if g.hub:
        pts += [(g.hub[0] / 2, width), (g.hub[0] / 2, width + g.hub[1])]
    return pts


def side_view(s: Seen, o: Options) -> Look:
    """Looking at right angles to the axis."""
    g, spec, e = s.g, s.g.spec, []  # type: Gear, Any, list[Entity]
    width = spec.width
    if g.shape == "rack":
        return _rack_side(s, o)
    (cx, cy, _), (ex, ey, _) = s.across()

    def at(r: float, z: float) -> Point:
        return s(r * cx, r * cy, z)

    half = _contour(g)
    outline = [at(r, z) for r, z in half] + [at(-r, z) for r, z in reversed(half)]
    e.append(Poly(outline, True))
    seen = {z for r, z in half}
    smooth = g.relief or isinstance(g, ThroatedWheel)
    for z in (sorted(seen)[1:-1] if not smooth else [width] if g.hub else []):  # edges of chamfer, cones and hub
        r = max(r for r, q in half if q == z)
        e.append(Poly([at(-r, z), at(r, z)]))
    for x, y, r, a, b_, through in g.discs:
        if not through:  # pins
            m = x * cx + y * cy
            e.append(Poly([at(m - r, a), at(m - r, b_), at(m + r, b_), at(m + r, a)], True))
    if o.teeth == "true" and g.shape != "internal":
        for line in _tip_lines(g):
            piece: list[Point] = []
            for x, y, z in line:
                if x * ex + y * ey > 0:
                    piece.append(s(x, y, z))
                elif len(piece) > 1:
                    e.append(Poly(piece, layer="THIN"))
                    piece = []
                else:
                    piece = []
            if len(piece) > 1:
                e.append(Poly(piece, layer="THIN"))
    z0, z1 = body_ends(g)
    more = 0.06 * (z1 - z0) + 0.5
    if o.centers:
        e.append(Poly([at(0, z0 - more), at(0, z1 + more)], layer="CENTER"))
        if g.bevel:
            for k in (1, -1):
                e.append(Poly([at(k * g.r, 0), at(k * g.bevel.k * g.r, g.bevel.height * (1 - g.bevel.k))],
                              layer="CENTER"))
        else:
            for k in (1, -1):
                e.append(Poly([at(k * g.r, -more / 2), at(k * g.r, width + more / 2)], layer="CENTER"))
    if g.bore and o.hidden:
        low, high = _bore_ends(g)
        for k in (1, -1):
            e.append(Poly([at(k * spec.bore / 2, low), at(k * spec.bore / 2, high)], layer="HIDDEN"))
    if g.shape == "internal" and o.hidden:
        for k in (1, -1):
            for r in (g.ra, g.rf):
                e.append(Poly([at(k * r, 0), at(k * r, width)], layer="HIDDEN"))
    middle = s.depth(0, 0, 0) + (g.rim_radius if g.shape == "internal" else 0)
    r = max(q for q, _ in half)
    return Look(e, outline, middle, (middle - r, middle + r))


def _rack_side(s: Seen, o: Options) -> Look:
    g, width, e = s.g, s.g.spec.width, []  # type: Gear, float, list[Entity]
    x0, x1 = g.rack_ends()
    low = g.rf - g.spec.rim
    if abs(s.view[2][1]) > 0.5:  # from above or below
        t = g.turned(width)
        outline = [s(x0, 0, 0), s(x1, 0, 0), s(x1 + t, 0, width), s(x0 + t, 0, width)]
        e.append(Poly(outline, True))
        assert g.cutter
        half = (g.cutter.w0 + g.ra * g.cutter.tan) / math.cos(g.beta)
        if s.view[2][1] > 0:
            for i in g.rack_spaces():
                for x in (i * g.pitch - half, i * g.pitch + half):
                    e.append(Poly([s(x, 0, 0), s(x + t, 0, width)], layer="THIN"))
        depth = s.depth(0, g.ra if s.view[2][1] > 0 else low, 0)
    else:
        outline = [s(0, low, 0), s(0, g.ra, 0), s(0, g.ra, width), s(0, low, width)]
        e.append(Poly(outline, True))
        e.append(Poly([s(0, g.rf, 0), s(0, g.rf, width)], layer="THIN"))
        if o.centers:
            e.append(Poly([s(0, 0, -1), s(0, 0, width + 1)], layer="CENTER"))
        depth = s.depth(0, 0, 0)
    return Look(e, outline, depth, (depth, depth))


# --- section -------------------------------------------------------------------------------------

def _reach(g: Gear, x: float, y: float) -> float:
    """How far the bore goes in this direction."""
    loop = flatten(g.bore, math.radians(1))
    best = 0.0
    for (ax, ay), (bx, by) in zip(loop, loop[1:] + loop[:1], strict=True):
        dx, dy = bx - ax, by - ay
        den = x * dy - y * dx
        if abs(den) < 1e-12:
            continue
        t, u = (ax * dy - ay * dx) / den, (ax * y - ay * x) / den
        if t > 0 and -1e-9 <= u <= 1 + 1e-9:
            best = max(best, t)
    return best


def section_view(s: Seen, o: Options) -> Look:
    """The axis lies in the plane of the section. Teeth are not hatched, as in any drawing of gears."""
    g, spec, width = s.g, s.g.spec, s.g.spec.width
    e: list[Entity] = []
    if g.shape == "rack":
        low = g.rf - spec.rim
        body = [s(0, low, 0), s(0, g.rf, 0), s(0, g.rf, width), s(0, low, width)]
        e += [Poly(body, True), Hatch([body]),
              Poly([s(0, g.rf, 0), s(0, g.ra, 0), s(0, g.ra, width), s(0, g.rf, width)])]
        if o.centers:
            e.append(Poly([s(0, 0, -1), s(0, 0, width + 1)], layer="CENTER"))
        return Look(e, [], 0, (0, 0))
    (cx, cy, _), _eye = s.across()
    z0, z1 = body_ends(g)
    for k in (1, -1):
        dx, dy = k * cx, k * cy

        def at(r: float, z: float, dx: float = dx, dy: float = dy) -> Point:
            return s(r * dx, r * dy, z)

        def region(pts: list[Point], at: Callable[..., Point] = at, e: list[Entity] = e) -> None:
            flat = [at(r, z) for r, z in pts]
            # without a bore the body goes on beyond the axis
            e.extend([Poly(flat, pts[0][0] > 1e-9), Hatch([flat])])

        inner = _reach(g, dx, dy) if g.bore else 0.0
        if g.bevel:
            b = g.bevel
            back, front = b.faces
            pts = [(inner, back), (b.on_back(b.inner)[0], back), b.on_back(b.root), b.on_front(b.root),
                   (b.on_front(b.inner)[0], front), (inner, front)]
            if g.hub:
                h = g.hub[0] / 2
                pts = [(inner, back - g.hub[1]), (h, back - g.hub[1]), (h, back), *pts[1:]]
            region(pts)
            e.append(Poly([at(*q) for q in (b.on_back(b.root), b.on_back(b.tip), b.on_front(b.tip),
                                            b.on_front(b.root))]))
            if o.centers:
                e.append(Poly([at(g.r, 0), at(b.k * g.r, b.height * (1 - b.k))], layer="CENTER"))
        elif g.shape == "internal":
            region([(g.rf, 0), (g.rim_radius, 0), (g.rim_radius, width), (g.rf, width)])
            c = g.chamfer
            tooth = [(g.rf, 0), (g.ra + c, 0), (g.ra, c), (g.ra, width - c), (g.ra + c, width), (g.rf, width)]
            e.append(Poly([at(*q) for q in tooth]))
        elif g.shape in ("pulley", "carrier"):
            _plain_section(g, o, region, at, e, inner, (dx, dy))
        elif isinstance(g, ThroatedWheel):
            zs = [width * i / 16 for i in range(17)]
            root = [(g.a - math.sqrt(max(g.hob**2 - (z - width / 2) ** 2, 0)), z) for z in zs]
            end = [(g.hub[0] / 2, width), (g.hub[0] / 2, z1), (inner, z1)] if g.hub else [(inner, width)]
            region([(inner, 0), *root, *end])
            e.append(Poly([at(*root[0]), *(at(g.tip(z), z) for z in g.levels(24)), at(*root[-1])]))
        else:
            hub = g.hub[0] / 2 if g.hub else 0.0
            top = [(hub, width + g.hub[1])] if g.hub else []
            hole = next((h for h in g.holes if isinstance(h, Arc)
                         and math.dist(h.c, (math.hypot(*h.c) * dx, math.hypot(*h.c) * dy)) < 1e-3 * h.r), None)
            step = [*((hub, width) for _ in top), *top, (inner, width + (g.hub[1] if g.hub else 0))]
            if hole:
                a, b_ = math.hypot(*hole.c) - hole.r, math.hypot(*hole.c) + hole.r
                region([(inner, 0), (a, 0), (a, width), *step])
                region([(b_, 0), (g.rf, 0), (g.rf, width), (b_, width)])
                e += [Poly([at(a, z), at(b_, z)]) for z in (0, width)]
                if o.centers:
                    e.append(Poly([at((a + b_) / 2, -1), at((a + b_) / 2, width + 1)], layer="CENTER"))
            else:
                region([(inner, 0), (g.rf, 0), (g.rf, width), *step])
            contour = [q for q in _contour(g) if -1e-9 <= q[1] <= width + 1e-9 and q[0] <= g.reach]
            tooth = [(g.rf, 0), *(q for q in contour if q[0] > g.rf), (g.rf, width)]
            e.append(Poly([at(*q) for q in list(dict.fromkeys(tooth))]))
        if o.centers and not g.bevel:
            e.append(Poly([at(g.r, -1), at(g.r, width + 1)], layer="CENTER"))
        if inner > spec.bore / 2 + 1e-6:  # behind the plane: where the keyway meets the bore
            edge = math.sqrt(max(spec.bore**2 / 4 - keyway(spec)[0] ** 2 / 4, 0))
            low, high = _bore_ends(g)
            e.append(Poly([at(edge, low), at(edge, high)]))
    if g.bore:  # the edge of the bore at both ends
        low, high = _bore_ends(g)
        for z in (low, high):
            e.append(Poly([s(-_reach(g, -cx, -cy) * cx, -_reach(g, -cx, -cy) * cy, z),
                           s(_reach(g, cx, cy) * cx, _reach(g, cx, cy) * cy, z)]))
    if (key := key_solid(g)) and abs(cx) < 1e-6:
        _, y0, y1, z, length = key
        e.append(Poly([s(0, y0, z), s(0, y1, z), s(0, y1, z + length), s(0, y0, z + length)], True))
    if o.centers:
        more = 0.06 * (z1 - z0) + 0.5
        e.append(Poly([s(0, 0, z0 - more), s(0, 0, z1 + more)], layer="CENTER"))
    return Look(e, [], 0, (0, 0))


def _plain_section(g: Gear, o: Options, region: Callable[..., None], at: Callable[..., Point], e: list[Entity],
                   inner: float, way: Point) -> None:
    """Pulley with its flanges, or the plate of a carrier with the pin that the plane cuts."""
    width, hub = g.spec.width, g.hub[0] / 2 if g.hub else 0.0
    if g.shape == "carrier":
        region([*([(inner, -g.hub[1]), (hub, -g.hub[1]), (hub, 0)] if g.hub else [(inner, 0)]), (g.ra, 0),
                (g.ra, width), (inner, width)])
        for x, y, r, a, b, through in g.discs:
            c = x * way[0] + y * way[1]
            if not through and c > 0 and abs(x * way[1] - y * way[0]) < 1e-6:
                region([(c - r, a), (c + r, a), (c + r, b), (c - r, b)])
        return
    low, high = g.ends
    r = g.reach
    first = [(inner, low), (r, low), (r, 0)] if low < 0 else [(inner, 0)]
    last = [(r, width), (r, high)] if high > width else []
    top = [(hub, high), (hub, high + g.hub[1]), (inner, high + g.hub[1])] if g.hub else [(inner, high)]
    region([*first, (g.rf, 0), (g.rf, width), *last, *top])
    e.append(Poly([at(g.rf, 0), at(g.ra, 0), at(g.ra, width), at(g.rf, width)]))


def _cross_section(s: Seen, z: float) -> Look:
    """The plane of the section is at right angles to the axis (a worm next to its wheel)."""
    g = s.g
    loop = [s(x, y, z) for x, y in g.loop_at(z)]
    holes = [[s(x, y, z) for x, y in flatten(g.bore, math.radians(3))]] if g.bore else []
    items: list[Entity] = [Poly(loop, True), *(Poly(h, True) for h in holes), Hatch([loop, *holes])]
    u, v = s.middle
    r = 1.08 * g.reach
    items += [Circle((u, v), g.r, "CENTER"), Poly([(u - r, v), (u + r, v)], layer="CENTER"),
              Poly([(u, v - r), (u, v + r)], layer="CENTER")]
    return Look(items, [], 0, (0, 0))


# --- views of the set ----------------------------------------------------------------------------

def section_plane(d: Design, gear: int) -> str | None:
    """"x" (x = 0, seen from the right), "y" (y = 0, seen from above), or None: no plane shows all axes."""
    if gear or d.project.kind in ("single", "rack", "planetary"):
        return "x"
    if all(abs(p.at[1]) < 1e-6 or d.project.kind == "worm" for p in d.placed):
        return "y"
    return "x" if all(abs(p.at[0]) < 1e-6 for p in d.placed) else None


def _alone(d: Design, gear: int) -> list[tuple[Gear, Placed]]:
    if gear:
        g = d.gears[gear - 1]
        return [(g, Placed(gear, (0.0, 0.0, 0.0), 0.0))]
    return [(d.gear(i), p) for i, p in enumerate(d.placed)]


def _hide(e: Entity, covers: list[list[Point]]) -> list[Entity]:
    if isinstance(e, Hatch) or not covers:
        return [e]
    if isinstance(e, Circle):
        ring = [(e.c[0] + x, e.c[1] + y) for x, y in _circle_points(e.r)]
        pts, layer = [*ring, ring[0]], e.layer
    elif isinstance(e, Poly):
        pts, layer = ([*e.pts, e.pts[0]] if e.closed else e.pts), e.layer
    else:
        return [e]
    pieces = [pts]
    for c in covers:
        pieces = [q for p in pieces for q in outside(p, c)]
    if len(pieces) == 1 and len(pieces[0]) == len(pts):
        return [e]
    return [Poly(p, layer=layer) for p in pieces]


def view_items(d: Design, name: str, o: Options) -> list[Entity]:
    gears = _alone(d, o.gear)
    if name == "section":
        plane = section_plane(d, o.gear)
        if plane is None:
            return []
        v = VIEWS["right" if plane == "x" else "top"]
        items: list[Entity] = []
        for g, p in gears:
            s = Seen(g, p, v)
            if s.axial:
                items += _cross_section(s, -p.at[1] / s.axes[2][1]).items
            elif abs(p.at[0 if plane == "x" else 1]) < 1e-6:
                items += section_view(s, o).items
        return items + (_loop_section(d, plane) if d.loop and not o.gear else [])
    looks = []
    for g, p in gears:
        s = Seen(g, p, VIEWS[name])
        looks.append((s, end_view(s, o) if s.axial else side_view(s, o)))
    out: list[Entity] = []
    for i, (s, look) in enumerate(looks):
        covers = []
        for j, (t, other) in enumerate(looks):
            if i == j or other.depth <= look.depth + 1e-6:
                continue
            if s.axial and t.axial and other.ends[0] < look.ends[1] - 1e-6:
                continue  # side by side: they mesh
            covers.append(other.shadow)
        for e in look.items:
            out += [e] if getattr(e, "layer", "") == "CENTER" else _hide(e, covers)
    return out + (_loop_view(d, name) if d.loop and not o.gear else [])


def _loop_offsets(d: Design) -> tuple[float, float]:
    """The band lies between these distances from the pitch line; negative: inside."""
    assert d.loop
    if d.loop.kind == "belt":
        b = BELTS[d.loop.size]
        return -b.pld, b.height - b.tooth - b.pld
    half = CHAINS[d.loop.size].plate / 2
    return -half, half


def _loop_view(d: Design, name: str) -> list[Entity]:
    """Belt and chain are bought: thin lines, and the pitch line of the chain."""
    q = d.loop
    assert q
    low, high = _loop_offsets(d)
    if name in ("front", "back"):
        mirror = -1 if name == "back" else 1

        def line(off: float, layer: Layer) -> Poly:
            pts, n = [], 240
            stops = sorted({q.path.length * i / n for i in range(n)} | set(q.path.stops))
            for at in stops:
                (x, y), t = q.path.at(at)
                pts.append((mirror * (x + off * math.cos(t)), y + off * math.sin(t)))
            return Poly(pts, True, layer)

        return [line(low, "THIN"), line(high, "THIN"), *([line(0, "CENTER")] if q.kind == "chain" else [])]
    if name in ("left", "right"):
        return []
    v = VIEWS[name]
    a, b = -q.path.r1 - high, q.path.a + q.path.r2 + high
    z = [q.z - q.width / 2, q.z + q.width / 2]
    return [Poly([(x, h * v[1][2]) for x, h in ((a, z[0]), (b, z[0]), (b, z[1]), (a, z[1]))], True, "THIN")]


def _loop_section(d: Design, plane: str) -> list[Entity]:
    q = d.loop
    if q is None or plane != "y" or q.kind == "chain":
        return []
    low, high = _loop_offsets(d)
    up = VIEWS["top"][1][2]
    out: list[Entity] = []
    for a, b in ((-q.path.r1 - high, -q.path.r1 - low), (q.path.a + q.path.r2 + low, q.path.a + q.path.r2 + high)):
        z0, z1 = up * (q.z - q.width / 2), up * (q.z + q.width / 2)
        loop = [(a, z0), (b, z0), (b, z1), (a, z1)]
        out += [Poly(loop, True), Hatch([loop])]
    return out


# --- dimensions ----------------------------------------------------------------------------------

def _dimensions(d: Design, name: str, o: Options, h: float, items: list[Entity]) -> list[Entity]:
    """`h`: text height."""
    box = x0, y0, x1, y1 = bounds(items, h)
    out: list[Entity] = []
    step = 3 * h
    gears = _alone(d, o.gear)
    drawn = [v for v in o.views if v != "section" or section_plane(d, o.gear)]
    lengthwise = [v for v in drawn if v in ("section", "left", "right", "top", "bottom")]
    v = VIEWS["right" if section_plane(d, o.gear) == "x" else "top"] if name == "section" else VIEWS[name]
    if o.gear:
        g, p = gears[0]
        s = Seen(g, p, v)
        if g.shape == "rack":
            return _rack_dims(s, name, step, (x0, y0, x1, y1))
        if s.axial:
            return _end_dims(s, step, not lengthwise)
        return _side_dims(s, step) if name == lengthwise[0] else []
    # the set: centre distances, tip circles, widths
    seen = [Seen(g, p, v) for g, p in gears]
    done: set[tuple[Point, Point]] = set()
    level = y0 - step
    for m in d.meshes:
        a, b = seen[m.a], seen[m.b]
        if m.kind in ("rack", "bevel") or not (a.axial and b.axial):
            continue
        p, q = sorted((round(u, 6), round(t, 6)) for u, t in (a.middle, b.middle))
        repeated = d.project.kind == "planetary" and done  # one planet is enough
        if math.dist(p, q) < 1e-6 or (p, q) in done or repeated:
            continue
        done.add((p, q))
        angle = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
        if abs(math.sin(math.radians(angle))) < 1e-9:
            out.append(Dim(p, q, (0, level)))
            level -= step
        elif abs(math.cos(math.radians(angle))) < 1e-9:
            out.append(Dim(p, q, (x0 - step, 0), 90))
            x0 -= step
        else:
            out.append(Dim(p, q, ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), angle))
    if d.project.kind == "worm" and name in ("front", "back"):
        g1, g2 = seen
        out.append(Dim(g1.middle, g2.middle, (0, level)))
        level -= step
    done_parts: set[int] = set()
    spread = 0
    for s in seen:
        if s.g.index in done_parts or s.g.shape == "rack":
            continue
        if s.axial and name != "section":
            done_parts.add(s.g.index)
            r = s.g.reach
            (u, t), first = s.middle, 125 if s.middle[0] < (x0 + x1) / 2 - 1e-6 else 55
            turn = first + (0, 180, -30, 150, -15, 165, -45, 135)[spread % 8]
            spread += 1
            c, q = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            edge = min(((box[2] if c > 0 else box[0]) - u) / c, ((box[3] if q > 0 else box[1]) - t) / q)
            out.append(Round(s.middle, r, turn, max(min(edge + 1.5 * h, edge / 0.8 + h), r + 2.5 * h)))
    if name == lengthwise[0] if lengthwise else False:
        level = min(y0 - step, level)
        right = x1 + step
        for s in seen:
            if s.axial or s.g.index in done_parts or s.g.shape == "rack":
                continue
            done_parts.add(s.g.index)
            (cx, cy, _), _e = s.across()
            g = s.g
            r = g.reach
            z = (g.bevel.on_back(g.bevel.tip)[1],) * 2 if g.bevel else (0.0, g.spec.width)
            p, q = s(r * cx, r * cy, z[0]), s(-r * cx, -r * cy, z[0])
            flat = abs(p[1] - q[1]) < 1e-6  # the axis stands upright on the sheet
            if g.bevel:
                out.append(Dim(p, q, (0, level) if flat else (right, 0), 0 if flat else 90, "Ø"))
            else:
                a, b = s(r * cx, r * cy, 0), s(r * cx, r * cy, g.spec.width)
                out.append(Dim(a, b, (right, 0) if flat else (0, level), 90 if flat else 0))
            if flat == bool(g.bevel):
                level -= step
            else:
                right += step
    if d.project.kind == "rack" and name in ("front", "back"):
        a = seen[0].middle
        out.append(Dim(a, (a[0], a[1] - d.pair["a"]), (x0 - step, 0), 90))
    return out


def _end_dims(s: Seen, step: float, all_diameters: bool) -> list[Entity]:
    g, spec = s.g, s.g.spec
    outer = g.reach
    out: list[Entity] = []
    if all_diameters:
        out.append(Round(s.middle, outer, 50, outer + step))
        out.append(Round(s.middle, g.r, 25, outer + step))
        out.append(Round(s.middle, g.ra if g.shape == "internal" else g.rf, 0.001, outer + 1.5 * step))
        if g.hub:
            out.append(Round(s.middle, g.hub[0] / 2, 205, outer + step))
        if g.bore:
            out.append(Round(s.middle, spec.bore / 2, 230, outer + step))
    if g.bore and spec.bore_type == "keyway":
        b, t = keyway(spec)
        r = spec.bore / 2
        top = r + t
        out.append(Dim(s(-b / 2, top, 0), s(b / 2, top, 0), (0, s(0, outer, 0)[1] + step)))
        out.append(Dim(s(0, -r, 0), s(b / 2, top, 0), (s.middle[0] - outer - step, 0), 90))
    elif g.bore and spec.bore_type == "dcut":
        r, y = spec.bore / 2, (spec.flat or 0.9 * spec.bore) - spec.bore / 2
        out.append(Dim(s(0, -r, 0), s(0, y, 0), (s.middle[0] - outer - step, 0), 90))
    if g.holes and isinstance(g.holes[0], Arc):
        h = g.holes[0]
        out.append(Round(s(*h.c, 0), h.r, 100, h.r + outer - math.hypot(*h.c) + 0.8 * step))
        out.append(Dim(s(0, 0, 0), s(*h.c, 0), (s.middle[0] + outer + step, 0), 90, "R"))
    return out


def _side_dims(s: Seen, step: float) -> list[Entity]:
    """Diameters above and below each other at the side of the gear, widths below it."""
    g, spec = s.g, s.g.spec
    (cx, cy, _), _eye = s.across()
    z0, z1 = body_ends(g)
    width = spec.width
    flat = abs(s(cx, cy, 0)[1] - s.middle[1]) < 1e-6  # radius runs along u
    outer = g.reach
    out: list[Entity] = []

    def across(r: float, z: float, n: float, high: bool) -> None:
        p, q = s(r * cx, r * cy, z), s(-r * cx, -r * cy, z)
        far = s(0, 0, z1 + n * step if high else z0 - n * step)
        out.append(Dim(p, q, far, 0 if flat else 90, "Ø"))

    tip = g.bevel.on_back(g.bevel.tip)[1] if g.bevel else 0.0
    across(outer, tip, 3, False)
    across(g.r, 0.0, 2, False)
    if outer > g.ra + 1e-6 and g.outside:  # the teeth inside of the flanges
        across(g.ra, 0.0, 4, False)
    if g.shape == "internal":
        across(g.ra, 0.0, 1, False)
    elif not g.bevel and g.shape != "carrier":
        across(g.rf, 0.0, 1, False)
    if g.bore:
        across(spec.bore / 2, g.bevel.faces[1] if g.bevel else z1, 1, True)
    if g.hub:
        across(g.hub[0] / 2, z0 if g.bevel else z1, 2, True)
    if g.bevel:
        across(g.bevel.on_front(g.bevel.tip)[0], g.bevel.on_front(g.bevel.tip)[1], 3, True)

    def along(a: float, b: float, r: float, n: float) -> None:
        base = s(-(outer + n * step) * cx, -(outer + n * step) * cy, 0)
        out.append(Dim(s(-r * cx, -r * cy, a), s(-r * cx, -r * cy, b), base, 90 if flat else 0))

    if g.bevel:
        along(g.bevel.faces[0], g.bevel.faces[1], g.bevel.on_front(g.bevel.inner)[0], 1)
        along(0, g.bevel.height, 0, 2)  # to the apex
    else:
        along(0, width, outer, 1)
        if g.length != (0.0, width):
            along(z0, z1, g.hub[0] / 2 if g.hub else outer, 2)
    return out


def _rack_dims(s: Seen, name: str, step: float, box: tuple[float, float, float, float]) -> list[Entity]:
    g, width = s.g, s.g.spec.width
    x0, x1 = g.rack_ends()
    low = g.rf - g.spec.rim
    if s.axial:
        t = g.turned(width if s.axial > 0 else 0)
        n = g.rack_spaces()[-1]
        return [
            Dim(s(x0 + t, low, 0), s(x1 + t, low, 0), (0, box[1] - step)),
            Dim(s(x1 + t, low, 0), s(x1 + t, g.ra, 0), (s(x1 + t, 0, 0)[0] + (step if s.axial > 0 else -step), 0), 90),
            Dim(s((n - 1) * g.pitch + t, g.rf, 0), s(n * g.pitch + t, g.rf, 0), (0, box[3] + step)),
            Dim(s(x0 + t, low, 0), s(x0 + t, 0, 0), (s(x0 + t, 0, 0)[0] - (step if s.axial > 0 else -step), 0), 90),
        ]
    if name in ("top", "bottom"):
        return [Dim(s(x0, 0, 0), s(x0, 0, width), (box[0] - step, 0), 90)]
    return [Dim(s(0, low, 0), s(0, low, width), (0, box[1] - step))]


# --- the sheet -----------------------------------------------------------------------------------

SCALES = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50]
# (column, row) of each view in first-angle projection; third angle mirrors both
SLOTS = {"front": (0, 0), "left": (1, 0), "right": (-1, 0), "top": (0, -1), "bottom": (0, 1), "back": (2, 0)}


def sheet(p: Project, o: Options) -> Sheet:
    teeth = max(g.teeth for g in (p.train if p.kind == "train" else (p.gear1, p.gear2)))
    d = design(p, 2 if o.teeth == "true" and teeth <= 200 else 1)
    names = [v for v in dict.fromkeys(o.views) if v in VIEWS or (v == "section" and section_plane(d, o.gear))]
    views = {v: view_items(d, v, o) for v in names}
    if not views:
        return Sheet()
    size = sum(max(b[2] - b[0], b[3] - b[1]) for b in (bounds(i, 0) for i in views.values())) or 1.0
    wanted = 260 / size  # of the 420 mm of A3
    scale = max((s for s in SCALES if s <= wanted), default=SCALES[0])
    out = Sheet(h=round(3.5 / scale, 3), scale=scale)
    h = out.h
    if o.dims:
        for v, items in views.items():
            items += _dimensions(d, v, o, h, items)
    if "section" in views and "front" in views:
        views["front"] += _section_marks(d, o, views["front"], h)

    # a grid: views of one row share the height, those of one column the position
    place: dict[str, tuple[int, int]] = {}
    turn = -1 if o.angle == "third" else 1
    for v in views:
        if v != "section":
            place[v] = (SLOTS[v][0] * (turn if v != "back" else 1), SLOTS[v][1] * turn)
    if "section" in views:
        if section_plane(d, o.gear) == "x":
            place["section"] = (max((c for c, r in place.values() if r == 0), default=-1) + 1, 0)
        else:
            place["section"] = (0, min((r for c, r in place.values() if c == 0), default=1) - 1)
    boxes = {v: bounds(items, h) for v, items in views.items()}
    gap = 5 * h
    xs = _tracks({c for c, _ in place.values()}, lambda c: [boxes[v][0::2] for v in views if place[v][0] == c], gap)
    ys = _tracks({r for _, r in place.values()}, lambda r: [boxes[v][1::2] for v in views if place[v][1] == r],
                 gap + 2 * h)
    for v, items in views.items():
        dx, dy = xs[place[v][0]], ys[place[v][1]]
        out.items += [_shift(e, dx, dy) for e in items]
        if len(views) > 1:
            b = boxes[v]
            label = "A–A" if v == "section" else w(f"view_{v}", o.lang)
            out.items.append(Text(((b[0] + b[2]) / 2 + dx, b[1] + dy - 2.2 * h), label, h, "middle"))
    if o.table:
        b = out.box()
        parts = [o.gear] if o.gear else [g.index for g in d.gears]
        y = b[3]
        for i in range(0, len(parts), 6):
            y = _table(out, d, parts[i:i + 6], b[2] + gap, y, h, o.lang) - 2 * h
    return out


def _tracks(keys: set[int], sizes: Callable[[int], list[tuple[float, ...]]], gap: float) -> dict[int, float]:
    out, at = {}, 0.0
    for n, k in enumerate(sorted(keys)):
        low, high = min(a for a, _ in sizes(k)), max(b for _, b in sizes(k))
        out[k] = 0.0 if n == 0 else at + gap - low
        at = out[k] + high
    return out


def _section_marks(d: Design, o: Options, items: list[Entity], h: float) -> list[Entity]:
    x0, y0, x1, y1 = bounds(items, h)
    a, b = 0.6 * h, 2.2 * h
    if section_plane(d, o.gear) == "x":
        return [Poly([(0, y1 + a), (0, y1 + b)]), Poly([(0, y0 - a), (0, y0 - b)]),
                Text((0.5 * h, y1 + a), "A", 1.4 * h), Text((0.5 * h, y0 - b), "A", 1.4 * h)]
    return [Poly([(x0 - b, 0), (x0 - a, 0)]), Poly([(x1 + a, 0), (x1 + b, 0)]),
            Text((x0 - b, 0.5 * h), "A", 1.4 * h), Text((x1 + a, 0.5 * h), "A", 1.4 * h)]


def _shift(e: Entity, dx: float, dy: float) -> Entity:
    def m(p: Point) -> Point:
        return p[0] + dx, p[1] + dy

    if isinstance(e, Poly):
        return Poly([m(p) for p in e.pts], e.closed, e.layer)
    if isinstance(e, Circle):
        return Circle(m(e.c), e.r, e.layer)
    if isinstance(e, Text):
        return Text(m(e.at), e.text, e.h, e.anchor, e.layer)
    if isinstance(e, Hatch):
        return Hatch([[m(p) for p in loop] for loop in e.loops])
    if isinstance(e, Dim):
        return Dim(m(e.a), m(e.b), m(e.base), e.angle, e.prefix)
    return Round(m(e.c), e.r, e.angle, e.out)


def gear_table(d: Design, i: int, lang: Lang, mates: bool = True) -> list[tuple[str, str]]:
    """The table of gear data that belongs on a drawing."""
    g = d.gears[i - 1]
    p = system_of(d, g)
    v = gear_values(g, p)
    if g.shape in ("pulley", "sprocket", "carrier"):
        return _wheel_table(d, g, v, lang, mates)
    rows = [(w("teeth" if not g.worm else "starts", lang), str(g.z)),
            (w(module_name(d.project), lang), fmt(p.module)),
            (w("pressure_angle", lang), f"{fmt(p.pressure_angle)}°")]
    if g.beta:
        rows += [(w("lead_angle" if g.worm else "spiral_angle" if g.bevel else "helix_angle", lang),
                  f"{fmt(90 - math.degrees(g.beta) if g.worm else math.degrees(g.beta), 3)}°"),
                 (w("hand", lang), w("herringbone" if g.herringbone else hand_of(g), lang))]
    if g.shape != "bevel":
        rows.append((w("width", lang), fmt(g.spec.width)))
    names = ["x", "d", "da", "df", "db", "delta", "h", "span", "over_pins", "Fp", "Fa", "Fb", "Fr"]
    if g.shape == "rack":
        names = ["pitch", "h", "length"]
    for k in names:
        if k not in v or (k == "x" and g.worm):
            continue
        label = w(k, lang)
        if k == "span":
            if "span_max" in v:
                rows += [(w("span_k", lang), str(v["span_k"])),
                         (label, f"{fmt(v['span_min'], 3)} … {fmt(v['span_max'], 3)}")]
                continue
            rows.append((w("span_k", lang), str(v["span_k"])))
        if k == "over_pins":
            rows.append((w("pin", lang), fmt(v["pin"], 3)))
            if "pins_max" in v:
                lo, hi = sorted((v["pins_min"], v["pins_max"]))
                rows.append((label, f"{fmt(lo, 3)} … {fmt(hi, 3)}"))
                continue
        value = fmt(v[k], 3)
        if k in ("delta",):
            value += "°"
        if k[0] == "F":
            value += " µm"
        rows.append((label, value))
    if g.worm is False and "throat_r" in v:
        rows.append((w("throat_r", lang), fmt(v["throat_r"], 3)))
    if "Fp" in v:
        rows.insert(-4, (w("quality", lang), f"ISO 1328-1: {p.quality}"))
    return rows + (_mates_rows(d, i, lang) if mates else [])


def _wheel_table(d: Design, g: Gear, v: dict[str, float], lang: Lang, mates: bool) -> list[tuple[str, str]]:
    p = d.project
    rows = [] if g.shape == "carrier" else [
        (w("teeth", lang), str(g.z)),
        (w("belt_size", lang), p.belt.upper()) if g.shape == "pulley" else (w("chain_size", lang), p.chain.upper()),
    ]
    rows.append((w("plate" if g.shape == "carrier" else "width", lang), fmt(g.spec.width)))
    names = ["pitch", "d", "da", "df", "outer", "flange_d", "pin", "over_pins", "pins", "pin_d", "pin_l"]
    rows += [(w(k, lang), fmt(v[k], 3)) for k in names if k in v]
    return rows + (_mates_rows(d, g.index, lang) if mates else [])


def _mates_rows(d: Design, i: int, lang: Lang) -> list[tuple[str, str]]:
    rows, done = [], set()
    for m in d.meshes:
        a, b = d.placed[m.a].part, d.placed[m.b].part
        if i in (a, b) and (a, b) not in done and "a" in m.values:
            done.add((a, b))
            mate = b if i == a else a
            label = f"{w('a', lang)} ({w('gear_n', lang).format(n=mate).lower()})"
            rows.append((label, fmt(m.values["a"], 3)))
        elif "cone" in m.values:
            rows.append((w("cone", lang), fmt(m.values["cone"], 3)))
    return rows


def _table(out: Sheet, d: Design, parts: list[int], x: float, y: float, h: float, lang: Lang) -> float:
    """One column for every gear."""
    tables = [dict(gear_table(d, i, lang, len(parts) == 1)) for i in parts]
    labels = list(dict.fromkeys(k for t in tables for k in t))
    names = [gear_name(d.project.kind, d.gears[i - 1].shape, i, d.gears[i - 1].worm, lang) for i in parts]
    rows = [["", *names], *([k, *(t.get(k, "–") for t in tables)] for k in labels)]
    wide = [max(0.72 * h * len(r[k]) for r in rows) + 2 * h for k in range(len(parts) + 1)]
    line, total = 2 * h, sum(wide)
    bottom = y - len(rows) * line
    for k in range(len(rows) + 1):
        out.items.append(Poly([(x, y - k * line), (x + total, y - k * line)], layer="THIN"))
    at = x
    for k, size in enumerate(wide):
        out.items.append(Poly([(at, y), (at, bottom)], layer="THIN"))
        for n, r in enumerate(rows):
            if r[k]:
                place = (at + (size - 0.8 * h if k else 0.8 * h), y - n * line - 1.5 * h)
                out.items.append(Text(place, r[k], h, "right" if k else "left"))
        at += size
    out.items.append(Poly([(at, y), (at, bottom)], layer="THIN"))
    return bottom


# --- DXF -----------------------------------------------------------------------------------------

STYLES = {  # colour, line type, line weight in 1/100 mm
    "OUTLINE": (7, "CONTINUOUS", 50), "THIN": (8, "CONTINUOUS", 18), "HIDDEN": (3, "DASHED", 25),
    "CENTER": (1, "CENTER", 18), "DIM": (4, "CONTINUOUS", 18), "TEXT": (7, "CONTINUOUS", 25),
    "HATCH": (8, "CONTINUOUS", 13),
}  # fmt: skip


def write_dxf(s: Sheet, path: Path, for_dwg: bool = False) -> None:
    """for_dwg: to be converted by SOLIDWORKS. Lines and text in place of dimension objects, and layer names
    that the user's drawing template does not have (its colours would win)."""
    import ezdxf
    from ezdxf.enums import TextEntityAlignment as Align

    doc = ezdxf.new("R2010", setup=True)
    doc.units = 4  # mm
    doc.header["$MEASUREMENT"] = 1
    doc.header["$LWDISPLAY"] = 1
    doc.header["$LTSCALE"] = s.h / 6
    doc.styles.new("VULCAN", dxfattribs={"font": "arial.ttf"})
    for name, (color, kind, weight) in STYLES.items():
        doc.layers.add(name, color=color, linetype=kind, lineweight=weight)
    style = doc.dimstyles.new("VULCAN")
    for k, v in {"dimtxt": s.h, "dimasz": s.h, "dimexe": s.h / 2, "dimexo": s.h / 4, "dimgap": s.h / 3, "dimdec": 2,
                 "dimzin": 8, "dimtad": 1, "dimtih": 0, "dimtoh": 0, "dimscale": 1, "dimlfac": 1, "dimdsep": 46,
                 "dimtxsty": "VULCAN", "dimtix": 0, "dimtofl": 1}.items():  # fmt: skip
        style.dxf.set(k, v)
    space = doc.modelspace()
    align = {"left": Align.LEFT, "middle": Align.CENTER, "right": Align.RIGHT}
    for e in s.items:
        if isinstance(e, Poly):
            at = {"layer": e.layer}
            if len(e.pts) == 2:
                space.add_line(e.pts[0], e.pts[1], dxfattribs=at)
            else:
                line = space.add_lwpolyline(e.pts[:1], close=e.closed, dxfattribs=at)
                # all at once: add_lwpolyline copies what it has for every further point
                line.lwpoints.set([(x, y, 0.0, 0.0, 0.0) for x, y in e.pts])
        elif isinstance(e, Circle):
            space.add_circle(e.c, e.r, dxfattribs={"layer": e.layer})
        elif isinstance(e, Text):
            t = space.add_text(e.text, height=e.h, dxfattribs={"layer": e.layer, "style": "VULCAN"})
            t.set_placement(e.at, align=align[e.anchor])
        elif isinstance(e, Hatch):
            hatch = space.add_hatch(dxfattribs={"layer": "HATCH"})
            hatch.set_pattern_fill("ANSI31", scale=s.h / 4)
            for n, loop in enumerate(e.loops):
                hatch.paths.add_polyline_path(loop, is_closed=True, flags=1 if n == 0 else 16)
        elif isinstance(e, Dim):
            a, b = sorted((e.a, e.b), key=lambda q: (round(q[0], 6), q[1]) if e.angle != 90 else (0, q[1]))
            space.add_linear_dim(base=e.base, p1=a, p2=b, angle=e.angle, dimstyle="VULCAN",
                                 text=("%%c<>" if e.prefix == "Ø" else f"{e.prefix}<>"),
                                 dxfattribs={"layer": "DIM"}).render()
        else:
            t = math.radians(e.angle)
            c, q = math.cos(t), math.sin(t)
            space.add_diameter_dim(center=e.c, radius=e.r, dimstyle="VULCAN", text="<>",
                                   location=(e.c[0] + e.out * c, e.c[1] + e.out * q),
                                   dxfattribs={"layer": "DIM"}).render()
            near = max(e.out - 2 * s.h, e.r)
            space.add_line((e.c[0] + e.r * c, e.c[1] + e.r * q), (e.c[0] + near * c, e.c[1] + near * q),
                           dxfattribs={"layer": "DIM"})
    if for_dwg:
        for dim in list(space.query("DIMENSION")):
            for part in dim.explode():
                part.dxf.layer, part.dxf.color = "DIM", 256  # by layer
                if part.dxftype() == "MTEXT":
                    part.text = part.text.replace("%%c", "Ø")
        for name in STYLES:
            doc.layers.get(name).rename(f"GEAR_{name}")
    doc.set_modelspace_vport(height=1.1 * (s.box()[3] - s.box()[1]) or 10,
                             center=((s.box()[0] + s.box()[2]) / 2, (s.box()[1] + s.box()[3]) / 2))
    doc.saveas(path)


# --- SVG -----------------------------------------------------------------------------------------

def to_svg(s: Sheet) -> str:
    """Colours come from the page: classes named after the layers."""
    x0, y0, x1, y1 = s.box()
    pad = 2 * s.h
    u = s.h / 3.5  # one mm of paper
    dash = {"HIDDEN": f"{3 * u:.4g} {1.5 * u:.4g}", "CENTER": f"{8 * u:.4g} {1.5 * u:.4g} {1.2 * u:.4g} {1.5 * u:.4g}"}
    out: list[str] = []

    def n(v: float) -> str:
        return f"{v:.4f}".rstrip("0").rstrip(".") or "0"

    def attr(layer: str) -> str:
        extra = f' stroke-dasharray="{dash[layer]}"' if layer in dash else ""
        return f'class="{layer.lower()}"{extra}'

    def path(pts: list[Point], closed: bool = False) -> str:
        return "M" + "L".join(f"{n(x)} {n(-y)}" for x, y in pts) + ("Z" if closed else "")

    def text(at: Point, value: str, h: float, anchor: str, turn: float = 0.0, cls: str = "text",
             rich: bool = False) -> None:
        spin = f' transform="rotate({n(-turn)} {n(at[0])} {n(-at[1])})"' if turn else ""
        side = {"left": "start", "middle": "middle", "right": "end"}[anchor]
        out.append(f'<text class="{cls}" x="{n(at[0])}" y="{n(-at[1])}" font-size="{n(1.35 * h)}" '
                   f'text-anchor="{side}"{spin}>{inner(value, h) if rich else html.escape(value)}</text>')

    def inner(value: str, h: float) -> str:
        parts, below = [], False
        for t, low in runs(value):
            shift = f' dy="{n((0.3 if low else -0.3) * h)}"' if low != below else ""
            size = f' font-size="{n(1.35 * h * SMALL)}"' if low else ""
            parts.append(f"<tspan{shift}{size}>{html.escape(t)}</tspan>")
            below = low
        return "".join(parts)

    def arrow(tip: Point, a: float, cls: str = "arrow") -> None:
        half, c, q = s.h / 6, math.cos(a), math.sin(a)
        x, y = tip[0] - s.h * c, tip[1] - s.h * q
        pts = [tip, (x - half * q, y + half * c), (x + half * q, y - half * c)]
        out.append(f'<path class="{cls}" d="{path(pts, True)}"/>')

    for e in s.items:
        if isinstance(e, Hatch):
            out.append(f'<path class="hatch" fill="url(#vg-hatch)" fill-rule="evenodd" d="'
                       f'{"".join(path(q, True) for q in e.loops)}"/>')
        elif isinstance(e, Poly):
            out.append(f'<path {attr(e.layer)} d="{path(e.pts, e.closed)}"/>')
        elif isinstance(e, Circle):
            out.append(f'<circle {attr(e.layer)} cx="{n(e.c[0])}" cy="{n(-e.c[1])}" r="{n(e.r)}"/>')
        elif isinstance(e, Text):
            text(e.at, e.text, e.h, e.anchor, 0, "text" if e.layer == "TEXT" else f"text {e.layer.lower()}", e.rich)
        elif isinstance(e, Arrow):
            a = math.atan2(e.b[1] - e.a[1], e.b[0] - e.a[0])
            out.append(f'<path {attr(e.layer)} d="{path([e.a, e.b])}"/>')
            arrow(e.b, a, f"arrow {e.layer.lower()}")
            if e.both:
                arrow(e.a, a + math.pi, f"arrow {e.layer.lower()}")
        elif isinstance(e, Dim):
            p, q = ends(e)
            if math.dist(p, q) < 1e-9:
                continue
            a = math.atan2(q[1] - p[1], q[0] - p[0])
            for m, foot in ((e.a, p), (e.b, q)):
                far = math.dist(m, foot)
                if far > 0.3 * s.h:
                    k = (far + s.h / 2) / far
                    end = (m[0] + (foot[0] - m[0]) * k, m[1] + (foot[1] - m[1]) * k)
                    out.append(f'<path class="dim" d="{path([m, end])}"/>')
            value = e.text or e.prefix + fmt(math.dist(p, q), 2)
            tight = math.dist(p, q) < 2.5 * s.h
            if tight:  # arrows from outside
                c, t = math.cos(a) * 2.5 * s.h, math.sin(a) * 2.5 * s.h
                out.append(f'<path class="dim" d="{path([(p[0] - c, p[1] - t), (q[0] + c, q[1] + t)])}"/>')
            else:
                out.append(f'<path class="dim" d="{path([p, q])}"/>')
            arrow(p, a if tight else a + math.pi)
            arrow(q, a + math.pi if tight else a)
            turn = math.degrees(a)
            turn = turn - 180 if turn > 90.001 else turn + 180 if turn <= -89.999 else turn
            t = math.radians(turn)
            wide = 0.75 * s.h * letters(value, bool(e.text))
            aside = (math.dist(p, q) / 2 + 1.3 * s.h + wide / 2) if tight or wide > math.dist(p, q) else 0.0
            up = (0.6 if e.text else 0.4) * s.h
            middle = ((p[0] + q[0]) / 2 + aside * math.cos(t) - up * math.sin(t),
                      (p[1] + q[1]) / 2 + aside * math.sin(t) + up * math.cos(t))
            text(middle, value, s.h, "middle", turn, "dimtext", bool(e.text))
        else:
            t = math.radians(e.angle)
            c, q = math.cos(t), math.sin(t)
            far = (e.c[0] + e.out * c, e.c[1] + e.out * q)
            side = 1 if c >= 0 else -1
            wide = 0.75 * s.h * (len(fmt(2 * e.r, 2)) + 1)
            on = (e.c[0] + e.r * c, e.c[1] + e.r * q)
            back = (e.c[0] - e.r * c, e.c[1] - e.r * q)
            out.append(f'<path class="dim" d="{path([back, far, (far[0] + side * wide, far[1])])}"/>')
            arrow(on, t + (math.pi if e.out > e.r + 2 * s.h else 0))
            arrow(back, t + math.pi)
            text((far[0] + side * wide / 2, far[1] + 0.4 * s.h), "Ø" + fmt(2 * e.r, 2), s.h, "middle", 0, "dimtext")
    gap = 1.6 * u
    pattern = (f'<defs><pattern id="vg-hatch" width="{n(gap)}" height="{n(gap)}" patternUnits="userSpaceOnUse" '
               f'patternTransform="rotate(-45)"><path class="hatchline" d="M0 0H{n(gap)}"/></pattern></defs>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{n(x0 - pad)} {n(-y1 - pad)} {n(x1 - x0 + 2 * pad)} '
            f'{n(y1 - y0 + 2 * pad)}" style="--u:{n(u)}px">{pattern}{"".join(out)}</svg>')


__all__ = ["Options", "Sheet", "sheet", "to_svg", "write_dxf"]
