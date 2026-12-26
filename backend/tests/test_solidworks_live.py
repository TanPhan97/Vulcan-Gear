"""Real SOLIDWORKS: `uv run pytest -m solidworks`. Makes new documents in a temporary folder and
closes only those. Proves the built geometry: volume, hand, fit of the meshes and their motion."""

import math
import time
from dataclasses import replace
from pathlib import Path

import pytest

from vulcan_gear import export, loops, sw_build
from vulcan_gear.design import design
from vulcan_gear.drawing import sheet, write_dxf
from vulcan_gear.model import GearSpec, Links, Project
from vulcan_gear.sw_build import (
    MATE,
    Order,
    _components,
    _mates,
    _planes,
    _position,
    _try_turn,
    read_project,
    run,
    spots,
)
from vulcan_gear.sw_link import SolidWorksError, out_long, session, val

pytestmark = pytest.mark.solidworks
G = GearSpec
SETS = {
    "external": Project(name="T ext", module=2, helix_angle=15,
                        gear1=G(teeth=18, width=14, bore_type="keyway", bore=10, hub_diameter=20, hub_length=6),
                        gear2=G(teeth=36, width=10, bore=8, bore_type="dcut", chamfer=0.5, holes=5, hole_diameter=8)),
    "herringbone": Project(name="T her", helix_angle=25, herringbone=True, gear1=G(teeth=16), gear2=G(teeth=24)),
    "internal": Project(name="T int", kind="internal", fillet=0.2, helix_angle=10, hand="left",
                        gear1=G(teeth=18, shift=0.3), gear2=G(teeth=54, shift=0.3, width=8, chamfer=0.3)),
    "rack": Project(name="T rack", kind="rack", helix_angle=15, hand="left", gear1=G(teeth=20),
                    gear2=G(teeth=12, width=8)),
    "planetary": Project(name="T pla", kind="planetary", helix_angle=10,
                         gear1=G(teeth=18, bore=5, bore_type="keyway", key=True), gear2=G(teeth=18, width=8)),
    "train": Project(name="T tra", kind="train"),
    "worm": Project(name="T wor", kind="worm", gear1=G(teeth=2, width=20, bore=3), gear2=G(teeth=30, width=8)),
    "bevel": Project(name="T bev", kind="bevel", module=2, gear1=G(teeth=17, width=8, bore=8), gear2=G(teeth=34)),
    "spiral": Project(name="T spi", kind="bevel", module=2, helix_angle=35, gear1=G(teeth=18, width=10),
                      gear2=G(teeth=36, hub_diameter=20, hub_length=5)),
    "throated": Project(name="T thr", kind="worm", module=2, throated=True, hand="left",
                        gear1=G(teeth=3, width=40, bore_type="none"), gear2=G(teeth=31, width=17)),
    "carrier": Project(name="T car", kind="planetary", carrier=True, gear1=G(teeth=18, bore=5),
                       gear2=G(teeth=18, width=8), gear4=G(width=4, bore=8, hub_diameter=16, hub_length=4)),
    "belt": Project(name="T blt", kind="belt", belt="htd-5m",
                    gear1=G(teeth=18, width=16, flange="both", color="#3388cc"),
                    gear2=G(teeth=40, width=16, hub_diameter=20, hub_length=6)),
    "chain": Project(name="T chn", kind="chain", wished=200, gear1=G(teeth=17, bore=20, hub_diameter=40, hub_length=20),
                     gear2=G(teeth=38, bore=25, holes=5, hole_diameter=20)),
    "spline": Project(name="T spl", kind="spline", module=2, spline_diameter=40, gear1=G(width=30, bore=10),
                      gear2=G(width=20, rim=8)),
}  # fmt: skip


def close(*paths: str) -> None:
    with session(start=False) as app:
        for path in paths:
            if path:
                app.CloseDoc(Path(path).name)


def places(app, asm, d, result):
    """The components in the order of `spots`."""
    paths = {b.key: b.path for b in result.parts}
    there = {k: list(v) for k, v in _components(asm).items()}
    return [there[paths[s.part].lower()].pop(0) for s in spots(d, paths)]


@pytest.mark.parametrize("kind", SETS)
def test_set(kind, tmp_path):
    p = SETS[kind]
    d = design(p)
    result = run(p, Order(str(tmp_path)))
    try:
        assert not result.warnings
        assert ("loop" in {b.key for b in result.parts}) == (kind in ("belt", "chain"))
        assert all(abs(b.deviation) < 5e-4 for b in result.parts)
        with session(start=False) as app:
            asm = next(x for x in val(app, "GetDocuments") if val(x, "GetPathName") == result.assembly)
            app.ActivateDoc3(Path(result.assembly).name, False, 0, out_long())
            manager = asm.InterferenceDetectionManager  # keep it: SOLIDWORKS crashes without it
            manager.TreatCoincidenceAsInterference = False
            volumes = [i.Volume * 1e9 for i in val(manager, "GetInterferences") or ()]
            val(manager, "Done")
            assert max(volumes, default=0) < 0.03  # only the touching flanks, each pair of them
            assert not [m.Name for m in _mates(asm) if val(m, "GetErrorCode")]

            comps = places(app, asm, d, result)
            if kind != "rack":
                carrier = max((q.orbit for q in d.placed), key=abs)
                seen = _try_turn(asm, comps, 0)
                for k, q in enumerate(d.placed):
                    want = seen[0] * (q.spin - carrier) / (d.placed[0].spin - carrier)
                    assert seen.get(k, 0.0) == pytest.approx(want, abs=2e-5), k
                return
            # an angle mate turns the pinion: the rack has to follow
            asm.ClearSelection2(True)
            top, f = [], val(comps[0], "FirstFeature")
            while f is not None and len(top) < 3:
                if val(f, "GetTypeName2") == "RefPlane":
                    top.append(f)
                f = val(f, "GetNextFeature")
            top[1].Select2(False, 1)
            _planes(asm)[1].Select2(True, 1)

            def angle() -> float:
                m = _position(comps[0])
                return math.atan2(m[1], m[0])

            a = abs(angle())
            assert asm.AddMate5(6, 2, False, 0, 0, 0, 1, 1, a, a, a, False, False, 0, out_long()) is not None
            val(asm, "EditRebuild3")
            before = angle(), _position(comps[1])[9] * 1000
            size = _mates(asm)[-1].Parameter("D1")
            size.SystemValue = size.SystemValue - math.radians(4)
            val(asm, "EditRebuild3")
            moved = _position(comps[1])[9] * 1000 - before[1]
            assert moved == pytest.approx(d.placed[1].slide * (angle() - before[0]), abs=1e-3)
    finally:
        close(result.assembly, *(b.path for b in result.parts))


def loop_errors(app, asm, d) -> tuple[float, float, int]:
    """Largest distance (mm) and angle (degrees) of a tooth or link from where it belongs while wheel 1 stands
    as it does, and how many places are taken."""
    q = d.loop
    loop, wheel = (next(c for c in asm.GetComponents(True) if sw_build._read(val(c, "GetModelDoc2"), sw_build.ID)
                        .endswith(end)) for end in ("/loop", "/1"))
    m = _position(wheel)
    path, start = loops.guide(q)
    way = start + path.rho1 * (math.atan2(m[1], m[0]) - d.placed[0].phase)
    g = loops.reach_of(q)
    first = way - (g if q.kind == "belt" else 0)
    ends = [(path.at(first + i * q.pitch)[0], path.at(first + i * q.pitch + 2 * g)[0]) for i in range(q.count)]
    places = [(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.atan2(b[1] - a[1], b[0] - a[0])) for a, b in ends]
    off, taken = [], set()
    for c in val(loop, "GetModelDoc2").GetComponents(True):
        if "body" in val(c, "GetPathName").lower():
            continue
        m = _position(c)
        far, i = min((math.dist((m[9] * 1000, m[10] * 1000), p), i) for i, (p, _) in enumerate(places))
        turned = math.degrees(math.atan2(m[1], m[0]) - places[i][1])
        assert m[8] > 0.999 and m[11] * 1000 == pytest.approx(q.z, abs=1e-3)  # not on its back
        round_ = 360 if q.kind == "belt" else 180  # a link looks the same the other way round
        off.append((far, abs((turned + round_ / 2) % round_ - round_ / 2)))
        taken.add(i)
    return max(o[0] for o in off), max(o[1] for o in off), len(taken)


def clashes(app, asm, most: float) -> float:
    """Largest overlap in mm3. `most`: volume of the largest tooth or link. Where a roller only touches the wheel,
    SOLIDWORKS sometimes reports the volume of the whole wheel, more than the link has: no overlap."""
    app.ActivateDoc3(val(asm, "GetTitle"), False, 0, out_long())
    manager = asm.InterferenceDetectionManager  # keep it: SOLIDWORKS crashes without it
    manager.TreatCoincidenceAsInterference = False
    volumes = [i.Volume * 1e9 for i in val(manager, "GetInterferences") or ()]
    val(manager, "Done")
    return max((v for v in volumes if v <= most), default=0)


@pytest.mark.parametrize("kind", ["belt", "chain"])
def test_loop_follows_the_wheels(kind, tmp_path):
    """Both wheels are turned by hand, the first tooth or links are led: the whole loop has to be in place, also
    after more than one turn."""
    p = SETS[kind]
    d = design(p)
    q = d.loop
    result = run(p, Order(str(tmp_path), moving=True))
    try:
        assert Path(next(b.path for b in result.parts if b.key == "loop")).suffix == ".SLDASM"
        with session(start=False) as app:
            asm = next(x for x in val(app, "GetDocuments") if val(x, "GetPathName") == result.assembly)
            right = pytest.approx(0, abs=0.03 * q.pitch), pytest.approx(0, abs=1), q.count
            largest = max(loops.loose_volumes(q)[1 if kind == "belt" else 0:])
            assert loop_errors(app, asm, d) == right
            comps = places(app, asm, d, result)
            inside = sw_build.loop_leaders(val(comps[2], "GetModelDoc2"))
            # at 0.1755 and 0.3072 the pattern of this belt turns a tooth around: `move_loop` steps aside
            for turn in (0.05, 0.1755, 0.3072, 7.0):
                begun = time.monotonic()
                app.CommandInProgress = True  # forty times faster calls
                sw_build._place(app, comps[0], replace(d.placed[0], phase=d.placed[0].phase + turn))
                sw_build._place(app, comps[1], replace(d.placed[1], phase=d.placed[1].phase + turn * d.placed[1].spin))
                assert sw_build.move_loop(app, val(comps[2], "GetModelDoc2"), q, inside, turn)
                val(asm, "EditRebuild3")
                app.CommandInProgress = False
                assert time.monotonic() - begun < 3
                assert loop_errors(app, asm, d) == right
                assert clashes(app, asm, largest) < max(0.03, 1e-4 * largest)  # rollers lie on the sprocket
    finally:
        close(result.assembly, *(b.path for b in reversed(result.parts)))


def test_files_are_never_overwritten(tmp_path):
    p = Project(name="T one", kind="single", gear1=G(teeth=12, bore=3))
    made = [run(p, Order(str(tmp_path), (1,), False, step=True)).parts[0].path for _ in range(2)]
    close(*made)
    assert [Path(m).name for m in made] == ["T one - Gear 1.SLDPRT", "T one - Gear 1 (2).SLDPRT"]
    step = Path(made[0]).with_suffix(".STEP").read_text(errors="replace")
    assert step.startswith("ISO-10303-21") and "MANIFOLD_SOLID_BREP" in step


def test_update(tmp_path):
    """New numbers go into the same files; a mate and a part of the user stay."""
    p = Project(name="T upd", gear1=G(teeth=16, bore_type="keyway", bore=8, key=True), gear2=G(teeth=24))
    first = run(p, Order(str(tmp_path)))
    everything = [first.assembly, *(b.path for b in first.parts)]
    try:
        p.links = Links(folder=str(tmp_path), parts={b.key: b.path for b in first.parts}, assembly=first.assembly)
        with session(start=False) as app:
            asm = next(x for x in val(app, "GetDocuments") if val(x, "GetPathName") == first.assembly)
            app.ActivateDoc3(Path(first.assembly).name, False, 0, out_long())
            wheel = places(app, asm, design(p), first)[1]  # after it comes the key
            f = [f for f in _tree(wheel) if val(f, "GetTypeName2") == "RefPlane"]
            asm.ClearSelection2(True)  # a mate of the user, on a plane of the part
            f[1].Select2(False, 1)
            _planes(asm)[1].Select2(True, 1)
            a = math.acos(max(-1, min(1, _position(wheel)[4])))
            assert asm.AddMate5(6, 2, False, 0, 0, 0, 1, 1, a, a, a, False, False, 0, out_long()) is not None
            _mates(asm)[-1].Name = "Mine"
        with pytest.raises(SolidWorksError, match="not saved"):
            run(p, Order("", update=True))
        with session(start=False) as app:
            asm = next(x for x in val(app, "GetDocuments") if val(x, "GetPathName") == first.assembly)
            assert asm.Save3(1, out_long(), out_long())
        p.gear1.teeth, p.gear2.width, p.gear2.chamfer = 20, 14, 0.3
        second = run(p, Order("", update=True))
        assert [second.assembly, *(b.path for b in second.parts)] == everything
        assert all(abs(b.deviation) < 5e-4 for b in second.parts)
        with session(start=False) as app:
            asm = next(x for x in val(app, "GetDocuments") if val(x, "GetPathName") == first.assembly)
            names = [str(m.Name) for m in _mates(asm)]
            assert "Mine" in names and len(names) == len(set(names))
            assert sum(n.startswith(MATE + "Mesh") for n in names) == 1
            assert not [m.Name for m in _mates(asm) if val(m, "GetErrorCode")]
            at = _position(places(app, asm, design(p), second)[1])[9:12]
            assert math.hypot(*at[:2]) * 1000 == pytest.approx(design(p).pair["a"], abs=1e-6)
        old = tmp_path / "Vulcan Gear old versions"
        assert len(list(old.glob("*.SLDPRT"))) == 3 and len(list(old.glob("*.SLDASM"))) == 1

        other = Project(name="T upd", links=p.links)  # a copy of the project under a new id
        with pytest.raises(SolidWorksError, match="was not made from this project"):
            run(other, Order("", update=True))
    finally:
        close(*everything)


@pytest.mark.parametrize("kind", ["belt", "chain"])
def test_project_comes_back_from_the_files(kind, tmp_path):
    """The assembly and each part carry the project; with it the same files get new numbers."""
    p = SETS[kind]
    if kind == "chain":
        p = p.model_copy(update={"wished": 140, "gear2": G(teeth=21, bore=25)})
    first = run(p, Order(str(tmp_path), moving=kind == "chain"))  # the belt as one part
    paths = [first.assembly, *(b.path for b in first.parts)]
    try:
        with session(start=False) as app:
            app.ActivateDoc3(Path(first.assembly).name, False, 0, out_long())
            again = read_project(app)
            assert again.model_copy(update={"links": Links()}) == p
            assert again.links.assembly == first.assembly and again.links.parts == {b.key: b.path for b in first.parts}
            app.ActivateDoc3(Path(first.parts[0].path).name, False, 0, out_long())
            assert read_project(app).links.parts == {"1": first.parts[0].path}
        again.gear1.teeth += 2
        second = run(again, Order("", update=True))
        assert [second.assembly, *(b.path for b in second.parts)] == paths and not second.warnings
        assert all(abs(b.deviation) < 5e-4 for b in second.parts)
        with session(start=False) as app:
            app.ActivateDoc3(Path(first.assembly).name, False, 0, out_long())
            assert read_project(app).gear1.teeth == p.gear1.teeth + 2
    finally:
        close(*paths)


def _tree(component):
    f = val(component, "FirstFeature")
    while f is not None:
        yield f
        f = val(f, "GetNextFeature")


def test_dwg(tmp_path):
    """The same way to DXF can be read here: the drawing itself, 1:1, with its letters, and nothing of a template."""
    import ezdxf

    p = Project(module=2)
    options = export.DrawingOptions()
    source, back, target = tmp_path / "in.dxf", tmp_path / "back.dxf", tmp_path / "out.dwg"
    write_dxf(sheet(p, options.options(p, "vi")), source, for_dwg=True)
    with session() as app:
        before = [app.GetUserPreferenceIntegerValue(k) for k in sw_build._DWG_NUMBERS]
    sw_build.dxf_to_dwg(source, back)
    space = ezdxf.readfile(back).modelspace()
    assert sorted(round(c.dxf.radius, 6) for c in space.query("CIRCLE")) == [3, 4, 20, 40]
    assert "Đường kính vòng chia" in {t.text for t in space.query("MTEXT")}
    assert not space.query("DIMENSION")
    export.write(p, target, options, "vi", [], "")
    assert target.read_bytes()[:4] == b"AC10"  # any AutoCAD release
    with session() as app:
        assert [app.GetUserPreferenceIntegerValue(k) for k in sw_build._DWG_NUMBERS] == before
