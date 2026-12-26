"""Belt, chain, spline, planet carrier, throated worm wheel and spiral bevel gears."""

import math

import pytest

from vulcan_gear import strength
from vulcan_gear.design import design, spline_teeth, to_dict
from vulcan_gear.drives import BELTS, CHAINS
from vulcan_gear.model import GearSpec, Load, Project
from vulcan_gear.tooth import GearError

G = GearSpec


def area(pts):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1], strict=True))) / 2


def nearest(pts):
    """Distance of a closed line from the origin."""
    best = math.inf
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1], strict=True):
        dx, dy = bx - ax, by - ay
        t = min(max(-(ax * dx + ay * dy) / ((dx * dx + dy * dy) or 1), 0), 1)
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def off_space(d, s, wheel):
    """How far (in teeth) a point of the loop is from the middle of a tooth space of a wheel."""
    (x, y), _ = d.loop.path.at(s)
    g, p = d.gears[wheel], d.placed[wheel]
    angle = math.atan2(y - p.at[1], x - p.at[0]) - p.phase - math.pi / 2
    k = angle * g.z / (2 * math.pi)
    return abs(k - round(k)), math.hypot(x - p.at[0], y - p.at[1])


@pytest.mark.parametrize("belt", BELTS)
@pytest.mark.parametrize(("z1", "z2", "loop"), [(18, 40, 0), (30, 30, 91), (44, 20, 0)])
def test_belt_teeth_meet_the_grooves(belt, z1, z2, loop):
    d = design(Project(kind="belt", belt=belt, loop=loop, gear1=G(teeth=z1, bore=2), gear2=G(teeth=z2, bore=2)))
    q = d.loop
    assert q.path.length == pytest.approx(q.count * q.pitch, abs=1e-6)
    ends = q.path.stops
    on = {0: (0, ends[0]), 1: (ends[1], ends[2])}
    for k in range(q.count):
        s = (q.start + k * q.pitch) % q.path.length
        for wheel, (a, b) in on.items():
            if a < s < b:
                off, r = off_space(d, s, wheel)
                assert off < 1e-6 and r == pytest.approx(d.gears[wheel].r)
    for g in d.gears:
        loop_ = g.teeth_loop()
        assert max(math.hypot(*p) for p in loop_) == pytest.approx(g.ra, abs=1e-6)
        assert nearest(loop_) == pytest.approx(g.rf, abs=5e-3)


@pytest.mark.parametrize("belt", BELTS)
def test_small_pulleys_are_round(belt):
    """No part of the tooth form stands out over the tip circle; the smallest ones may have no form at all."""
    made = 0
    for z in range(8, 26):
        try:
            g = design(Project(kind="belt", belt=belt, gear1=G(teeth=z, bore_type="none"), gear2=G(teeth=26))).gears[0]
        except GearError:
            continue
        made += 1
        assert max(math.hypot(*p) for p in g.teeth_loop()) <= g.ra + 1e-6
        assert g.space.flank.angle(g.ra) < math.pi / z
    assert made > 8


@pytest.mark.parametrize("chain", CHAINS)
def test_chain_rollers_sit_in_the_spaces(chain):
    d = design(Project(kind="chain", chain=chain, gear1=G(teeth=17, bore=4), gear2=G(teeth=36, bore=4)))
    c, q = CHAINS[chain], d.loop
    assert q.count % 2 == 0 and q.path.length == pytest.approx(q.count * c.pitch, abs=1e-6)
    ends = q.path.stops
    for k in range(q.count):
        s = (q.start + k * c.pitch) % q.path.length
        for wheel, (a, b) in {0: (0, ends[0]), 1: (ends[1], ends[2])}.items():
            if a < s < b:
                assert off_space(d, s, wheel)[0] < 1e-6
    for g in d.gears:
        # the distance between neighbouring rollers is the pitch, and a roller fits into its space
        assert 2 * g.r * math.sin(math.pi / g.z) == pytest.approx(c.pitch)
        centre = (0.0, g.r)
        assert min(math.dist(centre, p) for p in g.teeth_loop()) >= c.roller / 2 - 1e-3


def test_odd_links_and_few_teeth_are_reported():
    d = design(Project(kind="chain", loop=81, gear1=G(teeth=13, bore=4), gear2=G(teeth=20, bore=4)))
    assert {i.code for i in d.issues} >= {"odd_links", "few_teeth"}
    with pytest.raises(GearError, match="too short"):
        design(Project(kind="belt", loop=20, gear1=G(teeth=20), gear2=G(teeth=40)))


def test_chain_and_spline_loads():
    load = Load(on=True, torque=20, speed=100, ka=1.5)
    d = design(Project(kind="chain", gear1=G(teeth=17, bore=10), gear2=G(teeth=34), load=load))
    r = strength.check(d)[0]
    ft = 2000 * 20 / (12.7 / math.sin(math.pi / 17))
    assert r["values"]["ft"] == pytest.approx(ft)
    assert r["values"]["chain_s"] == pytest.approx(CHAINS["08b"].breaking / ft / 1.5) and r["ok"]
    much = d.project.model_copy(update={"load": load.model_copy(update={"torque": 2000})})
    assert strength.check(design(much))[0]["ok"] is False
    d = design(Project(kind="spline", module=2, spline_diameter=50, gear1=G(width=30), gear2=G(width=20), load=load))
    r = strength.check(d)[0]
    dm, h = 47.8, 1.8
    assert r["values"]["pressure"] == pytest.approx(2000 * 20 * 1.5 / (dm * 0.75 * 24 * h * 20))
    assert r["ok"] is None  # there is no limit to compare with


def test_spline_din_5480():
    """W 50 x 2 x 24: tip diameters 49.6 (shaft) and 46 (hub)."""
    d = design(Project(kind="spline", module=2, spline_diameter=50))
    shaft, hub = d.gears
    assert (shaft.z, hub.z) == (24, 24)
    assert [2 * v for v in (shaft.ra, shaft.rf, hub.ra, hub.rf)] == pytest.approx([49.6, 45.6, 46, 50])
    # usual sizes of the standard
    assert [spline_teeth(*q) for q in ((20, 1), (25, 1.25), (30, 2), (40, 2), (80, 3))] == [18, 18, 14, 18, 25]


def test_carrier_stands_under_the_planets():
    p = Project(kind="planetary", carrier=True, planets=4, gear1=G(teeth=18), gear2=G(teeth=18, bore=6))
    d = design(p)
    c, at = d.gears[3], d.placed[-1]
    assert at.part == 4 and at.spin == d.placed[1].orbit
    planets = [q.at for q in d.placed if q.part == 2]
    a, b = math.cos(at.phase), math.sin(at.phase)
    pins = [(a * x - b * y, b * x + a * y) for x, y in c.pins]
    assert all(min(math.dist(q[:2], pin) for pin in pins) < 1e-9 for q in planets) and len(pins) == 4
    assert at.at[2] + c.spec.width < min(q.at[2] for q in d.placed[:-1])  # nothing touches the plate
    with pytest.raises(GearError, match="round bore"):
        design(p.model_copy(update={"gear2": G(teeth=18, bore_type="none")}))


def test_throated_wheel():
    def wheel(**k):
        p = Project(kind="worm", gear1=G(teeth=2, width=24, bore=3), gear2=G(teeth=30, width=9), **k)
        return design(p).gears[1]

    plain, g = wheel(), wheel(throated=True)
    middle = [math.hypot(*p) for p in g.loop_at(4.5)]
    assert max(middle) == pytest.approx(plain.ra, abs=1e-6) and min(middle) == pytest.approx(plain.rf, abs=2e-3)
    # in the plane of the worm axis both have the same teeth
    assert area(g.loop_at(4.5)) == pytest.approx(area(plain.loop_at(4.5)), rel=2e-3)
    assert g.tip(0) > g.tip(4.5) and g.tip(0) == pytest.approx(g.tip(9))
    assert area(g.loop_at(1)) == pytest.approx(area(g.loop_at(8)), rel=1e-6)  # both halves are alike
    with pytest.raises(GearError, match="embrace"):
        design(Project(kind="worm", throated=True, gear1=G(teeth=1, width=24, bore=3), gear2=G(teeth=30, width=30)))


def test_spiral_bevel():
    p = Project(kind="bevel", module=2, gear1=G(teeth=18, width=10), gear2=G(teeth=36))
    straight, spiral = design(p), design(p.model_copy(update={"helix_angle": 35}))
    b1, b2 = (g.bevel for g in spiral.gears)
    # the same turn at the same distance from the apex, seen from the wheels: opposite hands, ratio of the teeth
    assert b1.spiral * 18 == pytest.approx(-b2.spiral * 36)
    # along the tooth the angle to the cone line stays 35 degrees
    step = 1e-6
    turn = b1.turn(1 - step) - b1.turn(1)
    assert math.degrees(math.atan(abs(turn) * b1.cone * math.sin(b1.delta) / (step * b1.cone))) == \
        pytest.approx(35, abs=1e-3)
    assert spiral.pair["eps_b"] > 1 and straight.pair["eps_b"] == 0
    assert spiral.gears[0].volume() == pytest.approx(straight.gears[0].volume(), rel=0.05)


@pytest.mark.parametrize("p", [
    Project(kind="belt", gear1=G(teeth=20, flange="both", hub_diameter=8, hub_length=4), gear2=G(teeth=30)),
    Project(kind="chain", gear1=G(teeth=15, bore=8, hub_diameter=30, hub_length=9), gear2=G(teeth=22)),
    Project(kind="worm", throated=True, gear1=G(teeth=1, width=20, bore=3), gear2=G(teeth=30, width=8)),
    Project(kind="planetary", carrier=True, gear1=G(teeth=18), gear2=G(teeth=18, bore=6)),
])  # fmt: skip
def test_data_for_the_preview(p):
    p.gear2.color = "#3388cc"
    r = to_dict(design(p))
    assert r["gears"][1]["color"] == "#3388cc"
    assert ("loop" in r and r["loop"] is not None) == (p.kind in ("belt", "chain"))
    kinds = {"belt": "discs", "chain": "relief", "worm": "stack", "planetary": "discs"}
    assert any(g.get(kinds[p.kind]) for g in r["gears"])


def test_colors_are_checked():
    with pytest.raises(ValueError, match="color"):
        G(color="red")
