"""Planetary sets, trains, worm and bevel gears: do the placed bodies really mesh? Checked by asking
for many points whether they lie in both gears, and by the closed chain of speeds."""

import math

import numpy as np
import pytest
from shapely import contains_xy, prepare
from shapely.geometry import Point, Polygon

from vulcan_gear.design import design, to_dict
from vulcan_gear.gear import over_pins
from vulcan_gear.model import GearSpec, Project, TrainGear
from vulcan_gear.tooth import GearError

G, T = GearSpec, TrainGear


class Body:
    """A placed gear that can say whether points are inside."""

    def __init__(self, g, placed):
        self.g, self.p = g, placed
        if g.bevel:
            self.section = Polygon([q[:2] for q in g.bevel.loop(4)])
        elif g.shape == "internal":
            self.section = Point(0, 0).buffer(g.rim_radius, 200).difference(Polygon(g.teeth_loop()))
        else:
            self.section = Polygon(g.teeth_loop())
        prepare(self.section)

    def inside(self, pts, turn=0.0, extra=0.0):
        p, g = self.p, self.g
        at = np.array(p.at)
        c, s = math.cos(p.orbit * turn), math.sin(p.orbit * turn)
        orbit = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        q = (pts - orbit @ at) @ np.array(p.frame).T  # into the axes of the part
        x, y, h = q.T
        if g.bevel:
            b = g.bevel
            r = np.hypot(x, y)
            k = (b.height - b.back) / (math.tan(b.delta) * r - (h - b.height))  # along the ray to the back cone
            ok = (k >= 1) & (k <= 1 / b.k)
            x, y, angle = k * x, k * y, 0.0
        else:
            ok = (h >= 0) & (h <= g.spec.width)
            angle = np.array([g.turned(v) for v in h]) if g.herringbone else g.twist * h
        a = -(p.phase + p.spin * turn + extra + angle)
        return ok & contains_xy(self.section, x * np.cos(a) - y * np.sin(a), x * np.sin(a) + y * np.cos(a))


def overlap(d, m, turn, half, extra=0.0, n=60_000):
    """Share of points around the pitch point that lie in both gears of a mesh."""
    a, b = d.placed[m.a], d.placed[m.b]
    one, two = Body(d.gear(m.a), a), Body(d.gear(m.b), b)
    if m.kind == "bevel":
        g = one.g.bevel
        mid = np.array([g.r * (1 + g.k) / 2, 0, g.height * (1 - g.k) / 2])
    else:
        c, s = math.cos(a.orbit * turn), math.sin(a.orbit * turn)
        turned = [np.array([c * q.at[0] - s * q.at[1], s * q.at[0] + c * q.at[1], q.at[2]]) for q in (a, b)]
        if m.kind == "worm":
            mid = np.array([two.g.r, 0, two.g.spec.width / 2])
        else:
            way = turned[1] - turned[0]
            way[2] = 0
            way /= np.linalg.norm(way) * (-1 if m.kind == "internal" else 1)
            mid = turned[0] + way * one.g.r
            mid[2] = max(a.at[2], b.at[2]) + min(one.g.spec.width, two.g.spec.width) / 2
    rng = np.random.default_rng(1)
    pts = mid + rng.uniform(-1, 1, (n, 3)) * np.array(half)
    return np.count_nonzero(one.inside(pts, turn) & two.inside(pts, turn, extra)) / n


CASES = {
    "planetary": Project(kind="planetary", gear1=G(teeth=18, bore=5), gear2=G(teeth=18, shift=0.1, width=8),
                         helix_angle=15),
    "sun fixed": Project(kind="planetary", gear1=G(teeth=16, bore=4), gear2=G(teeth=20), planets=4, fixed="sun"),
    "carrier fixed": Project(kind="planetary", gear1=G(teeth=20, bore=4), gear2=G(teeth=17, shift=0.4), fixed="carrier",
                             planets=5, ring_teeth=55),
    "train": Project(kind="train", helix_angle=10, train=[
        T(teeth=16, width=30, link="free"), T(teeth=30, to=1, angle=35, z=-10),
        T(teeth=17, link="shaft", to=2, z=-12, module=1.5, helix_angle=0, angle=7),
        T(teeth=33, to=3, angle=-50), T(teeth=70, shape="internal", to=1, angle=200, shift=0.2, z=10)]),
    "herringbone": Project(helix_angle=25, herringbone=True, gear1=G(teeth=17, width=12), gear2=G(teeth=31)),
    "worm": Project(kind="worm", module=1, gear1=G(teeth=1, width=20, bore=3), gear2=G(teeth=30, width=8)),
    "worm 3": Project(kind="worm", module=2, hand="left", worm_diameter=18, gear1=G(teeth=3, width=40, bore=4),
                      gear2=G(teeth=41, width=12, shift=0.2)),
    "bevel": Project(kind="bevel", module=2, gear1=G(teeth=17, width=8, shift=0.2), gear2=G(teeth=34)),
    "miter": Project(kind="bevel", gear1=G(teeth=24, width=5), gear2=G(teeth=24)),
}  # fmt: skip


@pytest.mark.parametrize("name", CASES)
def test_the_teeth_stay_in_mesh_while_they_turn(name):
    d = design(CASES[name], 4)
    assert not [i for i in d.issues if i.to_dict()["level"] == "error"]
    assert {q for m in d.meshes for q in (m.a, m.b)} == set(range(len(d.placed)))
    seen = set()
    for m in d.meshes:
        kind = (d.placed[m.a].part, d.placed[m.b].part)
        if kind in seen and kind != (2, 3):
            continue
        seen.add(kind)
        mn = m.system.module
        deep = min(d.gear(m.a).spec.width, d.gear(m.b).spec.width) / 2
        half = (1.2 * mn, 1.6 * mn, 1.6 * mn) if m.kind in ("worm", "bevel") else (1.6 * mn, 1.6 * mn, deep)
        for t in (0.0, 0.13, 0.31, 1.7):
            assert overlap(d, m, t, half) < 2e-4, (kind, t)
        nudge = 0.06 * mn / d.gear(m.b).r  # without backlash a small turn makes them collide, both ways
        for way in (nudge, -nudge):
            assert overlap(d, m, 0.13, half, way) > 4e-4, (kind, way)


def test_planetary_ratios():
    kw = {"kind": "planetary", "gear1": G(teeth=18, bore=5), "gear2": G(teeth=18, bore=5)}  # ring 54
    assert design(Project(**kw)).summary["total"] == pytest.approx(4)  # 1 + 54/18
    assert design(Project(**kw, fixed="carrier")).summary["total"] == pytest.approx(-3)
    assert design(Project(**kw, fixed="sun")).summary["total"] == pytest.approx(1 + 18 / 54)
    d = design(Project(**kw | {"gear1": G(teeth=17, bore=5)}, planets=4))
    assert "uneven" in [i.code for i in d.issues]
    assert "overlap" in [i.code for i in design(Project(**kw, planets=8)).issues]


def test_closed_loops_are_found():
    a = design(Project(gear1=G(teeth=20), gear2=G(teeth=20))).pair["a"]
    three = [T(teeth=20, link="free"), T(teeth=20, to=1, angle=0), T(teeth=20, to=1, angle=60)]
    codes = [i.code for i in design(Project(kind="train", train=three)).issues]
    assert a == pytest.approx(20) and codes.count("locked") + codes.count("phase") == 1
    # an idler between two gears that already mesh with it: the loop of four runs
    four = [T(teeth=20, link="free"), T(teeth=20, to=1, angle=0), T(teeth=20, to=1, angle=90),
            T(teeth=20, to=2, angle=90)]
    d = design(Project(kind="train", train=four))
    assert len(d.meshes) == 4 and not d.issues
    four[3] = T(teeth=20, to=2, angle=97)
    assert "overlap" in [i.code for i in design(Project(kind="train", train=four)).issues]
    with pytest.raises(GearError, match="above it"):
        design(Project(kind="train", train=[T(link="free"), T(to=3), T(to=1)]))


@pytest.mark.parametrize("z,ring,x", [(20, False, 0), (21, False, 0.3), (40, True, 0), (41, True, 0.2)])
def test_measurement_over_pins(z, ring, x):
    """The pin at the calculated place touches the flanks of the outline."""
    p = Project(kind="internal" if ring else "single", gear1=G(teeth=z if not ring else 12, shift=0 if ring else x),
                gear2=G(teeth=z, shift=x))
    g = design(p, 8).gears[-1]
    pin, over = over_pins(g)
    c = over + pin if ring else over - pin
    c /= math.cos(math.pi / 2 / z) if z % 2 else 1
    teeth = Polygon(g.teeth_loop())
    centre = Point(0, c / 2)
    assert centre.distance(teeth.exterior) == pytest.approx(pin / 2, abs=2e-4)
    assert teeth.contains(centre) == ring


def test_volumes_of_the_new_shapes():
    """Bevel and chamfered gears: calculated volume against counting points."""
    rng = np.random.default_rng(2)
    d = design(Project(kind="bevel", module=2, gear1=G(teeth=20, width=8, bore_type="none"), gear2=G(teeth=30)), 4)
    for g in d.gears:
        b = g.bevel
        z0, z1 = b.on_back(b.inner)[1], b.on_front(b.tip)[1] + 20
        size = np.array([g.ra, g.ra, (z1 - z0) / 2])
        pts = rng.uniform(-1, 1, (600_000, 3)) * size + [0, 0, (z0 + z1) / 2]
        r, h = np.hypot(pts[:, 0], pts[:, 1]), pts[:, 2]
        teeth = Body(g, type(d.placed[0])(1, (0, 0, 0), 0.0)).inside(pts)
        # in front of and behind the cones only the core is solid
        k = (b.height - b.back) / (math.tan(b.delta) * r - (h - b.height))
        core = b.inner * math.cos(b.delta)
        middle = (h > b.faces[0]) & (h < b.faces[1]) & (r * (b.height - b.faces[0]) < core * (b.height - h))
        count = np.count_nonzero(middle | (teeth & (k * r >= core))) / len(pts) * np.prod(size) * 8
        assert g.volume() + g.bore_area() == pytest.approx(count, rel=0.01)
    c = design(Project(gear1=G(teeth=20, chamfer=0.5))).gears[0]
    plain = design(Project(gear1=G(teeth=20))).gears[0]
    assert 0 < plain.volume() - c.volume() < 0.05 * plain.volume()


def test_every_kind_reaches_the_page():
    for kind in ("single", "external", "internal", "rack", "planetary", "train", "worm", "bevel"):
        p = Project(kind=kind, load={"on": True})
        if kind == "worm":
            p.gear1.teeth = 2
        o = to_dict(design(p))
        assert o["gears"] and len(o["placed"]) >= len(o["gears"])
        assert all(s["values"] for s in o["strength"])
