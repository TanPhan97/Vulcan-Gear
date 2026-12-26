"""Strength against published worked examples, and the rules that decide the factors."""

import math

import pytest

from vulcan_gear.accuracy import tolerances
from vulcan_gear.curves import flatten
from vulcan_gear.design import design
from vulcan_gear.model import GearSpec, Load, LoadStep, Project, TrainGear
from vulcan_gear.strength import (
    LIFE,
    MATERIALS,
    Wheel,
    _both_ways,
    _sharing,
    _single,
    check,
    cylinder,
    rim_factor,
    ring_root,
    root,
)

G = GearSpec


def helical_example():
    """KISSsoft tutorial 8, helical pair after ISO 6336:2006 method B: z 16/43, mn 1.5, beta 25, da and the
    profile shifts of the manufactured teeth as printed there."""
    p = Project(module=1.5, helix_angle=25, quality=8, dedendum=1.25, fillet=0.3, load=Load(on=True, ka=1.35))
    w1, w2 = Wheel(16, 0.2601, 30.446, 26.481), Wheel(43, -0.3275, 73.355, 71.168)
    mat = MATERIALS["16mncr5"]
    return p, w1, w2, cylinder(p, w1, w2, 14, 1009.7, 3.47, 1.357, 1.256, math.radians(22.1), (mat, mat),
                               (112.5e6, 41.86e6), False, 1.5)


def test_stresses_of_the_published_helical_pair():
    p, _, _, v = helical_example()
    assert v["zh"] == pytest.approx(2.291, abs=0.002)
    assert v["ze"] == pytest.approx(189.81, abs=0.1)
    assert v["zeps"] == pytest.approx(0.858, abs=0.002)
    assert v["zbeta"] == pytest.approx(1.050, abs=0.001)
    assert v["sh0"] == pytest.approx(757.63, rel=0.002)
    assert (v["zb1"], v["zb2"]) == (1, 1)  # overlap ratio above 1
    assert (v["yf_1"], v["yf_2"]) == (pytest.approx(1.38, abs=0.01), pytest.approx(1.68, abs=0.01))
    assert (v["ys_1"], v["ys_2"]) == (pytest.approx(2.14, abs=0.015), pytest.approx(1.84, abs=0.015))
    assert v["ybeta"] == pytest.approx(0.792, abs=0.002)
    # the nominal root stress has no contact ratio factor; gear 2 is 14.5 mm wide there
    k = p.load.ka * v["kv"] * p.load.kb * v["kfa"]
    assert v["sf1"] / k == pytest.approx(112.82, rel=0.006)
    assert v["sf2"] / k * 14 / 14.5 == pytest.approx(113.68, rel=0.006)
    assert (v["yn1"], v["yn2"]) == (pytest.approx(0.930, abs=0.001), pytest.approx(0.949, abs=0.001))


def test_form_factors_of_the_indian_standard():
    """IS 4460:1995 annex A: z 16/100, mn 3.25, beta 18.5, load at the tip. Its numbers are rounded by hand."""
    al, be = math.radians(20), math.radians(18.5)
    tip = math.cos(math.asin(math.sin(be) * math.cos(al))) ** 2  # single contact up to the tip
    for z, x, da, sfn, yf, ys in ((16, 0.5, 64.28, 2.18, 2.2, 2.0), (100, 0.54, 352.42, 2.35, 2.04, 2.31)):
        r = root(Wheel(z, x, da, z * 3.25 / math.cos(be)), 3.25, al, be, tip, 4.06 / 3.25, 0.2)
        assert r["sfn"] == pytest.approx(sfn, rel=0.02)
        assert (r["yf"], r["ys"]) == (pytest.approx(yf, rel=0.02), pytest.approx(ys, rel=0.02))


def test_single_contact_factor_of_a_spur_pair():
    """z 20/40 without shift: ZB 1.06, contact ratio factor 0.888."""
    p = Project(module=4, fillet=0.2, load=Load(on=True, torque=63.66, speed=1500), gear1=G(teeth=20, width=40),
                gear2=G(teeth=40, width=40))
    v = check(design(p))[0]["values"]
    assert v["zeps"] == pytest.approx(0.888, abs=0.001)
    assert v["zb1"] == pytest.approx(1.06, abs=0.005)
    assert v["zb2"] == 1
    assert v["sh1"] > v["sh2"]
    assert v["yf_1"] == pytest.approx(1.72, abs=0.01)


def test_life_curves():
    flank, foot = LIFE["hard"]
    assert [round(flank.at(n), 3) for n in (1e5, 5e7, 1e10, 1e12)] == [1.6, 1, 0.85, 0.85]
    assert [round(foot.at(n), 2) for n in (1e3, 3e6, 1e10)] == [2.5, 1, 0.85]
    flank, foot = LIFE["nitrided"]
    assert [round(flank.at(n), 2) for n in (1e5, 2e6, 1e10)] == [1.3, 1, 0.85]
    assert [round(foot.at(n), 2) for n in (1e3, 3e6)] == [1.6, 1]


def test_load_sharing_table():
    def of(helical, hard, grade, line=200.0):
        return _sharing(helical, hard, grade, line, 1.6, 0.89, 0.72)[0]

    assert [of(False, True, g) for g in (6, 7, 8, 9)] == [1, 1, 1.1, 1.2]
    assert [of(True, True, g) for g in (6, 7, 8, 9)] == [1, 1.1, 1.2, 1.4]
    assert [of(True, False, g) for g in (7, 8, 9)] == [1, 1.1, 1.2]
    assert of(False, True, 10) == pytest.approx(1 / 0.89**2)
    assert of(True, True, 8, 50) == 1.6  # low load: the coarse rule
    assert of(True, True, 5, 50) == 1


def test_idlers_and_planets_are_bent_both_ways():
    load = Load(on=True)
    line = Project(kind="train", load=load, train=[
        TrainGear(teeth=18, link="free"), TrainGear(teeth=30, to=1), TrainGear(teeth=20, to=2)])
    d = design(line)
    assert [_both_ways(d, i) for i in range(3)] == [False, True, False]
    values = check(d)[0]["values"]
    assert (values["yd1"], values["yd2"]) == (1, 0.7)
    # two stages: every gear is loaded on one side only
    d = design(Project(kind="train"))
    assert not any(_both_ways(d, i) for i in range(4))
    planets = check(design(Project(kind="planetary", gear1=G(teeth=36), gear2=G(teeth=12), planets=4, load=load)))
    assert {r["values"]["kg"] for r in planets} == {1.2}
    assert planets[0]["values"]["yd2"] == 0.7


def test_published_tolerances():
    """ISO 1328-1:2013, class 5, m 3, d 90, b 30, and class 8 and 11, m 2, d 40."""
    t = tolerances(90, 30, 3, 5)
    assert [t[k] for k in ("fpt", "Fp", "Fa", "ffa", "fHa", "Fb", "ffb", "fHb", "Fr")] == [
        6.5, 19, 8.5, 6.5, 5.5, 9.5, 7, 6.5, 18]
    assert [tolerances(40, 10, 2, 8)[k] for k in ("fHa", "ffa", "Fa")] == [14, 17, 22]
    assert [tolerances(40, 10, 2, 11)[k] for k in ("fHa", "ffa", "Fa")] == [39, 49, 62]
    assert tolerances(1000, 30, 10, 5)["ffa"] == 11  # 10.5 goes up


@pytest.mark.parametrize(("z", "x", "fillet"), [(54, 0.0, 0.2), (54, 0.3, 0.3), (90, -0.2, 0.25)])
def test_ring_gear_form_factor_measured_on_the_tooth(z, x, fillet):
    """Critical section and lever arm, taken from the outline that is drawn and built."""
    p = Project(kind="internal", module=2, fillet=fillet, load=Load(on=True), gear1=G(teeth=18, shift=x),
                gear2=G(teeth=z, shift=x))
    d = design(p, 8)
    v, ring = check(d)[0]["values"], d.gears[1]
    space, m = ring.space, ring.mn
    # the space stands on +Y; seen from the middle of the tooth beside it
    turn = math.pi / z

    def seen(q):
        return q[0] * math.cos(turn) - q[1] * math.sin(turn), q[0] * math.sin(turn) + q[1] * math.cos(turn)

    line = [seen(q) for q in flatten([space.root[0]], math.radians(0.2))]
    if line[0][1] > line[-1][1]:
        line.reverse()
    slopes = [(math.degrees(math.atan2(abs(b[0] - a[0]), b[1] - a[1])), a, b)
              for a, b in zip(line, line[1:], strict=False)]
    _, a, b = min(slopes, key=lambda s: abs(s[0] - 60))
    half, at = (abs(a[0]) + abs(b[0])) / 2, (a[1] + b[1]) / 2
    assert v["sfn_2"] == pytest.approx(2 * half / m, rel=0.004)
    # the force at the outer point of single contact, square to the flank
    r = v["den_2"] * m / 2
    e, f = (seen(space.flank.at(q)) for q in (r - 1e-4, r + 1e-4))
    way = math.atan2(abs(f[0]) - abs(e[0]), f[1] - e[1])  # of the flank, from the middle line
    assert v["afe_2"] == pytest.approx(math.degrees(way), abs=0.01)
    crossing = (e[1] + f[1]) / 2 + abs(e[0]) * math.tan(way)
    assert v["hfe_2"] == pytest.approx((at - crossing) / m, rel=0.01)
    assert v["yf_2"] == pytest.approx(
        6 * v["hfe_2"] * math.cos(math.radians(v["afe_2"])) / (v["sfn_2"] ** 2 * math.cos(math.radians(20))), rel=1e-6)
    assert v["ys_2"] >= 1


def test_ring_gear_is_judged_on_its_root():
    load = Load(on=True, torque=60, speed=300)
    ring = lambda rim: check(design(Project(kind="internal", module=2, fillet=0.25, load=load,  # noqa: E731
                                            gear1=G(teeth=20, width=20),
                                            gear2=G(teeth=60, width=20, rim=rim))))[0]["values"]
    thick, thin = ring(10), ring(4)
    assert thick["SF2"] > 0 and thick["yb2"] == 1
    assert thin["yb2"] == pytest.approx(1.15 * math.log(8.324 / 2))
    assert thick["SF2"] / thin["SF2"] == pytest.approx(thin["yb2"])


def test_thin_rims():
    assert rim_factor(1.2, 1, 1, False) == 1
    assert rim_factor(1.1999, 1, 1, False) == pytest.approx(1, abs=0.001)
    assert rim_factor(0.5, 1, 1, False) == pytest.approx(2.401, abs=0.001)
    assert rim_factor(3.4999, 2.25, 1, True) == pytest.approx(1, abs=0.005)
    hollow = Project(module=2, load=Load(on=True), gear1=G(teeth=20, bore=30), gear2=G(teeth=40, bore=10))
    v = check(design(hollow))[0]["values"]
    assert v["yb1"] > 1 and v["yb2"] == 1
    assert v["back1"] == pytest.approx(20 - 2.5 - 15)


def test_face_load_factor_of_the_root():
    """Class rules after ISO 6336-1: KF beta = KH beta ^ N, with b/h at least 3."""
    def of(width, **more):
        p = Project(module=2, load=Load(on=True, kb=1.5, **more), gear1=G(teeth=20, width=width),
                    gear2=G(teeth=40, width=width))
        return check(design(p))[0]["values"]

    assert of(9)["kfb"] == pytest.approx(1.5 ** (9 / 13))  # b/h = 2 counts as 3
    assert of(45)["kfb"] == pytest.approx(1.5 ** (100 / 111))
    assert of(45, crowned=True)["kfb"] == 1.5
    assert of(45, crowned=True)["sf1"] / of(45)["sf1"] == pytest.approx(1.5 / of(45)["kfb"])


def test_the_life_curve_can_be_read_both_ways():
    for name in LIFE:
        for curve in LIFE[name]:
            for n in (1e5, 1e6, 3e7, 1e9):
                y = curve.at(n)
                if y < curve.most and y > curve.least:
                    assert curve.cycles_at(y) == pytest.approx(n)
            assert curve.cycles_at(curve.most * 1.01) == 0


def pair_with(*steps, **more):
    load = Load(on=True, torque=30, speed=1000, hours=2000, spectrum=[LoadStep(torque=t, speed=n, share=s)
                                                                       for t, n, s in steps], **more)
    return check(design(Project(module=1.5, load=load, gear1=G(teeth=20, width=20), gear2=G(teeth=50, width=20))))[0]


def test_a_spectrum_of_equal_levels_is_the_plain_load():
    plain = pair_with()
    assert plain["steps"] == []
    for steps in ([(100, 100, 1)], [(100, 100, 30), (100, 100, 70)]):
        entry = pair_with(*steps)
        for k in ("SH1", "SH2", "SF1", "SF2", "sh1", "sf2", "n1", "n2", "yn1", "zn2"):
            assert entry["values"][k] == pytest.approx(plain["values"][k], rel=1e-5), k
        assert sum(s["share"] for s in entry["steps"]) == pytest.approx(100)


def test_the_damage_of_a_spectrum_adds_up_to_one():
    entry = pair_with((160, 80, 5), (100, 100, 35), (60, 120, 60))
    v, steps = entry["values"], entry["steps"]
    flank, foot = LIFE["soft"]
    for i in (1, 2):
        damage = sum(s[f"n{i}"] / foot.cycles_at(v[f"SF{i}"] * s[f"sf{i}"] / (2 * v[f"sflim{i}"])) for s in steps)
        assert damage == pytest.approx(1, abs=1e-3) or v[f"SF{i}"] * v[f"sf{i}"] == pytest.approx(
            2 * v[f"sflim{i}"] * foot.least, rel=1e-3)  # below the endurance limit nothing adds up
        damage = sum(s[f"n{i}"] / flank.cycles_at(v[f"SH{i}"] * s[f"sh{i}"] / v[f"shlim{i}"]) for s in steps)
        assert damage <= 1.001
    light, heavy = pair_with((60, 120, 1))["values"], pair_with((160, 80, 1))["values"]
    assert heavy["SF1"] < v["SF1"] < light["SF1"]
    assert v["n1"] == pytest.approx(sum(s["n1"] for s in steps))
    # hours without load wear nothing out
    rest = pair_with((160, 80, 5), (100, 100, 35), (60, 120, 60), (0, 100, 0))["values"]
    assert rest["SF1"] == pytest.approx(v["SF1"])


def test_published_planetary_set():
    """KISSsoft 2024, example "Spur Planetary (ISO 6336)" after ISO 6336:2019: z 22 / 27 / -77, mn 1.3, alpha 20, b 10,
    Ft 370.991 N in each mesh. Tip form diameters and generating profile shifts as printed there.
    https://www.kadkraft.com/wp-content/uploads/2022/11/Planetary-Gear.pdf"""
    m, al = 1.3, math.radians(20)
    for z, x, da, eps, want in [
        (22, 0.2112, 31.404, 1.190, (1.88, 1.81, 26.17, 1.86, 2.71, 0.65)),
        (27, 0.5003, 38.660, 1.190, (1.62, 2.02, 27.53, 1.87, 2.92, 0.55)),
        (27, 0.5003, 38.660, 1.273, (1.48, 2.10, 26.44, 1.69, 2.92, 0.55)),
    ]:
        r = root(Wheel(z, x, da, z * m), m, al, 0, eps, 1.25, 0.38)
        mine = (r["yf"], r["ys"], r["afe"], r["hfe"] * m, r["sfn"] * m, r["rf"] * m)
        assert mine == pytest.approx(want, abs=0.011)
    # the ring gear; root circle and rounding are those that the pinion cutter leaves
    r = ring_root(Wheel(77, 1.0183, 100.300, 77 * m), m, al, 0, 1.273, 105.525, 0.287 / m)
    assert (r["yf"], r["ys"], r["afe"]) == pytest.approx((1.09, 3.14, 22.25), rel=0.005)
    assert r["yf"] * r["ys"] * 370.991 / (10 * m) == pytest.approx(96.90, rel=0.01)
    sun, planet, ring = Wheel(22, 0.3, 31.404, 28.6), Wheel(27, 0.589, 38.66, 35.1), Wheel(77, 0.9021, 100.3, 100.1)
    assert _single(sun, planet, al, math.radians(24.498), 1.190, 0, False)[2:] == pytest.approx((1.07, 1), abs=0.005)
    assert _single(planet, ring, al, math.radians(21.790), 1.273, 0, True)[2:] == pytest.approx((1.04, 1), abs=0.005)
