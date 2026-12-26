"""The tooth geometry, checked against an independent simulation: a rack cutter that rolls around
the blank, and gears that turn in mesh, both as polygons (shapely)."""

import math
import sys
from pathlib import Path

import pytest
from shapely import affinity
from shapely.geometry import Point, Polygon

from vulcan_gear.curves import area, flatten
from vulcan_gear.design import design, to_dict
from vulcan_gear.model import GearSpec, Project
from vulcan_gear.tooth import Cutter, GearError, inv, inverse_inv


def project(**kw) -> Project:
    g1 = GearSpec(teeth=kw.pop("z1", 20), shift=kw.pop("x1", 0.0), bore=2)
    g2 = GearSpec(teeth=kw.pop("z2", 40), shift=kw.pop("x2", 0.0), bore=2)
    return Project(gear1=g1, gear2=g2, **kw)


def cut_by_rack(p: Project, steps: int = 720) -> Polygon:
    """One tooth space of gear 1, cut by brute force."""
    g = design(p).gears[0]
    be, mn, x = math.radians(p.helix_angle), p.module, g.x
    c = Cutter.make(mn, math.radians(p.pressure_angle), p.dedendum * mn, p.fillet * mn,
                    p.backlash / 2 * math.cos(be))
    right = [c.tip(c.t_end * i / 60)[0] for i in range(61)]
    right.append((c.w0 + 3 * mn * c.tan, 3 * mn))
    tool = Polygon([(q[0] / math.cos(be), q[1]) for q in right]
                   + [(-q[0] / math.cos(be), q[1]) for q in reversed(right)])
    blank = Point(0, 0).buffer(g.ra, quad_segs=2000)
    span = 3.5 * math.pi / 2 * mn / g.r + 0.3
    for i in range(-steps, steps + 1):
        roll = span * i / steps
        t = affinity.translate(tool, g.r * roll, g.r + x * mn)
        blank = blank.difference(affinity.rotate(t, roll, origin=(0, 0), use_radians=True))
    return blank


@pytest.mark.parametrize("kw", [
    {"z1": 20}, {"z1": 12}, {"z1": 8}, {"z1": 6}, {"z1": 10, "x1": 0.5}, {"z1": 14, "helix_angle": 30},
    {"z1": 9, "helix_angle": 20, "fillet": 0.2}, {"z1": 40, "x1": -0.3, "backlash": 0.1},
    {"z1": 12, "fillet": 0.0}, {"z1": 17, "pressure_angle": 14.5, "fillet": 0.2},
    {"z1": 60, "module": 2.5}, {"z1": 12, "pressure_angle": 25, "fillet": 0.3},
], ids=str)  # fmt: skip
def test_external_teeth_match_a_simulated_rack_cutter(kw):
    p = project(**kw)
    g = design(p, 8).gears[0]
    half = math.pi / g.z
    reach = 2 * g.ra
    sector = Polygon([(0, 0)] + [(reach * math.sin(a), reach * math.cos(a))
                                 for a in (-half, -half / 2, 0, half / 2, half)])
    real = cut_by_rack(p).intersection(sector)
    ours = Polygon(g.teeth_loop()).intersection(sector)
    assert ours.is_valid
    # as an average distance between the two outlines
    assert real.symmetric_difference(ours).area / (4 * p.module) < 5e-4 * p.module


@pytest.mark.parametrize("kw", [
    {"z1": 20, "z2": 40}, {"z1": 10, "z2": 31, "x1": 0.4, "x2": 0.2, "helix_angle": 15},
    {"z1": 13, "z2": 13, "center_mode": "fixed", "center": 13.4, "x1": 0.2},
    {"z1": 18, "z2": 54, "kind": "internal", "fillet": 0.1},
    {"z1": 15, "z2": 45, "kind": "internal", "x1": .3, "x2": .5},
    {"z1": 18, "z2": 12, "kind": "rack"}, {"z1": 12, "z2": 12, "kind": "rack", "x1": 0.4, "helix_angle": 20},
], ids=str)  # fmt: skip
def test_the_pair_turns_without_overlap_and_touches(kw):
    p = project(**kw)
    d = design(p, 8)
    g1, g2 = d.gears
    a = Polygon(g1.teeth_loop())
    b = Polygon(g2.teeth_loop())
    if g2.shape == "internal":
        b = Point(0, 0).buffer(g2.rim_radius).difference(b)
    dz = d.offsets[1][2]
    assert dz == 0
    for i in range(9):
        t = 2 * math.pi / g1.z * i / 8
        pa = affinity.rotate(a, d.phases[0] + t, origin=(0, 0), use_radians=True)
        x, y, _ = d.offsets[1]
        if g2.shape == "rack":
            pb = affinity.translate(b, x + d.ratio * t, y)
        else:
            pb = affinity.rotate(b, d.phases[1] + d.ratio * t, origin=(0, 0), use_radians=True)
            pb = affinity.translate(pb, x, y)
        assert pa.intersection(pb).area < 1e-3 * p.module**2
        assert pa.distance(pb) < 2e-3 * p.module  # no backlash: the flanks touch


def test_book_values():
    """KHK technical reference, profile shifted spur pair: m 3, z 12/24, x 0.6/0.36."""
    d = design(project(module=3, z1=12, z2=24, x1=0.6, x2=0.36))
    assert d.pair["a"] == pytest.approx(56.4999, abs=1e-3)
    assert d.pair["alpha_w"] == pytest.approx(26.0886, abs=1e-3)
    assert 2 * d.gears[0].ra == pytest.approx(44.840, abs=1e-3)


def test_span_measurement():
    """W3 of m 1, z 20, 20 deg: 7.6604 mm."""
    v = to_dict(design(project(z1=20)))["gears"][0]["values"]
    assert (v["span_k"], v["span"]) == (3, pytest.approx(7.6604, abs=1e-3))


def test_centre_distance_gives_the_shift_back():
    a = design(project(x1=0.3, x2=0.25)).pair["a"]
    d = design(project(x1=0.3, center_mode="fixed", center=a))
    assert d.pair["x2"] == pytest.approx(0.25, abs=1e-6)


def test_involute_function():
    assert inverse_inv(inv(0.4)) == pytest.approx(0.4, abs=1e-12)


def test_cut_is_a_closed_loop():
    for kind in ("external", "internal", "rack"):
        for g in design(project(kind=kind, z2=60)).gears:
            loop = g.cut()
            for s, n in zip(loop, loop[1:] + loop[:1], strict=True):
                assert math.dist(s.b, n.a) < 1e-9
            assert abs(area(flatten(loop))) > 1


def test_the_cut_has_no_gap_for_any_number_of_teeth():
    """z 12 had a gap of 14 um: the undercut starts right behind the base circle there."""
    for z in range(5, 41):
        for x in (-0.2, 0.0, 0.1, 0.3, 0.5):
            for helix in (0, 15, 30):
                try:
                    g = design(project(z1=z, z2=60, x1=x, helix_angle=helix)).gears[0]
                except GearError:
                    continue
                loop = g.cut()
                for a, b in zip(loop, loop[1:] + loop[:1], strict=True):
                    # SOLIDWORKS joins ends up to 1e-5 mm apart
                    assert math.dist(a.b, b.a) < 1e-6, (z, x, helix)


def test_ring_tips_that_dig_into_the_pinion_root_are_reported():
    d = design(project(kind="internal", z1=18, z2=54))  # 6 um deep, found by the turning test
    assert "interference" in [i.code for i in d.issues]


def test_issues():
    def codes(**kw):
        return {i["text"][:8] for i in to_dict(design(project(**kw)))["issues"]}

    assert "Undercut" in codes(z1=8)
    assert "Undercut" not in codes(z1=20)
    assert "The toot" in codes(kind="internal", z1=30, z2=33)
    with pytest.raises(GearError):
        design(project(kind="internal", z1=30, z2=20))
    with pytest.raises(GearError):
        design(project(center_mode="fixed", center=20))


@pytest.mark.parametrize("bore", ["round", "keyway", "dcut"])
def test_bore_shapes(bore):
    p = Project(gear1=GearSpec(teeth=30, bore_type=bore, bore=10, hub_diameter=18, hub_length=5))
    g = design(p).gears[0]
    assert g.hub == (18, 5)
    full = math.pi * 25
    assert {"round": full, "keyway": full + 4, "dcut": full - 4}[bore] == pytest.approx(
        g.bore_area(), rel=0.03)


def test_a_pin_that_fits_nowhere_has_no_value():
    p = Project(pin=200, thick_upper=-20, thick_lower=-60)  # the allowances use the value over pins
    for g in to_dict(design(p))["gears"]:
        assert 0 < g["values"].get("over_pins", 1) < 1e4


def test_random_projects():
    """A short run of tools/fuzz.py: anything else than an answer or a GearError is a bug."""
    sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))
    import fuzz

    for seed in range(40):
        p = Project(**fuzz.project(seed))
        try:
            answer = to_dict(design(p))
        except GearError:
            continue
        assert not fuzz.finite(answer), seed
