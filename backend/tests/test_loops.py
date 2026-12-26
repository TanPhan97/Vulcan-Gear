"""Outlines of belts and chains: closed, the right size, and not inside the wheels."""

import math
from dataclasses import replace

import pytest

from vulcan_gear import loops
from vulcan_gear.curves import flatten
from vulcan_gear.design import design
from vulcan_gear.drives import BELTS, CHAINS
from vulcan_gear.model import GearSpec as G
from vulcan_gear.model import Project


def belt(size: str, z1: int, z2: int):
    g1, g2 = (G(teeth=z, bore_type="none") for z in (z1, z2))
    return design(Project(kind="belt", belt=size, gear1=g1, gear2=g2))


def deepest(d) -> float:
    """How far a belt tooth reaches into a pulley, over all teeth of the belt."""
    q, b = d.loop, BELTS[d.loop.size]
    tooth = loops.tooth_of(q)
    half, out = tooth[-1].b[0], 0.0
    for s in loops.tooth_places(q):
        (p, tp), (r, tr) = q.path.at(s - half), q.path.at(s + half)
        p, r = loops._beside(p, tp, -b.pld), loops._beside(r, tr, -b.pld)
        k, a = math.dist(p, r) / (2 * half), math.atan2(r[1] - p[1], r[0] - p[0])
        middle = (p[0] + r[0]) / 2, (p[1] + r[1]) / 2
        points = flatten([loops._similar(t, k, a, middle) for t in tooth], math.radians(4))
        for g, at in zip(d.gears, d.placed, strict=True):
            step = 2 * math.pi / g.z
            for x, y in points:
                x -= at.at[0]
                rad = math.hypot(x, y)
                if rad > g.ra - 1e-6:
                    continue
                if rad < g.rf:
                    out = max(out, g.rf - rad)
                    continue
                t = (math.atan2(y, x) - at.phase - math.pi / 2) % step
                out = max(out, (min(t, step - t) - g.space.flank.angle(rad)) * rad)
    return out


@pytest.mark.parametrize("size", BELTS)
@pytest.mark.parametrize(("z1", "z2"), [(18, 40), (25, 25), (60, 21)])
def test_belt_teeth_do_not_cut_into_the_pulleys(size, z1, z2):
    assert deepest(belt(size, z1, z2)) < 0.002 * BELTS[size].pitch


def loose_places(q, turn: float):
    """Where a chain pattern puts the middles of the teeth: two points of each run on the path."""
    path, start = loops.guide(q)
    g = loops.reach_of(q)
    for i in range(q.count):
        s = start + path.rho1 * turn + i * q.pitch
        a, b = path.at(s - g)[0], path.at(s + g)[0]
        yield ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.atan2(b[1] - a[1], b[0] - a[0])


@pytest.mark.parametrize("size", BELTS)
@pytest.mark.parametrize(("z1", "z2"), [(18, 40), (25, 25), (60, 21)])
def test_separate_belt_teeth_run_through_the_pulleys(size, z1, z2):
    """While the wheels turn by one tooth: not into the pulleys, and not into the body of the belt."""
    d = belt(size, z1, z2)
    q, b = d.loop, BELTS[size]
    outline = loops.loose_tooth(q)
    assert loops.gaps(outline) < 1e-9
    points = flatten(outline, math.radians(6))
    worst = into_belt = 0.0
    for n in range(4):
        turn = n / 4 * 2 * math.pi / z1
        for (cx, cy), a in loose_places(q, turn):
            for u, v in points:
                px, py = cx + u * math.cos(a) - v * math.sin(a), cy + u * math.sin(a) + v * math.cos(a)
                for g, at, r in zip(d.gears, d.placed, (q.path.r1, q.path.r2), strict=True):
                    x = px - at.at[0]
                    rad = math.hypot(x, py)
                    out = math.atan2(py, x)
                    if math.cos(out) * (1 if at.at[0] else -1) > 0.3:  # where the belt lies on this wheel
                        into_belt = max(into_belt, rad - (r - b.pld))
                    if rad > g.ra - 1e-6:
                        continue
                    step = 2 * math.pi / g.z
                    t = (out - at.phase - turn * at.spin - math.pi / 2) % step
                    worst = max(worst, g.rf - rad if rad < g.rf else
                                (min(t, step - t) - g.space.flank.angle(rad)) * rad)
    assert worst < 0.003 * q.pitch
    assert into_belt < 0.002 * q.pitch


def test_the_path_for_solidworks_closes():
    """It measures the pitch as a chord; after all teeth the first one has to come again."""
    for size in BELTS:
        q = belt(size, 18, 40).loop
        path, _ = loops.guide(q)
        g = loops.GRIP * q.pitch
        s = 0.0
        for _ in range(q.count):
            a, b = path.at(s - g)[0], path.at(s + g)[0]
            low, high = s + 0.5 * q.pitch, s + 1.5 * q.pitch  # the next tooth: the gap between them is a chord
            for _ in range(50):
                mid = (low + high) / 2
                low, high = (mid, high) if math.dist(b, path.at(mid - g)[0]) < q.pitch - 2 * g else (low, mid)
            s = low
        assert math.dist(path.at(0)[0], path.at(s)[0]) < 0.01 * q.pitch, (size, a)


@pytest.mark.parametrize("size", CHAINS)
def test_separate_links(size):
    q = design(Project(kind="chain", chain=size, gear1=G(teeth=17, width=3, bore_type="none"),
                       gear2=G(teeth=38, width=3, bore_type="none"))).loop
    for outer, volume in zip((False, True), loops.loose_volumes(q), strict=True):
        layers = loops.loose_link(q, outer)
        assert all(loops.gaps(o) < 1e-9 for layer in layers for o in layer.outlines)
        assert 0 < volume < sum(layer.volume for layer in layers) + 1
    period = 2 * q.pitch / q.path.rho1
    (a, wa), (b, wb) = loops.leaders(q, 0.3), loops.leaders(q, 0.3 + period)
    assert a[0] == pytest.approx(b[0]) and wa[1] == pytest.approx(wb[1])
    (inner, _), (outer, _) = loops.leaders(q, 0.0)
    assert math.dist(inner, outer) == pytest.approx(q.pitch, rel=0.05)


def test_what_can_move():
    assert loops.can_move(belt("gt2-2m", 20, 40).loop)
    long = replace(belt("gt2-2m", 20, 40).loop, count=loops.MOST_MOVING + 1)
    assert not loops.can_move(long)
    q = design(Project(kind="chain")).loop
    assert loops.can_move(replace(q, count=90)) and not loops.can_move(replace(q, count=91))
    assert len(loops.motion(q, 0.5).split(";")) == 11


@pytest.mark.parametrize("size", BELTS)
def test_belt_outline_is_closed(size):
    d = belt(size, 20, 36)
    outside, inside = loops.belt_outline(d.loop)
    assert loops.gaps(outside) < 1e-9 and loops.gaps(inside) < 1e-9
    b, q = BELTS[size], d.loop
    smooth = loops.exact_area(outside) - loops.exact_area(loops.belt_outline(q, False)[1])
    tooth = loops.exact_area(outside) - loops.exact_area(inside) - smooth
    assert smooth == pytest.approx((b.height - b.tooth) * q.path.length, rel=0.08)
    assert tooth / q.count == pytest.approx(b.tooth * 0.5 * b.pitch, rel=0.45)
    # height of a tooth that lies flat
    ys = [p[1] for p in loops.tooth_points(q)]
    assert max(ys) - min(ys) == pytest.approx(b.tooth, rel=0.06)


@pytest.mark.parametrize(("size", "depth", "bottom"), [("mxl", 0.69, 0.84), ("xl", 1.65, 1.32)])
def test_inch_grooves_follow_iso_5294(size, depth, bottom):
    """The standard gives the width between the flanks at the bottom."""
    b = BELTS[size]
    assert b.depth == depth
    assert b.width - 2 * b.depth * math.tan(math.radians(b.flank)) == pytest.approx(bottom, abs=0.01)


@pytest.mark.parametrize(("size", "bottom"), [("t2.5", (1.05, 0.9)), ("t5", (1.8, 1.5)), ("t10", (3.6, 3.4))])
def test_metric_grooves_change_their_form_above_20_teeth(size, bottom):
    b = BELTS[size]
    assert b.groove_for(20) is b
    for form, width in zip((b, b.groove_for(21)), bottom, strict=True):
        assert form.width - 2 * form.depth * math.tan(math.radians(25)) == pytest.approx(width, abs=0.01)
    small, large = belt(size, 20, 21).gears
    assert small.ra - small.rf == pytest.approx(b.depth) and large.ra - large.rf == pytest.approx(b.wide[0])


@pytest.mark.parametrize("size", CHAINS)
def test_chain_layers(size):
    q = design(Project(kind="chain", chain=size, gear1=G(teeth=17, width=3, bore_type="none"),
                       gear2=G(teeth=38, width=3, bore_type="none"))).loop
    layers = loops.chain_layers(q)
    assert all(loops.gaps(o) < 1e-9 for layer in layers for o in layer.outlines)
    assert all(layer.z1 > layer.z0 for layer in layers)
    c = CHAINS[size]
    assert max(layer.z1 for layer in layers) - min(layer.z0 for layer in layers) == pytest.approx(c.over, rel=0.02)
    assert loops.volume(q) == pytest.approx(sum(layer.volume for layer in layers))
