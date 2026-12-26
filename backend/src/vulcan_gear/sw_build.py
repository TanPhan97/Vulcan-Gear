"""Builds native, editable SOLIDWORKS documents from a design.

Part: blank, one tooth space cut with exact involute and trochoid splines, pattern, hub, bore. The
finished volume is compared with the calculated one, so a wrong feature never passes silently.
Assembly: both parts at the centre distance, in mesh, with a gear or rack-and-pinion mate.
The SOLIDWORKS API works in metres and radians.
"""

from __future__ import annotations

import contextlib
import math
import re
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import addin
from .bevel import Bevel, Point3
from .curves import Arc, Line, Point, Segment, Spline, polar
from .design import Design, Gear, Loop, Placed, design, hand_of, key_solid, system_of
from .drives import Carrier, Pulley, Sprocket
from .loops import (
    ASIDE,
    GRIP,
    belt_outline,
    can_move,
    chain_layers,
    guide,
    has_teeth,
    leaders,
    loose_link,
    loose_tooth,
    loose_volumes,
    motion,
    strip,
)
from .loops import volume as loop_volume
from .model import Links, Project
from .strength import material
from .sw_link import SolidWorksError, doubles, nothing, out_long, session, val
from .throat import LAND, ThroatedWheel

MM = 0.001
TEMPLATE_PART, TEMPLATE_ASSEMBLY = 8, 9  # swUserPreferenceStringValue_e
BLIND, THROUGH_ALL, MID_PLANE = 0, 1, 6
TWIST_ALONG_PATH = 8
COINCIDENT, DISTANCE, ANGLE, GEAR, RACK_PINION, CLOSEST = 0, 5, 6, 10, 13, 2
AXIS = "Gear Axis"
LINKS = ("Path link 1", "Path link 2")  # axes that run along the path of a belt or chain
MATE = "VG "
ASSEMBLY = "assembly"
LOOP = "loop"  # key of the belt or chain among the parts
LOOP_COLOR = {"belt": "#3a3d42", "chain": "#8a9099"}
# the parts of a loop that moves; the first tooth or the first two links lead a chain pattern
LOOP_PARTS = {"belt": (("loop1", "Belt body"), ("loop2", "Belt tooth")),
              "chain": (("loop1", "Inner link"), ("loop2", "Outer link"))}
MOTION = "Vulcan Gear motion"  # custom property of that assembly: how it follows the wheels (VulcanGearAddin.cs)
CHAIN_PATTERN = 112  # swFmLocalChainPattern
PART, ASM = 1, 2  # swDocumentTypes_e
ID, FEATURES = "Vulcan Gear ID", "Vulcan Gear features"  # custom properties: whose part, made of what
PROJECT = "Vulcan Gear project"  # the numbers it was built from, to go on from the part
VOLUME_TOLERANCE = 2e-3  # relative

Report = Callable[[str, dict[str, Any]], None]


class Cancelled(SolidWorksError):
    def __init__(self) -> None:
        super().__init__("Cancelled")


@dataclass
class Built:
    title: str
    path: str = ""
    volume: float = 0.0  # mm3, measured by SOLIDWORKS
    expected: float = 0.0
    key: str = "1"  # part of the project: "1", "2", "key1"...

    @property
    def deviation(self) -> float:
        return self.volume / self.expected - 1 if self.expected else 0.0


@dataclass
class Result:
    parts: list[Built] = field(default_factory=list)
    assembly: str = ""
    warnings: list[str] = field(default_factory=list)
    folder: str = ""


def _need(obj: Any, step: str) -> Any:
    if obj is None or obj is False:
        raise SolidWorksError("SOLIDWORKS could not make the feature \"{name}\"", name=step)
    return obj


def _planes(doc: Any) -> list[Any]:
    """Front, Top and Right plane, whatever the template calls them."""
    found, f = [], val(doc, "FirstFeature")
    while f is not None and len(found) < 3:
        if val(f, "GetTypeName2") == "RefPlane":
            found.append(f)
        f = val(f, "GetNextFeature")
    if len(found) < 3:
        raise SolidWorksError("The SOLIDWORKS template has no standard planes")
    return found


def _new(app: Any, kind: int) -> Any:
    template = str(app.GetUserPreferenceStringValue(kind) or "")
    if not template or not Path(template).is_file():
        raise SolidWorksError(
            "SOLIDWORKS has no default template. Set it in Options > System Options > Default Templates")
    doc = app.NewDocument(template, 0, 0, 0)
    if doc is None:
        raise SolidWorksError("SOLIDWORKS could not make a document from the template {path}", path=template)
    return doc


class Quiet:
    """SOLIDWORKS does not draw its window and its feature tree after every single step meanwhile: about
    twice as fast. Everything is switched on again at the end, also after an error."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self.docs: list[Any] = []

    def __enter__(self) -> Quiet:
        with contextlib.suppress(Exception):
            self.app.CommandInProgress = True
        return self

    def add(self, doc: Any) -> Any:
        self.docs.append(doc)
        self._draws(doc, False)
        return doc

    def done(self, doc: Any) -> None:
        self.docs = [d for d in self.docs if d is not doc]
        self._draws(doc, True)

    def __exit__(self, *_: object) -> None:
        for doc in self.docs:
            self._draws(doc, True)
        with contextlib.suppress(Exception):
            self.app.CommandInProgress = False

    @staticmethod
    def _draws(doc: Any, on: bool) -> None:
        with contextlib.suppress(Exception):  # closed meanwhile, or no window
            doc.FeatureManager.EnableFeatureTree = on
        with contextlib.suppress(Exception):
            view = val(doc, "ActiveView")
            view.EnableGraphicsUpdate = on
            if on:
                val(doc, "GraphicsRedraw2")


class Part:
    """One part document, new or cleared for a new version of the gear. Every step fails with the
    name of its feature; the names are kept for the next update."""

    def __init__(self, app: Any, report: Callable[[str], None], doc: Any = None, quiet: Quiet | None = None) -> None:
        self.doc = doc or _new(app, TEMPLATE_PART)
        self.quiet = quiet
        if quiet:
            quiet.add(self.doc)
        self.fm, self.sm = self.doc.FeatureManager, self.doc.SketchManager
        self.front, self.top, self.right = _planes(self.doc)
        self.report = report
        self.made: list[str] = []

    # --- sketches --------------------------------------------------------------------------------

    def sketch(self, plane: Any, name: str, segments: list[Segment], where: Callable[[Point], Point3] | None = None,
               axis: tuple[Point, Point] | None = None, points: tuple[Point, ...] = ()) -> Any:
        self.doc.ClearSelection2(True)
        plane.Select2(False, 0)
        self.sm.InsertSketch(True)
        self.sm.AddToDB = True  # exact coordinates: no snapping to what is near
        try:
            place = self._to_sketch(where) if where else None
            for s in segments:
                _need(self._draw(_moved(s, place) if place else s), name)
            if axis and place:
                a, b = (place(q) for q in axis)
                _need(self.sm.CreateCenterLine(a[0] * MM, a[1] * MM, 0, b[0] * MM, b[1] * MM, 0), name)
            for q in points:
                x, y = place(q) if place else q
                _need(self.sm.CreatePoint(x * MM, y * MM, 0), name)
        finally:
            self.sm.AddToDB = False
            self.sm.InsertSketch(True)
        return self._named(self.doc.FeatureByPositionReverse(0), name)

    def _to_sketch(self, where: Callable[[Point], Point3]) -> Callable[[Point], Point]:
        """The open sketch has its own axes; `where` gives the place of a point in the part."""
        m = [float(v) for v in val(self.sm.ActiveSketch.ModelToSketchTransform, "ArrayData")]

        def to(q: Point) -> Point:
            x, y, z = where(q)
            return (x * m[0] + y * m[3] + z * m[6] + m[9] / MM, x * m[1] + y * m[4] + z * m[7] + m[10] / MM)

        return to

    def _draw(self, s: Segment) -> Any:
        def m(p: Point) -> tuple[float, float, float]:
            return p[0] * MM, p[1] * MM, 0.0

        if isinstance(s, Line):
            return self.sm.CreateLine(*m(s.a), *m(s.b))
        if isinstance(s, Arc):
            if abs(abs(s.a1 - s.a0) - 2 * math.pi) < 1e-9:
                return self.sm.CreateCircleByRadius(*m(s.c), s.r * MM)
            return self.sm.CreateArc(*m(s.c), *m(s.a), *m(s.b), 1 if s.a1 > s.a0 else -1)
        return self.sm.CreateSpline2(doubles([v for p in s.pts for v in m(p)]), False)

    # --- features --------------------------------------------------------------------------------

    def _select(self, *what: tuple[Any, int]) -> None:
        self.doc.ClearSelection2(True)
        for i, (f, mark) in enumerate(what):
            if not f.Select2(i > 0, mark):
                raise SolidWorksError("SOLIDWORKS could not select \"{name}\"", name=str(f.Name))

    def _direction(self, sk: Any, line: str) -> None:
        """Selects a sketch and the line it is extruded along (the segment, a sketch is ignored)."""
        self._select((sk, 0))
        if line and not self.doc.Extension.SelectByID2(
                f"Line1@{line}", "EXTSKETCHSEGMENT", 0, 0, 0, True, 16, nothing(), 0):
            raise SolidWorksError("SOLIDWORKS could not select \"{name}\"", name=line)

    def _named(self, f: Any, name: str) -> Any:
        _need(f, name).Name = name
        self.made.append(name)
        return f

    def boss(self, name: str, segments: list[Segment], depth: float, along: str = "",
             slope: float = 0.0, plane: Any = None, end: int = BLIND) -> Any:
        self.report(name)
        sk = self.sketch(plane or self.front, f"{name} sketch", segments)
        self._direction(sk, along)
        if along:  # the depth is measured along the line
            depth *= math.hypot(1, slope)
        f = self.fm.FeatureExtrusion3(
            True, False, False, end, 0, depth * MM, 0, False, False, False, False, 0, 0,
            False, False, False, False, True, True, True, 0, 0, False)
        return self._named(f, name)

    def cut(self, name: str, segments: list[Segment], along: str = "") -> Any:
        """Through everything, on both sides of the front plane."""
        self.report(name)
        sk = self.sketch(self.front, f"{name} sketch", segments)
        self._direction(sk, along)
        f = self.fm.FeatureCut4(
            False, False, False, THROUGH_ALL, THROUGH_ALL, 0.01, 0.01, False, False, False, False, 0, 0,
            False, False, False, False, False, True, True, True, True, False, 0, 0, False, False)
        return self._named(f, name)

    def twisted_cut(self, name: str, segments: list[Segment], width: float, twist: float) -> Any:
        """Sweep along the axis that turns the section by `twist` (radians) over `width`.

        Alignment ("align with end faces") has to be off: with it SOLIDWORKS 2026 keeps the angle in
        the feature but cuts a straight tooth."""
        self.report(name)
        path = self.line_sketch(self.top, "Helix path", (0, 0), (0, -width))
        sk = self.sketch(self.front, f"{name} sketch", segments)
        self._select((sk, 1), (path, 4))
        f = self.fm.InsertCutSwept5(
            False, False, TWIST_ALONG_PATH, False, False, 0, 0, False, 0, 0, 0, 0, True, True,
            abs(twist), True, True, True, False, False, 0, 0)
        self._named(f, name)
        if twist < 0:  # the sign of the angle is ignored
            data = val(f, "GetDefinition")
            data.D1ReverseTwistDir = True
            _need(f.ModifyDefinition(data, self.doc, nothing()), name)
        return f

    def line_sketch(self, plane: Any, name: str, a: Point, b: Point) -> Any:
        return self.sketch(plane, name, [Line(a, b)])

    def axis(self, name: str, p: Any, q: Any) -> Any:
        self._select((p, 0), (q, 0))
        _need(self.doc.InsertAxis2(True), name)
        return self._named(self.doc.FeatureByPositionReverse(0), name)

    def around(self, name: str, seeds: list[Any], axis: Any, n: int) -> Any:
        self.report(name)
        self._select((axis, 1), *((seed, 4) for seed in seeds))
        f = self.fm.FeatureCircularPattern5(
            n, 2 * math.pi, False, "NULL", False, True, False, False, False, False, 1, 0, "NULL", False)
        return self._named(f, name)

    def along(self, name: str, seed: Any, axis: Any, n: int, pitch: float) -> Any:
        self.report(name)
        self._select((axis, 1), (seed, 4))
        f = self.fm.FeatureLinearPattern5(
            n, pitch * MM, 1, 0, False, False, "NULL", "NULL", False, False, False, False, False, False,
            False, False, False, False, 0, 0, False, False)
        return self._named(f, name)

    def chamfer(self, name: str, size: float, radius: float) -> Any:
        """45 degrees on every edge that is a full circle of this radius."""
        self.report(name)
        self.doc.ClearSelection2(True)
        for body in self.doc.GetBodies2(0, True) or ():
            for e in val(body, "GetEdges") or ():
                c = val(e, "GetCurve")
                if c is not None and val(c, "IsCircle") and abs(val(c, "CircleParams")[6] / MM - radius) < 1e-4:
                    e.Select2(True, 0)
        f = self.fm.InsertFeatureChamfer(4, 1, size * MM, math.pi / 4, 0, 0, 0, 0)
        return self._named(f, name)

    def plane(self, name: str, *selected: tuple[str, str], base: Any = None, distance: float = 0.0) -> Any:
        """Parallel to `base`, or square to the first selected line at the second selected point."""
        self.doc.ClearSelection2(True)
        if base is not None:
            base.Select2(False, 0)
            f = self.fm.InsertRefPlane(8 + (256 if distance < 0 else 0), abs(distance) * MM, 0, 0, 0, 0)
        else:
            for i, (what, kind) in enumerate(selected):
                if not self.doc.Extension.SelectByID2(what, kind, 0, 0, 0, i > 0, i, nothing(), 0):
                    raise SolidWorksError("SOLIDWORKS could not select \"{name}\"", name=what)
            f = self.fm.InsertRefPlane(2, 0, 4, 0, 0, 0)
        return self._named(f, name) if hasattr(f, "Name") else self._named(self.doc.FeatureByPositionReverse(0), name)

    def mirror(self, name: str, plane: Any, *seeds: Any) -> Any:
        self._select((plane, 2), *((seed, 1) for seed in seeds))
        return self._named(self.fm.InsertMirrorFeature2(False, False, False, False, 0), name)

    def revolve(self, name: str, sk: Any) -> Any:
        self.report(name)
        self._select((sk, 0))
        f = self.fm.FeatureRevolve2(
            True, True, False, False, False, False, 0, 0, 2 * math.pi, 0, False, False, 0, 0, 0, 0, 0, True, True, True)
        return self._named(f, name)

    def pointer(self, name: str, a: Point3, b: Point3) -> None:
        """A line in space."""
        self.doc.ClearSelection2(True)
        self.sm.Insert3DSketch(True)
        self.sm.AddToDB = True
        try:
            _need(self.sm.CreateLine(*(v * MM for v in (*a, *b))), name)
        finally:
            self.sm.AddToDB = False
            self.sm.Insert3DSketch(True)
        self._named(self.doc.FeatureByPositionReverse(0), name)

    def loft_cut(self, name: str, *profiles: Any) -> Any:
        self.report(name)
        self._select(*((s, 1) for s in profiles))
        return self._named(self.fm.InsertCutBlend(False, True, False, 1, 0, 0, False, 0, 0, 0, True, True), name)

    def reference(self, name: str, radius: float) -> None:
        """A hidden circle to dimension and mate to; the teeth do not depend on it."""
        sk = self.sketch(self.front, name, _circle(radius))
        for line in val(val(sk, "GetSpecificFeature2"), "GetSketchSegments") or ():
            line.ConstructionGeometry = True
        self._select((sk, 0))
        self.doc.BlankSketch()

    # --- check -----------------------------------------------------------------------------------

    def volume(self) -> float:
        """mm3"""
        mp = val(self.doc.Extension, "CreateMassProperty2")
        mp.UseSystemUnits = True
        return float(mp.Volume) * 1e9


def lead_ok(doc: Any, g: Gear) -> bool:
    """Is the first tooth space where it should be at the far face? The volume does not show a
    wrong hand. To be asked before the pattern, while the body has only a few vertices."""
    w = g.spec.width / 2 if g.herringbone else g.spec.width
    near = 0.002 + 0.001 * g.mn
    if isinstance(g, ThroatedWheel):
        one = g.one_pitch(w)
        want = [one[0], one[-LAND]]  # both corners of the space
        near = 0.02 * g.mn
    elif g.bevel:
        b = g.bevel
        x, y, z = b.scaled(b.project(b.space.flank.at(b.top())), b.k)
        want, w = [(x, y)], z
        near = 0.02 * g.mn
    elif g.shape == "rack":
        assert g.cutter
        half = (g.cutter.w0 + g.ra * g.cutter.tan) / math.cos(g.beta)
        middle = g.rack_spaces()[0] * g.pitch + g.twist * w
        want = [(middle - half, g.ra), (middle + half, g.ra)]
    else:
        assert g.space
        c = 0.0 if g.herringbone else g.chamfer
        r = g.ra + c if g.shape == "internal" else g.relief[0][1] if g.relief else g.ra - c
        half, middle = g.space.flank.angle(r), math.pi / 2 + g.twist * w
        want = [polar(r, middle - half), polar(r, middle + half)]
    bodies = doc.GetBodies2(0, True) or ()
    corners = [[c / MM for c in val(v, "GetPoint")] for b in bodies for v in val(b, "GetVertices") or ()]
    return all(any(math.dist(c, (*p, w)) < near for c in corners) for p in want)


def _check_lead(doc: Any, g: Gear) -> None:
    if not lead_ok(doc, g):
        raise SolidWorksError("The teeth that SOLIDWORKS made do not have the calculated helix")


def _circle(r: float) -> list[Segment]:
    return [Arc((0, 0), r, 0, 2 * math.pi)]


def _polygon(pts: list[Point]) -> list[Segment]:
    return [Line(a, b) for a, b in zip(pts, pts[1:] + pts[:1], strict=True)]


def _axial(q: Point) -> Point3:
    """(radius, z) in the plane x = 0."""
    return 0.0, q[0], q[1]


def _turned_blank(p: Part, profile: list[Segment], g: Gear) -> None:
    z0, z1 = g.ends
    p.revolve("Blank", p.sketch(p.right, "Blank sketch", profile, _axial, ((0.0, z0 - 1), (0.0, z1 + 1))))


def _discs(p: Part, g: Gear) -> None:
    """Flanges, pins and hub, each group on a plane of its own."""
    groups: dict[tuple[float, float], list[Segment]] = {}
    for x, y, r, a, b, _ in g.discs:
        groups.setdefault((a, b), []).append(Arc((x, y), r, 0, 2 * math.pi))
    w = g.spec.width
    for (a, b), circles in groups.items():
        hub = g.hub is not None and (a >= g.ends[1] - 1e-9 if g.shape == "pulley" else b <= 1e-9)
        name = "Hub" if hub else "Pins" if g.shape == "carrier" else "Back flange" if a >= w - 1e-9 else "Front flange"
        base = p.plane(f"{name} plane", base=p.front, distance=a) if abs(a) > 1e-9 else p.front
        p.boss(name, circles, b - a, plane=base)


def _carrier_part(p: Part, g: Gear) -> None:
    p.axis(AXIS, p.top, p.right)
    p.boss("Blank", _circle(g.ra), g.spec.width)
    _discs(p, g)
    if g.bore:
        p.cut("Bore", g.bore)
    p.reference("Pitch circle", g.r)


def _sprocket_blank(p: Part, g: Sprocket) -> None:
    w, rows = g.spec.width, g.relief
    (_, low), (deep, top) = rows[0], rows[-1]
    side = g.chain.pitch  # radius of the rounded sides
    a = math.asin((top - low) / side)
    lower = Arc((low, side), side, -math.pi / 2, -math.pi / 2 + a)
    upper = Arc((low, w - side), side, math.pi / 2 - a, math.pi / 2)
    _turned_blank(p, [Line((0, 0), (low, 0)), lower, Line(lower.b, upper.a), upper, Line((low, w), (0, w)),
                      Line((0, w), (0, 0))], g)
    _ = deep


def _throat_blank(p: Part, g: ThroatedWheel) -> None:
    w, r = g.spec.width, g.throat
    zs = [z for z in g.levels(2) if abs(g.tip(z) - g.outer) < 1e-6 and 0 < z < w]
    low, high = (min(zs), max(zs)) if len(zs) > 1 else (0.0, w)
    c = g.a, w / 2
    q0, q1 = (g.tip(low), low), (g.tip(high), high)
    a0, a1 = (math.atan2(q[1] - c[1], q[0] - c[0]) % (2 * math.pi) for q in (q0, q1))
    ends = [Line((g.outer, 0), (g.outer, low))] if low > 0 else []
    more = [Line((g.outer, high), (g.outer, w))] if high < w else []
    edge = g.tip(0.0)
    _turned_blank(p, [Line((0, 0), (edge, 0)), *ends, Arc(c, r, a0, a1), *more, Line((edge, w), (0, w)),
                      Line((0, w), (0, 0))], g)


def _throat_teeth(p: Part, g: ThroatedWheel) -> Any:
    profiles = []
    for i, (z, pieces) in enumerate(g.sections(), 1):
        plane = p.plane(f"Section plane {i}", base=p.front, distance=z)
        profiles.append(p.sketch(plane, f"Section {i}", pieces, lambda q, z=z: (q[0], q[1], z)))
    return p.loft_cut("Tooth space", *profiles)


def _rack_part(p: Part, g: Gear) -> None:
    axis = p.axis(AXIS, p.front, p.top)  # along X
    w = g.spec.width
    x0, x1 = g.rack_ends()
    y0, y1 = g.rf - g.spec.rim, g.ra
    slant = "Tooth direction" if g.twist else ""
    if slant:
        p.line_sketch(p.top, slant, (0, 0), (g.twist * w, -w))
    p.boss("Blank", _polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]), w, slant, g.twist)
    first = g.rack_spaces()[0] * g.pitch
    seed = p.cut("Tooth space", [_moved(s, lambda q: (q[0] + first, q[1])) for s in g.cut()], slant)
    _check_lead(p.doc, g)
    if g.z > 1:
        p.along("Teeth", seed, axis, g.z, g.pitch)


def _round_part(p: Part, g: Gear) -> None:
    axis = p.axis(AXIS, p.top, p.right)
    w = g.spec.width
    if isinstance(g, Sprocket):
        _sprocket_blank(p, g)
    elif isinstance(g, ThroatedWheel):
        _throat_blank(p, g)
    else:
        p.boss("Blank", [*(_circle(g.rim_radius) if g.shape == "internal" else []), *_circle(g.ra)], w)
    if g.chamfer:
        p.chamfer("Tip chamfer", g.chamfer, g.ra)
    name = "Tooth space"
    if isinstance(g, ThroatedWheel):
        seeds = [_throat_teeth(p, g)]
        _check_lead(p.doc, g)
    elif g.herringbone:
        seeds = [p.twisted_cut(name, g.cut(), w / 2, g.twist * w / 2)]
        _check_lead(p.doc, g)
        seeds.append(p.mirror("Second half", p.plane("Middle plane", base=p.front, distance=w / 2), seeds[0]))
    else:
        seeds = [p.twisted_cut(name, g.cut(), w, g.twist * w) if g.twist else p.cut(name, g.cut())]
        _check_lead(p.doc, g)
    if g.z > 1:
        p.around("Teeth", seeds, axis, g.z)
    if g.discs:
        _discs(p, g)
    elif g.hub:
        p.boss("Hub", _circle(g.hub[0] / 2), w + g.hub[1])
    if g.bore:
        p.cut("Bore", g.bore)
    if g.holes:
        p.cut("Lightening holes", g.holes)
    p.reference("Pitch circle", g.r)


def _bevel_part(p: Part, g: Gear) -> None:
    b = g.bevel
    assert b
    axis = p.axis(AXIS, p.top, p.right)
    z0, _ = b.faces

    profile = [(0.0, z0), b.on_back(b.inner), b.on_back(b.tip), b.on_front(b.tip), b.on_front(b.inner),
               (0.0, b.faces[1])]
    if g.hub:
        r, length = g.hub[0] / 2, g.hub[1]
        profile[:1] = [(0.0, z0 - length), (r, z0 - length), (r, z0)]
    sk = p.sketch(p.right, "Blank sketch", _polygon(profile), _axial, ((0.0, z0 - 1), (0.0, b.height)))
    p.revolve("Blank", sk)
    p.sketch(p.right, "Pitch cone line", [Line((g.r, 0.0), (0.0, b.height))], _axial)
    if b.spiral:
        seed = _spiral_teeth(p, b)
        _check_lead(p.doc, g)
        p.around("Teeth", [seed], axis, g.z)
        _bevel_end(p, g)
        return
    touching = p.plane("Back cone plane", ("Line1@Pitch cone line", "EXTSKETCHSEGMENT"),
                       ("Point1@Pitch cone line", "EXTSKETCHPOINT"))
    space = p.sketch(touching, "Tooth space sketch", b.cut(), b.in_plane)
    apex = p.sketch(p.right, "Apex", [], _axial, points=((0.0, b.height),))
    p.around("Teeth", [p.loft_cut("Tooth space", space, apex)], axis, g.z)
    _bevel_end(p, g)


def _spiral_teeth(p: Part, b: Bevel) -> Any:
    """Loft through planes that touch the cones along the tooth."""
    profiles = []
    for i, (middle, pieces) in enumerate(b.sections(), 1):
        p.pointer(f"Pointer {i}", middle, (0.0, 0.0, b.height))
        plane = p.plane(f"Section plane {i}", (f"Line1@Pointer {i}", "EXTSKETCHSEGMENT"),
                        (f"Point1@Pointer {i}", "EXTSKETCHPOINT"))
        shapes: list[Any] = [Line(*q) if len(q) == 2 else Spline(tuple(q)) for q in pieces]  # type: ignore[arg-type]
        profiles.append(p.sketch(plane, f"Section {i}", shapes, lambda q: q))  # type: ignore[arg-type,return-value]
    return p.loft_cut("Tooth space", *profiles)


def _bevel_end(p: Part, g: Gear) -> None:
    if g.bore:
        p.cut("Bore", g.bore)
    p.reference("Pitch circle", g.r)


def build_gear(app: Any, g: Gear, props: dict[str, str], report: Callable[[str], None],
               doc: Any = None, quiet: Quiet | None = None) -> tuple[Any, float]:
    """Returns the open, unsaved document and its volume in mm3. `doc`: made again in this part."""
    p = Part(app, report, doc, quiet)
    {"rack": _rack_part, "bevel": _bevel_part, "carrier": _carrier_part}.get(g.shape, _round_part)(p, g)
    if g.spec.color:
        _paint(p.doc, g.spec.color)
    return _finish(p, props)


def _paint(doc: Any, color: str) -> None:
    red, green, blue = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    doc.MaterialPropertyValues = doubles([red, green, blue, 1.0, 1.0, 0.5, 0.4, 0.0, 0.0])


def build_key(app: Any, box: tuple[float, float, float, float, float], props: dict[str, str],
              report: Callable[[str], None], doc: Any = None, quiet: Quiet | None = None) -> tuple[Any, float]:
    """The key in the coordinates of its gear: width, bottom, top, start, length."""
    b, y0, y1, z, length = box
    p = Part(app, report, doc, quiet)
    base = p.plane("Key start", base=p.front, distance=z) if abs(z) > 1e-6 else p.front
    p.boss("Key", _polygon([(-b / 2, y0), (b / 2, y0), (b / 2, y1), (-b / 2, y1)]), length, plane=base)
    return _finish(p, props)


def build_loop(app: Any, q: Loop, props: dict[str, str], report: Callable[[str], None],
               doc: Any = None, quiet: Quiet | None = None) -> tuple[Any, float]:
    """Belt or chain as it lies around the wheels while they stand at 0, in the coordinates of the assembly."""
    p = Part(app, report, doc, quiet)
    if q.kind == "belt":
        outside, inside = belt_outline(q, has_teeth(q))
        base = p.plane("Belt plane", base=p.front, distance=q.z - q.width / 2)
        p.boss("Belt", [*outside, *inside], q.width, plane=base)
    else:
        # The same solid as all the layers one by one, in half the time: the pins run through, the plates are mirrored.
        def at(name: str, z: float) -> Any:
            return p.plane(name, base=p.front, distance=z) if abs(z) > 1e-6 else p.front

        layers = {layer.name: layer for layer in chain_layers(q)}
        shapes = {name: [s for o in layer.outlines for s in o] for name, layer in layers.items()}
        middle = at("Chain plane", q.z)
        p.boss("Rollers", shapes["Rollers"], 2 * layers["Rollers"].z1, plane=middle, end=MID_PLANE)
        p.boss("Pins", shapes["Back pins"], 2 * layers["Back pin ends"].z1, plane=middle, end=MID_PLANE)
        plates = [p.boss(name, shapes[name], layers[name].z1 - layers[name].z0,
                         plane=at(f"{name} plane", q.z + layers[name].z0))
                  for name in ("Back inner plates", "Back outer plates")]
        p.mirror("Front plates", middle, *plates)
    _paint(p.doc, LOOP_COLOR[q.kind])
    return _finish(p, props)


def build_loose(app: Any, q: Loop, k: int, props: dict[str, str], report: Callable[[str], None],
                doc: Any = None, quiet: Quiet | None = None) -> tuple[Any, float]:
    """Part k (0, 1) of LOOP_PARTS, around its own origin; only the body of a belt lies as in the assembly."""
    p = Part(app, report, doc, quiet)
    if q.kind == "belt" and k == 0:
        base = p.plane("Belt plane", base=p.front, distance=q.z - q.width / 2)
        p.boss("Belt", [s for o in belt_outline(q, False) for s in o], q.width, plane=base)
    elif q.kind == "belt":
        base = p.plane("Tooth plane", base=p.front, distance=-q.width / 2)
        p.boss("Tooth", loose_tooth(q), q.width, plane=base)
        for name, x in zip(LINKS, (-GRIP * q.pitch, GRIP * q.pitch), strict=True):
            p.axis(name, p.top, p.plane(f"{name} plane", base=p.right, distance=x))
    else:
        for n, layer in enumerate(loose_link(q, k == 1)):
            base = p.plane(f"Link plane {n + 1}", base=p.front, distance=layer.z0)
            p.boss(layer.name, [s for o in layer.outlines for s in o], layer.z1 - layer.z0, plane=base)
        for name, x in zip(LINKS, (-q.pitch / 2, q.pitch / 2), strict=True):
            p.axis(name, p.top, p.plane(f"{name} plane", base=p.right, distance=x))
    _paint(p.doc, LOOP_COLOR[q.kind])
    return _finish(p, props)


def _finish(p: Part, props: dict[str, str]) -> tuple[Any, float]:
    p.report("Check")
    _write(p.doc, props | {FEATURES: "|".join(p.made)})
    p.doc.ClearSelection2(True)
    if p.quiet:
        p.quiet.done(p.doc)
    p.doc.ShowNamedView2("", 7)  # isometric
    val(p.doc, "ViewZoomtofit2")
    return p.doc, p.volume()


def _write(doc: Any, props: dict[str, str]) -> None:
    mgr = doc.Extension.CustomPropertyManager("")
    for name, value in props.items():
        mgr.Add3(name, 30, value, 2)  # text, replace


def _read(doc: Any, name: str) -> str:
    try:
        return str(doc.GetCustomInfoValue("", name) or "")
    except Exception:  # noqa: BLE001 - no such property
        return ""


def _moved(s: Segment, to: Callable[[Point], Point]) -> Segment:
    """The segment in another coordinate system (turned, mirrored or shifted, not scaled)."""
    if isinstance(s, Line):
        return Line(to(s.a), to(s.b))
    if isinstance(s, Arc):
        c, (ax, ay) = to(s.c), to(s.a)
        (ux, uy), (vx, vy) = ((q[0] - c[0], q[1] - c[1]) for q in (to((s.c[0] + 1, s.c[1])), to((s.c[0], s.c[1] + 1))))
        a0 = math.atan2(ay - c[1], ax - c[0])
        return Arc(c, s.r, a0, a0 + (s.a1 - s.a0) * (1 if ux * vy - uy * vx > 0 else -1))
    return type(s)(tuple(to(q) for q in s.pts))


# --- assembly ------------------------------------------------------------------------------------

def _place(app: Any, component: Any, p: Placed) -> None:
    """Turns the part by its phase, then into its frame."""
    c, s = math.cos(p.phase), math.sin(p.phase)
    x, y, z = p.frame
    rows = [[c * x[i] + s * y[i] for i in range(3)], [c * y[i] - s * x[i] for i in range(3)], list(z)]
    data = [v for row in rows for v in row] + [v * MM for v in p.at] + [1, 0, 0, 0]
    maths = val(app, "GetMathUtility")
    maths._FlagAsMethod("CreateTransform")  # late binding takes it for a property
    component.Transform2 = maths.CreateTransform(doubles([float(v) for v in data]))


def _position(component: Any) -> list[float]:
    return [float(v) for v in val(component.Transform2, "ArrayData")]


def _mate(asm: Any, kind: int, a: Any, b: Any, distance: float = 0.0, flip: bool = False,
          ratio: tuple[float, float] = (1, 1), name: str = "") -> Any:
    asm.ClearSelection2(True)
    if not a.Select2(False, 1) or not b.Select2(True, 1):
        raise SolidWorksError("SOLIDWORKS could not select \"{name}\"", name=name)
    err = out_long()
    d = abs(distance) * MM
    m = asm.AddMate5(kind, CLOSEST, flip, d, d, d, ratio[0], ratio[1], 0, 0, 0, False, False, 0, err)
    if m is None:
        raise SolidWorksError("SOLIDWORKS could not make the feature \"{name}\"", name=name)
    asm.ClearSelection2(True)
    _name_mate(asm, name)
    return m


def _mates(asm: Any) -> list[Any]:
    out, f = [], val(asm, "FirstFeature")
    while f is not None:
        if val(f, "GetTypeName2") == "MateGroup":
            g = val(f, "GetFirstSubFeature")
            while g is not None:
                out.append(g)
                g = val(g, "GetNextSubFeature")
        f = val(f, "GetNextFeature")
    return out


def _name_mate(asm: Any, name: str) -> None:
    """The prefix tells an update which mates are ours."""
    mates = _mates(asm)
    if mates and name:
        with contextlib.suppress(Exception):
            mates[-1].Name = MATE + name


def _rack_mate(asm: Any, rack: Any, pinion: Any, travel: float, name: str) -> None:
    """`travel` in mm per turn."""
    import pythoncom

    data = asm.CreateMateData(RACK_PINION)
    put = data._oleobj_
    entities = put.GetIDsOfNames("EntitiesToMate")
    for which, entity in ((0, rack), (1, pinion)):  # swRackPinionMateEntityType_e
        put.Invoke(entities, 0, pythoncom.DISPATCH_PROPERTYPUT, 0, which, entity._oleobj_)
    data.DiameterType = 1  # rack travel per revolution
    data.DiameterVal = travel * MM
    _need(asm.CreateMate(data), name)
    _name_mate(asm, name)


def _component_planes(c: Any) -> list[Any]:
    found, f = [], val(c, "FirstFeature")
    while f is not None and len(found) < 3:
        if val(f, "GetTypeName2") == "RefPlane":
            found.append(f)
        f = val(f, "GetNextFeature")
    return found


def _components(asm: Any) -> dict[str, list[Any]]:
    """Top level components by lower-case path."""
    out: dict[str, list[Any]] = {}
    for c in asm.GetComponents(True) or ():
        out.setdefault(str(val(c, "GetPathName")).lower(), []).append(c)
    return out


def _sketch_of(doc: Any, plane: Any, name: str, segments: list[Segment]) -> Any:
    """Lines and arcs in a plane of an assembly that is parallel to its front plane."""
    doc.ClearSelection2(True)
    plane.Select2(False, 0)
    maker = val(doc, "SketchManager")
    maker.InsertSketch(True)
    maker.AddToDB = True
    try:
        for s in segments:
            (x0, y0), (x1, y1) = ((c * MM for c in q) for q in (s.a, s.b))
            if isinstance(s, Arc):
                made = maker.CreateArc(s.c[0] * MM, s.c[1] * MM, 0, x0, y0, 0, x1, y1, 0, 1)
            else:
                made = maker.CreateLine(x0, y0, 0, x1, y1, 0)
            _need(made, name)
    finally:
        maker.AddToDB = False
    maker.InsertSketch(True)
    f = _need(_newest(doc, "ProfileFeature"), name)
    f.Name = name
    return f


def _newest(doc: Any, kind: str) -> Any:
    """The last feature of this type; in an assembly the mates and components come after it."""
    found, f = None, val(doc, "FirstFeature")
    while f is not None:
        if val(f, "GetTypeName2") == kind:
            found = f
        f = val(f, "GetNextFeature")
    return found


def build_moving_loop(app: Any, q: Loop, paths: list[str], report: Callable[[str], None], phase: float,
                      doc: Any = None, quiet: Quiet | None = None) -> Any:
    """Assembly of a belt or chain whose teeth or links follow the first ones along a path (chain component
    pattern): move these and rebuild. In the coordinates of the whole assembly."""
    report("Assembly")
    asm = doc or _new(app, TEMPLATE_ASSEMBLY)
    app.ActivateDoc3(val(asm, "GetTitle"), False, 0, out_long())
    if quiet:
        quiet.add(asm)
    if doc is not None:
        _clear_loop(asm)
    front = _planes(asm)[0]
    asm.ClearSelection2(True)
    if abs(q.z) > 1e-6:
        front.Select2(False, 0)
        way = 8 + (256 if q.z < 0 else 0)
        _need(val(asm, "FeatureManager").InsertRefPlane(way, abs(q.z) * MM, 0, 0, 0, 0), "Path plane")
        front = _newest(asm, "RefPlane")
        front.Name = "Path plane"
    path, start = guide(q)
    line = [s for s in strip(path, start, start + path.length, 0.0) if math.dist(s.a, s.b) > 1e-6]
    sketch = _sketch_of(asm, front, "Path", line)
    seeds = [_need(asm.AddComponent5(p, 0, "", False, "", 0, 0, 0), Path(p).name) for p in paths]
    for c in seeds:
        c.Select4(False, nothing(), False)
        val(asm, "UnfixComponent")
    if q.kind == "belt":
        _place(app, seeds[0], Placed(0, (0.0, 0.0, 0.0), 0.0, 0.0))
    moving = seeds[-1:] if q.kind == "belt" else seeds
    _lead(app, q, moving, 0.0)
    for c in seeds:  # nobody drags them apart; the add-in moves them all the same
        c.Select4(False, nothing(), False)
        val(asm, "FixComponent")
    for c in moving:
        report("Pattern")
        _need(_follow_path(asm, q, sketch, c), "Pattern")
    n = len(asm.GetComponents(True) or ())
    if n != q.count + (1 if q.kind == "belt" else 0):
        raise SolidWorksError("SOLIDWORKS could not make the feature \"{name}\"", name="Pattern")
    if not move_loop(app, asm, q, moving, 0.0):
        raise SolidWorksError("SOLIDWORKS could not make the feature \"{name}\"", name="Pattern")
    sketch.Select2(False, 0)
    val(asm, "BlankSketch")
    asm.ClearSelection2(True)
    _write(asm, {MOTION: motion(q, phase)})
    if quiet:
        quiet.done(asm)
    asm.ShowNamedView2("", 7)
    val(asm, "ViewZoomtofit2")
    return asm


def _follow_path(asm: Any, q: Loop, sketch: Any, seed: Any) -> Any:
    """Every element runs along the path with two of its points, which also gives it its direction. (With one
    point and `AlignMethod` the pattern falls together after some rebuilds.)"""
    asm.ClearSelection2(True)
    chain = q.kind == "chain"
    selection = val(asm, "SelectionManager")
    mark = val(selection, "CreateSelectData")
    mark.Mark = 1
    done = [sketch.Select2(False, 2), seed.Select4(True, mark, False),
            *(_need(seed.FeatureByName(name), name).Select2(True, m)
              for name, m in zip(LINKS, (256, 512), strict=True)),
            _component_planes(seed)[0].Select2(True, 16384)]
    if not all(done):
        raise SolidWorksError("SOLIDWORKS could not select \"{name}\"", name="Pattern")
    before = _position(seed)
    manager = val(asm, "FeatureManager")
    data = manager.CreateDefinition(CHAIN_PATTERN)
    data.PitchMethod = 1  # two points on the path
    data.Options = 0  # without mates between the elements: these would take seconds
    data.FillPath = False
    data.InstanceCount = q.count // 2 if chain else q.count
    # from the second point to the first one of the next element
    data.Spacing = (q.pitch if chain else q.pitch - 2 * GRIP * q.pitch) * MM
    f = manager.CreateFeature(data)
    asm.ClearSelection2(True)
    if f and _position(seed)[8] * before[8] < 0:  # it was laid on its back
        data = val(f, "GetDefinition")
        data.AccessSelections(asm, nothing())
        data.Group1FlipPlane = not data.Group1FlipPlane
        if not f.ModifyDefinition(data, asm, nothing()) or _position(seed)[8] * before[8] < 0:
            return None
    return f


def _lead(app: Any, q: Loop, seeds: list[Any], turn: float, aside: float = 0.0) -> None:
    for c, ((x, y), way) in zip(seeds, leaders(q, turn, aside), strict=True):
        _place(app, c, Placed(0, (x, y, q.z), way, 0.0))


def move_loop(app: Any, asm: Any, q: Loop, seeds: list[Any], turn: float) -> bool:
    """Leads the belt or chain to where it is after wheel 1 has turned. VulcanGearAddin.cs does the same."""
    tooth = str(val(seeds[-1], "GetPathName")).lower()
    for aside in ASIDE:
        _lead(app, q, seeds, turn, aside)
        val(asm, "EditRebuild3")
        if q.kind == "chain":  # its links look the same the other way round
            return True
        teeth = (_position(c) for c in asm.GetComponents(True) or ()
                 if str(val(c, "GetPathName")).lower() == tooth)
        # counter-clockwise around a point in the middle
        if all((m[9] / MM - q.path.a / 2) * m[1] - m[10] / MM * m[0] > 0 for m in teeth):
            return True
    return False


def loop_leaders(asm: Any) -> list[Any]:
    """The components of such an assembly that the pattern follows: the first tooth, or both first links. The
    pattern numbers its own ones later."""
    first: dict[str, tuple[int, Any]] = {}
    for c in asm.GetComponents(True) or ():
        key = _read(val(c, "GetModelDoc2"), ID).partition("/")[2]
        n = int(str(val(c, "Name2")).rpartition("-")[2])
        if key not in first or n < first[key][0]:
            first[key] = n, c
    return [c for key, (_, c) in sorted(first.items()) if key != "loop1" or "chain" in _read(asm, MOTION)]


def _clear_loop(asm: Any) -> None:
    """Only what `build_moving_loop` has made."""
    asm.ClearSelection2(True)
    f, any_ = val(asm, "FirstFeature"), False
    while f is not None:
        if val(f, "GetTypeName2") == "LocalChainPattern":
            any_ = bool(f.Select2(True, 0)) or any_
        f = val(f, "GetNextFeature")
    if any_:
        asm.Extension.DeleteSelection2(0)
    asm.ClearSelection2(True)
    ident = _read(asm, ID).partition("/")[0]
    if [c.Select4(True, nothing(), False) for c in asm.GetComponents(True) or ()
            if ident and _read(val(c, "GetModelDoc2"), ID).startswith(f"{ident}/{LOOP}")]:
        asm.Extension.DeleteSelection2(0)
    for name in ("Path", "Path plane"):
        f = asm.FeatureByName(name)
        if f is not None:
            f.Select2(False, 0)
            asm.Extension.DeleteSelection2(0)


@dataclass(frozen=True)
class Spot:
    """One component to insert: which part file, and where."""

    part: str
    placed: Placed
    gear: int = -1  # place in Design.placed; a key belongs to `owner`
    owner: int = -1


def spots(d: Design, paths: dict[str, str]) -> list[Spot]:
    out = [Spot(str(p.part), p, i) for i, p in enumerate(d.placed)]
    out += [Spot(f"key{p.part}", p, owner=i) for i, p in enumerate(d.placed) if f"key{p.part}" in paths]
    return out + ([Spot(LOOP, Placed(0, (0.0, 0.0, 0.0), 0.0, 0.0))] if LOOP in paths else [])


def build_assembly(app: Any, d: Design, paths: dict[str, str], report: Callable[[str], None],
                   doc: Any = None, quiet: Quiet | None = None) -> tuple[Any, list[str]]:
    """The parts have to be open in SOLIDWORKS. Returns the open, unsaved assembly and warnings.
    `doc`: an assembly of an earlier build; its own mates and components of the user stay."""
    report("Assembly")
    asm = doc or _new(app, TEMPLATE_ASSEMBLY)
    title = val(asm, "GetTitle")
    app.ActivateDoc3(title, False, 0, out_long())
    if quiet:
        quiet.add(asm)
    front, top, right = _planes(asm)
    if doc is not None:
        asm.ClearSelection2(True)
        if [m.Select2(True, 0) for m in _mates(asm) if str(m.Name).startswith(MATE)]:
            asm.Extension.DeleteSelection2(0)
    there = _components(asm)
    wanted = spots(d, paths)
    parts = []
    for s in wanted:
        path = paths[s.part]
        old = there.get(path.lower())
        parts.append(old.pop(0) if old else _need(asm.AddComponent5(path, 0, "", False, "", 0, 0, 0), Path(path).name))
    ours = {p.lower() for p in paths.values()}
    asm.ClearSelection2(True)
    if [c.Select4(True, nothing(), False) for path, rest in there.items() if path in ours for c in rest]:
        asm.Extension.DeleteSelection2(0)  # fewer planets than before
    for c, s in zip(parts, wanted, strict=True):
        c.Select4(False, nothing(), False)
        val(asm, "UnfixComponent")
        _place(app, c, s.placed)
    val(asm, "EditRebuild3")
    want = [_position(c) for c in parts]

    report("Mates")
    warnings: list[str] = []

    def at_distance(a: Any, b: Any, distance: float, name: str, moved: int) -> None:
        """Coincident or distance mate that leaves component `moved` where it is."""
        if abs(distance) < 1e-6:
            _mate(asm, COINCIDENT, a, b, name=name)
            return
        for flip in (False, True):
            _mate(asm, DISTANCE, a, b, distance, flip, name=name)
            now = _position(parts[moved])
            if math.dist(now[9:12], want[moved][9:12]) < 1e-6:
                return
            _mates(asm)[-1].Select2(False, 0)  # it went to the other side: remove and flip
            asm.Extension.DeleteSelection2(0)
            _place(app, parts[moved], wanted[moved].placed)
        warnings.append(f"Mate \"{name}\" could not be placed")

    walls = ((right, 0), (top, 1), (front, 2))  # plane and the coordinate it stands on
    axes: dict[int, Any] = {}
    racks = {m.b for m in d.meshes if m.kind == "rack"}
    for k, (c, s) in enumerate(zip(parts, wanted, strict=True)):
        own = _component_planes(c)
        if s.part == LOOP:  # lies still
            for name, a, b in zip(("front", "top", "right"), own, (front, top, right), strict=True):
                _mate(asm, COINCIDENT, a, b, name=f"{d.loop.kind.capitalize() if d.loop else ''} {name}")
            continue
        if s.owner >= 0:  # a key sits in the coordinates of its gear
            for name, a, b in zip(("front", "top", "right"), own, _component_planes(parts[s.owner]), strict=True):
                _mate(asm, COINCIDENT, a, b, name=f"Key {s.owner + 1} {name}")
            continue
        axes[k] = _need(c.FeatureByName(AXIS), AXIS)
        label = f"Gear {k + 1}"
        at = s.placed.at
        if k in racks:
            at_distance(own[0], front, at[2], f"{label} front", k)
            at_distance(own[1], top, at[1], f"{label} distance", k)
            continue
        if isinstance(d.gears[s.placed.part - 1], Carrier):  # its pins hold the planets: it cannot turn alone
            for name, a, b in zip(("top", "right"), own[1:], (top, right), strict=True):
                _mate(asm, COINCIDENT, a, b, name=f"Carrier {name}")
            at_distance(own[0], front, at[2], "Carrier front", k)
            del axes[k]
            continue
        along = max(range(3), key=lambda i: abs(s.placed.frame[2][i]))
        for wall, i in walls:
            if i != along:
                at_distance(axes[k], wall, at[i], f"{label} axis {'xyz'[i]}", k)
        at_distance(own[0], next(w for w, i in walls if i == along), at[along], f"{label} front", k)

    # a closed loop of gears needs one gear mate less than it has meshes
    group = {k: k for k in axes}

    def leader(k: int) -> int:
        while group[k] != k:
            k = group[k]
        return k

    pairs: list[tuple[str, int, int, tuple[float, float]]] = []
    for k, node in enumerate(d.project.train if d.project.kind == "train" else ()):
        if node.link == "shaft":
            pairs.append((f"Shaft {node.to}-{k + 1}", node.to - 1, k, (1, 1)))
            group[leader(k)] = leader(node.to - 1)
    for m in d.meshes:
        if m.kind in ("belt", "chain", "spline"):
            pairs.append((f"{m.kind.capitalize()} 1-2", m.a, m.b,
                          (1, 1) if m.kind == "spline" else (d.gear(m.a).z, d.gear(m.b).z)))
            group[leader(m.b)] = leader(m.a)
            continue
        if leader(m.a) == leader(m.b):
            continue
        group[leader(m.b)] = leader(m.a)
        name = f"Mesh {m.a + 1}-{m.b + 1}"
        if m.kind == "rack":
            _rack_mate(asm, axes[m.b], axes[m.a], m.values["travel"], name)
        else:
            pairs.append((name, m.a, m.b, (d.gear(m.a).z, d.gear(m.b).z)))
    turns = {k: d.placed[k].spin - max((q.orbit for q in d.placed), key=abs) for k in axes}  # seen from the carrier
    flips = {name: turns[a] * turns[b] > 0 for name, a, b, _ in pairs}
    for name, a, b, ratio in pairs:
        _mate(asm, GEAR, axes[a], axes[b], flip=flips[name], ratio=ratio, name=name)
    val(asm, "EditRebuild3")
    # which way `flip` means depends on more than the axes, so the gears are turned a little to see it
    for attempt in range(2):
        wrong = set()
        for first in {leader(a) for _, a, _, _ in pairs}:
            mine = [k for k in axes if leader(k) == first]
            seen = _try_turn(asm, parts, max(mine, key=lambda k: abs(turns[k])))
            wrong |= {name for name, a, b, _ in pairs if leader(a) == first and a in seen and b in seen
                      and seen[a] * seen[b] * turns[a] * turns[b] < 0}
        if not wrong:
            break
        if attempt:
            warnings.append("Some gear mates turn the wrong way")
            break
        ours_now = {str(m.Name): m for m in _mates(asm)}
        for name, a, b, ratio in pairs:
            if name in wrong and MATE + name in ours_now:
                asm.ClearSelection2(True)
                ours_now[MATE + name].Select2(False, 0)
                asm.Extension.DeleteSelection2(0)
                _mate(asm, GEAR, axes[a], axes[b], flip=not flips[name], ratio=ratio, name=name)
        val(asm, "EditRebuild3")
    val(asm, "EditRebuild3")
    for c, w in zip(parts, want, strict=True):
        now = _position(c)
        if max(abs(a - b) for a, b in zip(now[:12], w[:12], strict=True)) > 1e-5:
            warnings.append("The mates moved the gears out of mesh")
            break
    if quiet:
        quiet.done(asm)
    asm.ShowNamedView2("", 7)
    val(asm, "ViewZoomtofit2")
    app.ActivateDoc3(title, False, 0, out_long())
    return asm, warnings


def _try_turn(asm: Any, parts: list[Any], k: int) -> dict[int, float]:
    """Turns gear k by a few degrees and back. Place -> turn about the own axis; empty when it is held."""
    before = [_position(c) for c in parts]
    x, axis = before[k][0:3], before[k][6:9]
    across = [i for i in range(3) if abs(axis[i]) < 0.01]
    if not across:
        return {}
    i = min(across, key=lambda i: abs(x[i]))  # far from 0 and 180 degrees, where an angle mate may jump
    wall = _planes(asm)[{0: 2, 1: 1, 2: 0}[i]]
    angle = math.acos(max(-1.0, min(1.0, x[i])))
    asm.ClearSelection2(True)
    if not _component_planes(parts[k])[2].Select2(False, 1) or not wall.Select2(True, 1):
        return {}
    if asm.AddMate5(ANGLE, CLOSEST, False, 0, 0, 0, 1, 1, angle, angle, angle, False, False, 0, out_long()) is None:
        return {}
    mate = _mates(asm)[-1]
    try:
        size = mate.Parameter("D1")
        size.SystemValue = angle + math.radians(4)
        val(asm, "EditRebuild3")
        after = [_position(c) for c in parts]
        size.SystemValue = angle
        val(asm, "EditRebuild3")
    finally:
        asm.ClearSelection2(True)
        mate.Select2(False, 0)
        asm.Extension.DeleteSelection2(0)
    turns = {}
    for n, (p, q) in enumerate(zip(before, after, strict=True)):
        turn = math.atan2(sum(a * b for a, b in zip(q[0:3], p[3:6], strict=True)),
                          sum(a * b for a, b in zip(q[0:3], p[0:3], strict=True)))
        if abs(turn) > 1e-5:
            turns[n] = turn
    return turns


# --- the whole job -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Order:
    folder: str  # "" leaves the parts unsaved; an assembly needs saved parts
    gears: tuple[int, ...] = ()  # empty: all
    assembly: bool = True
    keys: bool = True
    loop: bool = True  # belt or chain, together with both wheels
    moving: bool = False  # ... of single teeth or links that can follow the wheels, else one rigid part
    update: bool = False  # write into the files of the last build (Project.links)
    step: bool = False


def _base(p: Project) -> str:
    return re.sub(r'[\\/:*?"<>|@\x00-\x1f]+', "-", p.name).strip(" .") or "Gear"


def part_names(p: Project, d: Design) -> dict[str, str]:
    """Part key -> file name without extension; the last one is the assembly."""
    words = {"external": "Gear", "internal": "Ring gear", "rack": "Rack", "bevel": "Bevel gear", "pulley": "Pulley",
             "sprocket": "Sprocket"}
    if p.kind == "planetary":
        names = {"1": "Sun", "2": "Planet", "3": "Ring gear"} | ({"4": "Carrier"} if p.carrier else {})
    elif p.kind == "spline":
        names = {"1": "Spline shaft", "2": "Spline hub"}
    else:
        names = {str(g.index): f"{'Worm' if g.worm else words[g.shape]} {g.index}" for g in d.gears}
    names |= {f"key{g.index}": f"Key {g.index}" for g in d.gears if key_solid(g)}
    if d.loop:
        names |= {LOOP: d.loop.kind.capitalize()} | dict(LOOP_PARTS[d.loop.kind])
    return {k: f"{_base(p)} - {v}" for k, v in names.items()} | {ASSEMBLY: f"{_base(p)} - Assembly"}


def free_names(folder: Path, names: dict[str, str], taken: set[str]) -> dict[str, str]:
    """The same names, with " (2)", " (3)"... when one of them exists: nothing is overwritten.
    `taken`: lower-case names of the documents open in SOLIDWORKS (it allows each only once)."""
    for n in range(1, 1000):
        tail = f" ({n})" if n > 1 else ""
        files = [folder / f"{name}{tail}{ext}" for name in names.values() for ext in (".SLDPRT", ".SLDASM", ".STEP")]
        if not any(f.exists() or f.name.lower() in taken for f in files):
            return {k: name + tail for k, name in names.items()}
    raise SolidWorksError("Too many files with this name in {folder}", folder=str(folder))


def _save(doc: Any, path: Path, copy: bool = False) -> None:
    errors, warnings = out_long(), out_long()
    how = 1 + (2 if copy else 0)  # silent, copy
    if not doc.Extension.SaveAs(str(path), 0, how, nothing(), errors, warnings) or not path.is_file():
        raise SolidWorksError("SOLIDWORKS could not save {path} (error {code})", path=str(path), code=errors.value)


def _resave(doc: Any, path: Path) -> None:
    errors, warnings = out_long(), out_long()
    if not doc.Save3(1, errors, warnings):
        raise SolidWorksError("SOLIDWORKS could not save {path} (error {code})", path=str(path), code=errors.value)


def properties(g: Gear, p: Project) -> dict[str, str]:
    if isinstance(g, (Pulley, Sprocket, Carrier)):
        out = {"Gear type": g.shape.capitalize(), "Gear material": material(g.spec).name}
        if isinstance(g, Carrier):
            return out | {"Pins": str(g.z), "Pin circle": f"{2 * g.r:.4f}"}
        size = p.belt if isinstance(g, Pulley) else p.chain
        return out | {"Belt" if isinstance(g, Pulley) else "Chain": size.upper(), "Teeth": str(g.z),
                      "Pitch": f"{g.pitch:g}", "Pitch diameter": f"{2 * g.r:.4f}", "Tip diameter": f"{2 * g.ra:.4f}",
                      "Root diameter": f"{2 * g.rf:.4f}"}
    kind = {"external": "External", "internal": "Internal", "rack": "Rack", "bevel": "Straight bevel"}[g.shape]
    if g.worm or p.kind == "spline":
        kind = "Worm" if g.worm else "Spline DIN 5480"
    elif g.bevel and g.beta:
        kind = "Spiral bevel"
    out = {
        "Gear type": kind, "Teeth": str(g.z), "Normal module": f"{g.mn:.6g}",
        "Pressure angle": f"{p.pressure_angle:g} deg", "Helix angle": f"{math.degrees(g.beta):.6g} deg",
        "Profile shift x": f"{g.x:.4f}", "Backlash": f"{p.backlash:g}",
        "Gear material": material(g.spec).name,
    }  # fmt: skip
    if p.kind != "spline":
        out["Accuracy ISO 1328-1"] = str(p.quality)
    if hand := hand_of(g):
        out["Hand"] = ("Herringbone, " if g.herringbone else "") + hand.capitalize()
    if g.shape != "rack":
        out |= {"Pitch diameter": f"{2 * g.r:.4f}", "Tip diameter": f"{2 * g.ra:.4f}",
                "Root diameter": f"{2 * g.rf:.4f}"}
    return out


def loop_properties(q: Loop) -> dict[str, str]:
    belt = q.kind == "belt"
    return {"Gear type": q.kind.capitalize(), "Belt" if belt else "Chain": q.size.upper(), "Pitch": f"{q.pitch:g}",
            "Teeth" if belt else "Links": str(q.count), "Length": f"{q.count * q.pitch:.6g}", "Width": f"{q.width:g}"}


def _open(app: Any, path: str, kind: int, ident: str) -> Any:
    """A file of an earlier build; its mark has to be the one of this project."""
    if not Path(path).is_file():
        raise SolidWorksError("The file {path} no longer exists: build new files", path=path)
    doc = next((x for x in val(app, "GetDocuments") or () if str(val(x, "GetPathName")).lower() == path.lower()), None)
    if doc is None:
        doc = app.OpenDoc6(path, kind, 1, "", out_long(), out_long())
    if doc is None:
        raise SolidWorksError("SOLIDWORKS could not open {path}", path=path)
    if val(doc, "GetSaveFlag"):
        raise SolidWorksError("{path} has changes that are not saved: save or close it first", path=path)
    if _read(doc, ID) != ident:
        raise SolidWorksError("{path} was not made from this project: build new files", path=path)
    return doc


def stored(p: Project) -> str:
    """The project as every part and the assembly carry it."""
    return p.model_copy(update={"links": Links()}).model_dump_json()


def read_project(app: Any) -> Project:
    """The project in the document that is open in front, or in the selected component."""
    doc = val(app, "ActiveDoc")
    if doc is None:
        raise SolidWorksError("No document is open in SOLIDWORKS")
    component = None
    if val(doc, "GetType") == ASM:
        with contextlib.suppress(Exception):  # nothing selected
            component = val(doc, "SelectionManager").GetSelectedObjectsComponent4(1, -1)
        inside = val(component, "GetModelDoc2") if component is not None else None
        if inside is not None and _read(inside, PROJECT):
            doc = inside
    text = _read(doc, PROJECT)
    title = str(val(doc, "GetTitle"))
    if not text:
        raise SolidWorksError(
            "{name} contains no Vulcan Gear project (parts built before version 0.6: update them once)", name=title)
    try:
        p = Project.model_validate_json(text)
    except ValueError as e:
        raise SolidWorksError("The project in {name} cannot be read", name=title) from e
    # the files of this build that can be reached from here, so that they can be updated
    found: dict[str, str] = {}
    is_asm = val(doc, "GetType") == ASM
    models = [val(c, "GetModelDoc2") for c in doc.GetComponents(True) or ()] if is_asm else [doc]
    for m in [*models, *_inside(models)]:
        owner, _, key = _read(m, ID).partition("/") if m is not None else ("", "", "")
        if owner == p.id and key and val(m, "GetPathName"):
            found[key] = str(val(m, "GetPathName"))
    path = str(val(doc, "GetPathName") or "")
    if found:
        p.links = Links(folder=str(Path(next(iter(found.values()))).parent), parts=found,
                        assembly=path if is_asm and _read(doc, ID) == p.id else "")
    return p


def _inside(models: list[Any]) -> list[Any]:
    """The parts of a belt or chain that is an assembly itself."""
    return [val(c, "GetModelDoc2") for m in models if m is not None and val(m, "GetType") == ASM and _read(m, MOTION)
            for c in m.GetComponents(True) or ()]


def _keep_old(path: Path) -> None:
    """A copy of the file as it was, next to it."""
    folder = path.parent / "Vulcan Gear old versions"
    folder.mkdir(exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H%M%S", time.localtime(path.stat().st_mtime))
    shutil.copy2(path, folder / f"{path.stem} {stamp}{path.suffix}")


def _clear(doc: Any, path: str) -> None:
    """Removes the features of the last build. A part with features of somebody else is left alone."""
    app_made = set(_read(doc, FEATURES).split("|"))
    ours, other, seen, f = [], [], 0, val(doc, "FirstFeature")
    while f is not None:
        kind, name = str(val(f, "GetTypeName2")), str(f.Name)
        if kind == "RefPlane" and seen < 3:
            seen += 1
        elif seen == 3 and kind != "OriginProfileFeature":
            (ours if name in app_made else other).append((name, f))
        f = val(f, "GetNextFeature")
    if other:
        raise SolidWorksError(
            "{path} has features that you added ({names}): updating would destroy them, build new files",
            path=Path(path).name, names=", ".join(n for n, _ in other[:4]))
    doc.ClearSelection2(True)
    for name, f in ours:
        if name != AXIS:  # mates to the axis and the planes of the part stay alive
            f.Select2(True, 0)
    doc.Extension.DeleteSelection2(1)  # with the sketches they absorbed


def run(p: Project, order: Order, report: Report = lambda text, values: None) -> Result:
    """`report(text, vars)` is called before every step and may raise Cancelled."""
    d, fine = design(p), design(p, 8)
    if any(i.to_dict()["level"] == "error" for i in d.issues):
        raise SolidWorksError("The design has errors: correct them first")
    links = p.links
    wanted = [g for g in d.gears if not order.gears or g.index in order.gears]
    assembly = order.assembly and len(d.placed) + len([g for g in d.gears if key_solid(g)]) > 1
    if order.update:
        if not links.parts:
            raise SolidWorksError("Nothing was built from this project yet")
        assembly = bool(links.assembly)
        wanted = [g for g in d.gears if assembly or str(g.index) in links.parts]
        folder = Path(next(iter(links.parts.values()))).parent
    else:
        assembly = assembly and len(wanted) == len(d.gears)
        folder = Path(order.folder) if order.folder else None
        if (assembly or order.step) and folder is None:
            raise SolidWorksError("Choose a folder: the parts of an assembly have to be saved")
        if folder and not folder.is_dir():
            raise SolidWorksError("The folder {folder} does not exist", folder=str(folder))
    out = Result(folder=str(folder or ""))
    text = stored(p)
    report("Connecting to SOLIDWORKS…", {})
    with session(report=lambda: report("Starting SOLIDWORKS…", {})) as app, Quiet(app) as quiet:
        addin.attach(app)
        names = part_names(p, d)
        if folder:
            taken = {str(val(x, "GetTitle")).lower() for x in val(app, "GetDocuments") or ()}
            fresh = free_names(folder, names, taken)
            names = names if order.update and not any(
                (folder / f"{n}.SLDPRT").exists() for k, n in names.items() if k not in links.parts) else fresh
        paths: dict[str, str] = {}
        old = {k: _open(app, path, ASM if path.lower().endswith(".sldasm") else PART, f"{p.id}/{k}")
               for k, path in links.parts.items()
               if order.update and k in names}
        old_asm = _open(app, links.assembly, ASM, p.id) if order.update and assembly else None

        def finish(key: str, doc: Any, volume: float, expected: float, step: Callable[[str], None]) -> None:
            built = Built(str(val(doc, "GetTitle")), "", volume, expected, key)
            if abs(built.deviation) > VOLUME_TOLERANCE:
                if key == LOOP:
                    raise SolidWorksError("The volume in SOLIDWORKS differs by {percent} % from the calculated one",
                                          percent=round(built.deviation * 100, 2))
                raise SolidWorksError(
                    "Gear {n}: the volume in SOLIDWORKS differs by {percent} % from the calculated one",
                    n=key, percent=round(built.deviation * 100, 2))
            _write(doc, {ID: f"{p.id}/{key}", PROJECT: text})
            if folder:
                step("Save")
                ext = "SLDASM" if val(doc, "GetType") == ASM else "SLDPRT"
                path = Path(links.parts[key]) if key in old else folder / f"{names[key]}.{ext}"
                if key in old:
                    _resave(doc, path)
                else:
                    _save(doc, path)
                if order.step:
                    _save(doc, path.with_suffix(".STEP"), copy=True)
                built.title, built.path = path.name, str(path)
                paths[key] = str(path)
            out.parts.append(built)

        def existing(key: str) -> Any:
            if key not in old:
                return None
            app.ActivateDoc3(val(old[key], "GetTitle"), False, 0, out_long())
            _keep_old(Path(links.parts[key]))
            if val(old[key], "GetType") == PART:
                _clear(old[key], links.parts[key])
            return old[key]

        for g in wanted:
            def step(name: str, g: Gear = g) -> None:
                report("Gear {n}: {step}", {"n": g.index, "step": name})

            key = str(g.index)
            q = system_of(d, g)
            doc, volume = build_gear(app, g, properties(g, q), step, existing(key), quiet)
            finish(key, doc, volume, fine.gears[g.index - 1].volume(), step)
            box = key_solid(g) if order.keys else None
            if box:
                key = f"key{g.index}"
                size = {"Key": f"{box[0]:g} x {box[2] - box[1]:g} x {box[4]:g} DIN 6885 B"}
                doc, volume = build_key(app, box, size, step, existing(key), quiet)
                finish(key, doc, volume, box[0] * (box[2] - box[1]) * box[4], step)
        q = d.loop
        if q and (LOOP in old or order.loop and not order.update and len(wanted) == len(d.gears)):
            def loop_step(name: str) -> None:
                report("{part}: {step}", {"part": q.kind.capitalize(), "step": name})

            loose = order.moving and assembly
            if LOOP in old:
                loose = val(old[LOOP], "GetType") == ASM
            if q.kind == "chain" and q.count % 2:
                out.warnings.append("A chain with an odd number of links needs a cranked link: it was not built")
            elif loose and LOOP in old and not can_move(q):
                out.warnings.append("The belt or chain has become too long to move: build new files")
            elif loose and can_move(q):
                pieces = zip(LOOP_PARTS[q.kind], loose_volumes(q), strict=True)
                counts = (1, q.count) if q.kind == "belt" else (q.count // 2, q.count // 2)
                total = 0.0
                for k, ((key, title), expected) in enumerate(pieces):
                    doc, volume = build_loose(app, q, k, {"Gear type": title}, loop_step, existing(key), quiet)
                    finish(key, doc, volume, expected, loop_step)
                    total += volume * counts[k]
                there = [paths[key] for key, _ in LOOP_PARTS[q.kind]]
                doc = build_moving_loop(app, q, there, loop_step, d.placed[0].phase, existing(LOOP), quiet)
                _write(doc, loop_properties(q))
                finish(LOOP, doc, total, total, loop_step)
            else:
                doc, volume = build_loop(app, q, loop_properties(q), loop_step, existing(LOOP), quiet)
                finish(LOOP, doc, volume, loop_volume(q), loop_step)
        if assembly and folder:
            if old_asm is not None:
                _keep_old(Path(links.assembly))
            asm, more = build_assembly(app, d, paths, lambda name: report(name, {}), old_asm, quiet)
            out.warnings += more
            path = Path(links.assembly) if old_asm is not None else folder / f"{names[ASSEMBLY]}.SLDASM"
            report("Save", {})
            _write(asm, {ID: p.id, PROJECT: text})
            if old_asm is not None:
                _resave(asm, path)
            else:
                _save(asm, path)
            if order.step:
                _save(asm, path.with_suffix(".STEP"), copy=True)
            out.assembly = str(path)
    return out


# How SOLIDWORKS writes DXF/DWG (swUserPreferenceIntegerValue_e, ...Toggle_e). Its own defaults give letters
# without Vietnamese marks and, on an imported drawing, everything 100 times too big.
_DWG_NUMBERS = {0: 6, 1: 1, 135: 0, 136: 0, 253: 0}  # R2010, TrueType, line styles, no scaling, active sheet only
_DWG_SWITCHES = {8: False, 456: False, 484: False}  # no layer mapping, not to paper space


def dxf_to_dwg(source: Path, target: Path) -> None:
    """SOLIDWORKS reads the DXF drawing and writes it as DWG. Its export options are put back afterwards.

    The drawing has a second sheet from the user's template; the imported one is the active one.
    The source must not have dimension objects: they come out with a wrong length factor.
    """
    with session() as app:
        numbers = {k: app.GetUserPreferenceIntegerValue(k) for k in _DWG_NUMBERS}
        switches = {k: bool(app.GetUserPreferenceToggle(k)) for k in _DWG_SWITCHES}
        doc = None
        try:
            data = app.GetImportFileData(str(source))
            doc = app.LoadFile4(str(source), "", data, out_long())
            if doc is None:
                raise SolidWorksError("SOLIDWORKS could not open {path}", path=str(source))
            for k, n in _DWG_NUMBERS.items():
                app.SetUserPreferenceIntegerValue(k, n)
            for k, on in _DWG_SWITCHES.items():
                app.SetUserPreferenceToggle(k, on)
            _save(doc, target)
        finally:
            for k, n in numbers.items():
                app.SetUserPreferenceIntegerValue(k, n)
            for k, on in switches.items():
                app.SetUserPreferenceToggle(k, on)
            if doc is not None:
                app.CloseDoc(val(doc, "GetTitle"))
