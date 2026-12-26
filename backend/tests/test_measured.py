"""From the measurements of a made gear to its errors."""

import math

import pytest
from fastapi.testclient import TestClient

from vulcan_gear.app import app
from vulcan_gear.design import design, gear_values
from vulcan_gear.measured import Measured, check, nominal
from vulcan_gear.model import GearSpec, Project
from vulcan_gear.tooth import GearError, inv

G = GearSpec
PAIR = {"module": 2, "backlash": 0.1, "gear1": G(teeth=20, bore=8), "gear2": G(teeth=41, bore=10)}


def values(p: Project, n: int) -> dict[str, float]:
    return nominal(design(p), design(p).gears[n - 1])


@pytest.mark.parametrize("helix", [0, 20])
@pytest.mark.parametrize("how", ["span", "over_pins"])
def test_thin_teeth_are_the_backlash_that_was_designed(helix, how):
    """Both gears made with 0.1 mm more backlash than the project says: that is what the measurements must tell."""
    p, made = Project(**PAIR, helix_angle=helix), Project(**{**PAIR, "backlash": 0.2}, helix_angle=helix)
    r = check(p, 1, Measured(**{how: values(made, 1)[how]}))
    assert r["offset"] < 0 and r["scale"] == 0
    assert r["jt_both"] == pytest.approx(0.2, abs=2e-4)
    assert r["jt_one"] == pytest.approx(0.15, abs=2e-4)


def test_ring_gear():
    ring = {"kind": "internal", "fillet": 0.2, "gear1": G(teeth=18, shift=0.3), "gear2": G(teeth=54, shift=0.3)}
    p, made = Project(**ring), Project(**ring, backlash=0.1)
    assert set(values(p, 2)) == {"over_pins", "da", "bore"}
    r = check(p, 2, Measured(over_pins=values(made, 2)["over_pins"]))
    assert r["offset"] < 0
    assert r["jt_both"] == pytest.approx(0.1, abs=3e-4)
    thick = check(p, 2, Measured(da=values(p, 2)["da"] - 0.1, bore=values(p, 2)["bore"] + 0.1))
    assert thick["offset"] == pytest.approx(0.05) and abs(thick["scale"]) < 1e-9


def test_offset_and_scale_are_separated():
    p = Project(**PAIR)
    v = values(p, 1)
    offset, scale = 0.06, -0.004  # a printed part: strands too wide, then shrunk
    m = Measured(span=v["span"] * (1 + scale) + 2 * offset, da=v["da"] * (1 + scale) + 2 * offset,
                 bore=v["bore"] * (1 + scale) - 2 * offset)
    r = check(p, 1, m)
    assert r["separated"]
    assert r["offset"] == pytest.approx(offset, abs=1e-9) and r["scale"] == pytest.approx(scale, abs=1e-9)
    assert r["misfit"] < 1e-9
    assert r["deviation"]["bore"] == pytest.approx(8 * scale - 0.12)
    wrong = check(p, 1, m.model_copy(update={"span": m.span + 0.2}))
    assert wrong["misfit"] > 0.02


def test_pins_of_a_scaled_gear():
    """The pin does not shrink with the part."""
    p, small = Project(**PAIR), Project(**{**PAIR, "module": 2 * 0.997, "backlash": 0.1 * 0.997, "pin": 1.728 * 2})
    d = design(small)
    v = gear_values(d.gears[0], small)
    r = check(p, 1, Measured(over_pins=v["over_pins"], da=v["da"]))
    assert r["scale"] == pytest.approx(-0.003, abs=2e-5) and abs(r["offset"]) < 3e-4


def test_backlash_of_scaled_gears():
    """Against the exact play of two gears of another module on the old centres."""
    s, p = 0.002, Project(**PAIR)
    v = values(p, 1)
    r = check(p, 1, Measured(span=v["span"] * (1 + s), da=v["da"] * (1 + s)))
    m, a = 2 * (1 + s), 61.0
    al, z1, z2 = math.radians(20), 20, 41
    aw = math.acos(m * (z1 + z2) / 2 * math.cos(al) / a)
    thick = (math.pi * m - 0.1 * (1 + s)) / 2 / m  # of the pitch circle, in modules
    working = sum((2 * a * z / (z1 + z2)) * (thick / z + inv(al) - inv(aw)) for z in (z1, z2))
    play = 2 * math.pi * a / (z1 + z2) - working
    assert r["jt_both"] == pytest.approx(play * math.cos(aw) / math.cos(al), abs=1e-3)


@pytest.mark.parametrize("kind, has", [
    ("belt", {"da", "bore"}), ("chain", {"da", "bore", "over_pins"}), ("single", {"da", "bore", "span", "over_pins"}),
    ("rack", {"da", "bore", "span", "over_pins"}), ("worm", set()), ("bevel", set())])
def test_what_can_be_measured(kind, has):
    p = Project(kind=kind, module=2, gear1=G(teeth=2 if kind == "worm" else 20, bore=5))
    v = values(p, 1)
    assert set(v) == has
    if has:
        m = {k: x + (-0.1 if k == "bore" else 0.1) for k, x in v.items() if k in ("da", "bore")}
        assert check(p, 1, Measured(**m))["offset"] == pytest.approx(0.05, abs=1e-6)


def test_nothing_measured_and_nonsense():
    p = Project(**PAIR)
    r = check(p, 1, Measured())
    assert r["nominal"]["da"] == 44 and "offset" not in r
    with pytest.raises(GearError):
        check(p, 1, Measured(da=54))


def test_limits_and_api():
    p = Project(**PAIR, thick_upper=-20, thick_lower=-60)
    c = TestClient(app)
    r = c.post("/api/measured", json={"project": p.model_dump(), "gear": 1, "values": {"span": 15.3}}).json()
    assert r["error"] is None
    low, high = r["result"]["limits"]["span"]
    assert low < high < r["result"]["nominal"]["span"]
    r = c.post("/api/measured", json={"project": p.model_dump(), "gear": 1, "values": {"da": 99}}).json()
    assert r["result"] is None and "too far" in r["error"]["text"]
