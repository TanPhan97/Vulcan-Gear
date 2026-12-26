"""Drawing, data sheet and calculation report."""

import base64
import math
import re
import typing
import zipfile

import ezdxf
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from vulcan_gear.app import app
from vulcan_gear.design import design
from vulcan_gear.drawing import VIEWS, Circle, Dim, Hatch, Options, Poly, ends, outside, sheet, to_svg, write_dxf
from vulcan_gear.model import GearSpec, Kind, Load, LoadStep, Project
from vulcan_gear.omml import Value, Values, equation, evaluate, filled, mathml, number, parse
from vulcan_gear.report import Para, build, fmt, raster
from vulcan_gear.strength import check

client = TestClient(app)
G = GearSpec
LOAD = Load(on=True, torque=2, speed=300)
ALL = (*VIEWS, "section")
SETS = {
    "single": Project(kind="single", helix_angle=20, herringbone=True),
    "external": Project(module=2, helix_angle=15, backlash=0.05, thick_upper=-20, thick_lower=-60,
                        gear1=G(teeth=18, shift=0.3, width=14, bore_type="keyway", bore=10, key=True, hub_diameter=20,
                                hub_length=6),
                        gear2=G(teeth=35, bore_type="dcut", bore=8, chamfer=0.5, holes=6, hole_diameter=6,
                                material="pom")),
    "wide": Project(helix_angle=30, gear1=G(teeth=20, width=40), gear2=G(teeth=41, width=40, material="16mncr5")),
    "fixed": Project(center_mode="fixed", center=30.3),
    "internal": Project(kind="internal", fillet=0.2, helix_angle=10, gear1=G(teeth=18, shift=0.3),
                        gear2=G(teeth=54, shift=0.3)),
    "internal fixed": Project(kind="internal", fillet=0.2, center_mode="fixed", center=18.2, gear1=G(teeth=18),
                              gear2=G(teeth=54)),
    "rack": Project(kind="rack", helix_angle=15),
    "planetary": Project(kind="planetary", gear1=G(teeth=18, shift=0.2), gear2=G(teeth=18, width=8)),
    "planetary sun": Project(kind="planetary", fixed="sun", helix_angle=10, planets=4, gear1=G(teeth=19),
                             gear2=G(teeth=18, width=8)),
    "planetary carrier": Project(kind="planetary", fixed="carrier", gear1=G(teeth=12), gear2=G(teeth=18)),
    "train": Project(kind="train"),
    "worm": Project(kind="worm", gear1=G(teeth=2, width=20, bore=3), gear2=G(teeth=30, width=8, shift=0.1)),
    "worm fixed": Project(kind="worm", center_mode="fixed", center=20.2, gear1=G(teeth=1, width=20, bore=3),
                          gear2=G(teeth=30, width=8, material="pom")),
    "bevel": Project(kind="bevel", module=2, gear1=G(teeth=17, width=8, bore=8, shift=0.2, hub_diameter=16,
                                                     hub_length=5), gear2=G(teeth=34)),
    "spiral": Project(kind="bevel", module=2, helix_angle=35, hand="left",
                      gear1=G(teeth=18, width=10, bore=8, hub_diameter=20, hub_length=5), gear2=G(teeth=36)),
    "throated": Project(kind="worm", throated=True, gear1=G(teeth=2, width=20, bore=3),
                        gear2=G(teeth=30, width=8, shift=0.1, hub_diameter=16, hub_length=4,
                                bore_type="keyway", bore=8)),
    "carrier": Project(kind="planetary", carrier=True, gear1=G(teeth=18, shift=0.2), gear2=G(teeth=18, width=8),
                       gear4=G(width=4, bore=8, hub_diameter=16, hub_length=4)),
    "belt": Project(kind="belt", belt="htd-5m", loop=81, gear1=G(teeth=18, width=16, flange="both", bore=6),
                    gear2=G(teeth=40, width=16, flange="front", hub_diameter=20, hub_length=6)),
    "belt 2:1": Project(kind="belt", belt="t5", gear1=G(teeth=40), gear2=G(teeth=20, flange="back")),
    "chain": Project(kind="chain", wished=200, gear1=G(teeth=17, bore=20, hub_diameter=40, hub_length=20),
                     gear2=G(teeth=38, bore=25, bore_type="keyway", key=True)),
    "small chain": Project(kind="chain", chain="05b", gear1=G(teeth=9, bore=5), gear2=G(teeth=9, bore=5)),
    "spline": Project(kind="spline", module=2, spline_diameter=50, backlash=0.05, gear1=G(width=30, bore_type="none"),
                      gear2=G(width=20, rim=8)),
}  # fmt: skip
assert {p.kind for p in SETS.values()} == set(typing.get_args(Kind))


# --- drawing -------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", SETS)
def test_drawing(name, tmp_path):
    p = SETS[name]
    d = design(p)
    for gear in range(len(d.gears) + 1):
        for teeth in ("true", "simple"):
            s = sheet(p, Options(views=ALL, gear=gear, teeth=teeth, lang="vi"))
            assert to_svg(s).startswith("<svg ") and "nan" not in to_svg(s)
            box = s.box()
            assert all(math.isfinite(v) for v in box) and box[2] > box[0]
    write_dxf(s, tmp_path / "a.dxf")
    doc = ezdxf.readfile(tmp_path / "a.dxf")
    audit = doc.audit()
    assert not audit.errors and not audit.fixes
    assert doc.units == 4
    assert {"LINE", "DIMENSION", "TEXT"} <= {e.dxftype() for e in doc.modelspace()}


def dims(p, **o):
    s = sheet(p, Options(**o))
    return sorted(round(math.dist(*ends(e)), 3) for e in s.items if isinstance(e, Dim)), s


def test_dimensions_are_the_calculated_ones():
    p = SETS["external"]
    d = design(p)
    g = d.gears[0]
    found, _ = dims(p, gear=1, views=("front", "section"))
    want = [2 * g.ra, 2 * g.r, 2 * g.rf, 10, 20, 14, 20, 3, 10 + 1.4]
    assert found == pytest.approx(sorted(round(v, 3) for v in want), abs=2e-3)
    found, _ = dims(p, gear=0, views=("front",))
    assert found == [round(d.pair["a"], 3)]
    p = SETS["bevel"]
    b = design(p).gears[1].bevel
    found, _ = dims(p, gear=2, views=("section",))
    assert round(b.height, 3) in found and round(2 * b.r, 3) in found


def test_section_hatches_the_material():
    """Area of the hatch = half sections of the gear without its teeth."""
    p = Project(kind="single", gear1=G(teeth=20, width=10, bore=6))
    s = sheet(p, Options(views=("section",)))
    area = 0.0
    for h in (e for e in s.items if isinstance(e, Hatch)):
        pts = h.loops[0]
        area += abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1], strict=True))) / 2
    assert area == pytest.approx(2 * 10 * (17.5 / 2 - 3))


def test_hidden_parts_are_cut():
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    assert outside([(-5, 5), (15, 5)], square) == [[(-5, 5), (0, 5)], [(10, 5), (15, 5)]]
    assert outside([(2, 5), (8, 5)], square) == []
    # seen from the right the wheel covers the pinion, as far as it reaches
    p = Project(gear1=G(teeth=20, width=20), gear2=G(teeth=40, width=10))
    s = sheet(p, Options(views=("right",), centers=False, hidden=False, dims=False, table=False))
    pieces = [e for e in s.items if isinstance(e, Poly) and e.layer == "OUTLINE" and not e.closed]
    assert pieces  # the outline of the pinion is not whole any more
    q = Project(gear1=G(teeth=20, width=10), gear2=G(teeth=40, width=20))
    s = sheet(q, Options(views=("right",), centers=False, hidden=False, dims=False, table=False))
    assert sum(isinstance(e, Poly) and e.layer == "OUTLINE" for e in s.items) == 1


def test_projection_angle():
    """First angle: the view from the right is on the left of the front view; third angle: on the right."""
    for angle, sign in (("first", -1), ("third", 1)):
        s = sheet(Project(kind="single"), Options(views=("front", "right"), angle=angle, dims=False, table=False))
        circle = next(e for e in s.items if isinstance(e, Circle))
        side = next(e for e in s.items if isinstance(e, Poly) and e.closed and len(e.pts) == 4)
        assert (side.pts[0][0] - circle.c[0]) * sign > 0


# --- formulas ------------------------------------------------------------------------------------

def test_formulas():
    v = Values()
    v["z_1"], v["m_n"], v["\\beta"], v["x_1"] = Value(20), Value(2), Value(60, "°"), Value(-0.5)
    tree = parse("\\frac{z_1 \\cdot m_n}{\\cos\\beta} - 2 \\cdot x_1^2")
    assert evaluate(tree, v) == pytest.approx(80 - 0.5)
    xml = equation(filled(tree, v))
    assert "<m:f>" in xml and "60" in xml and "°" in xml and "−" in xml and ">0.5<" in xml
    assert evaluate(parse("\\max\\left(\\frac{1}{2}; 3 - 1; 1\\right) / 4"), v) == 0.5
    assert evaluate(parse("\\sqrt[3]{27} + \\sin^2\\beta"), v) == pytest.approx(3.75)
    assert evaluate(parse("2^{3 - 1} \\cdot \\pi"), v) == pytest.approx(4 * math.pi)
    assert [number(x) for x in (18_000_000, 0.0149044, 37.2699, 1234.56, -2)] == \
        ["1.8 \\cdot 10^{7}", "0.014904", "37.2699", "1234.56", "−2"]
    with pytest.raises(KeyError):
        evaluate(parse("y_9 + 1"), v)
    for wrong in ("\\frac{1}{2", "\\nothing", "\\left(1"):
        with pytest.raises((ValueError, IndexError)):
            parse(wrong)


@pytest.mark.parametrize("name", SETS)
def test_report_agrees_with_the_design(name):
    """Every formula of the report is evaluated; it has to give the value of the design."""
    p = SETS[name].model_copy(update={"load": LOAD})
    for lang in ("en", "vi"):
        r = build(p, lang)
        assert r.mismatches == []
        assert r._count > {"single": 20, "belt": 15, "chain": 20, "spline": 20}.get(p.kind, 35)


STEPS = [LoadStep(torque=150, speed=60, share=5), LoadStep(torque=100, speed=100, share=55),
         LoadStep(torque=0, speed=100, share=20), LoadStep(torque=40, speed=150, share=20)]


@pytest.mark.parametrize("name", [k for k, p in SETS.items() if p.kind not in ("single", "belt", "chain", "spline")])
@pytest.mark.parametrize("crowned", [False, True])
def test_report_with_a_load_spectrum(name, crowned):
    p = SETS[name].model_copy(update={"load": LOAD.model_copy(update={"spectrum": STEPS, "crowned": crowned})})
    r = build(p, "en")
    assert r.mismatches == []
    texts = [b.text for b in r.blocks if isinstance(b, Para)]
    safeties = [v for e in check(design(p)) for k, v in e["values"].items() if k[:2] in ("SH", "SF")]
    assert safeties
    for s in safeties:
        assert any(f" = {fmt(s, 3)} " in t for t in texts), s


def test_report_with_thin_rims_and_ring_gears():
    p = Project(kind="internal", module=2, fillet=0.25, load=LOAD, gear1=GearSpec(teeth=20, bore=30),
                gear2=GearSpec(teeth=60, rim=4))
    r = build(p, "vi")
    assert r.mismatches == []
    v = check(design(p))[0]["values"]
    assert v["yb1"] > 1 and v["yb2"] > 1 and v["SF2"] > 0
    r = build(p.model_copy(update={"fillet": 0.0}), "en")
    assert r.mismatches == [] and any("not calculated" in b.text for b in r.blocks if isinstance(b, Para))
    v = check(design(p.model_copy(update={"fillet": 0.0})))[0]["values"]
    assert "SF2" not in v and v["SH2"] > 0 and v["SF1"] > 0


def test_report_finds_a_wrong_formula():
    from vulcan_gear.report import Report

    r = Report("en")
    r.set("d_1", 40, "mm")
    r.eq("a", "\\frac{d_1}{3}", "mm", 20)
    assert len(r.mismatches) == 1


# --- files ---------------------------------------------------------------------------------------

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9"
                       "awAAAABJRU5ErkJggg==")


def test_export_files(tmp_path):
    p = SETS["external"].model_copy(update={"name": "=Cặp <1>", "load": LOAD}).model_dump()
    body = {"project": p, "lang": "vi", "notes": ["Ghi chú"], "picture": "data:image/png;base64,"
            + base64.b64encode(PNG).decode()}
    for ext in ("dxf", "xlsx", "pdf", "docx"):
        f = tmp_path / f"a.{ext}"
        r = client.post("/api/export", json={**body, "path": str(f)})
        assert r.json() == {"error": None, "path": str(f)}, r.text
        assert f.stat().st_size > 5000
        again = client.post("/api/export", json={**body, "path": str(f)}).json()
        assert again["exists"] == f.name and again["path"] is None
        assert client.post("/api/export", json={**body, "path": str(f), "overwrite": True}).json()["path"]
    book = load_workbook(tmp_path / "a.xlsx")
    assert [s.title for s in book] == ["Cả bộ", "Các bánh răng", "Các cặp ăn khớp", "Độ bền", "Vị trí"]
    gears = {r[0]: r[2:] for r in book["Các bánh răng"].iter_rows(min_row=5, values_only=True)}
    assert gears["Số răng"] == (18, 35)
    with zipfile.ZipFile(tmp_path / "a.docx") as z:
        text = z.read("word/document.xml").decode()
        assert len([n for n in z.namelist() if n.startswith("word/media/")]) == 2
    assert text.count("<m:oMath>") + text.count("<m:oMath ") > 120  # native equations
    plain = " ".join(re.findall(r"<w:t[^>]*>([^<]*)", text))
    assert "Ghi chú" in plain and "Kiểm bền răng" in plain and "\\frac" not in text
    assert (tmp_path / "a.pdf").read_bytes().startswith(b"%PDF")


def test_export_refuses(tmp_path):
    body = {"project": Project().model_dump()}
    assert client.post("/api/export", json={**body, "path": str(tmp_path / "a.exe")}).status_code == 400
    assert client.post("/api/export", json={**body, "path": str(tmp_path / "no" / "a.dxf")}).status_code == 400
    assert client.post("/api/export", json={**body, "path": "a.dxf"}).status_code == 400
    assert client.post("/api/show", json={"path": str(tmp_path)}).status_code == 404
    none = {**body, "path": str(tmp_path / "a.dxf"), "options": {"views": []}}
    assert client.post("/api/export", json=none).status_code == 400


def test_drawing_preview():
    p = Project(name="<script>")
    one = {"project": p.model_dump(), "options": {"views": ["front"], "gear": 2}}
    r = client.post("/api/drawing", json=one).json()
    assert r["error"] is None and r["section"] and "<script" not in r["svg"]
    p.kind = "train"
    p.train[3].angle = 90
    r = client.post("/api/drawing", json={"project": p.model_dump(), "options": {"views": ["section"]}}).json()
    assert r["section"] is False and r["svg"] == ""


def test_materials_and_module():
    state = client.get("/api/state").json()
    assert {"pom", "pla", "c45"} <= {m["key"] for m in state["materials"]}
    p = Project(load=LOAD)
    small = client.post("/api/suggest", json={"project": p.model_dump()}).json()["module"]
    p.load.torque = 200
    big = client.post("/api/suggest", json={"project": p.model_dump()}).json()["module"]
    assert 0 < small < big


def test_file_preview():
    p = SETS["external"].model_copy(update={"name": "<script>x</script>", "load": LOAD}).model_dump()
    picture = "data:image/png;base64," + base64.b64encode(PNG).decode()
    for what, tags in (("report", ("<math", "<h2>", "<table>", "<svg", "<li>")), ("sheet", ("<table>", "<svg"))):
        body = {"project": p, "what": what, "lang": "vi", "notes": ["<b>note</b>"], "picture": picture}
        r = client.post("/api/preview", json=body).json()
        assert r["error"] is None
        assert all(t in r["html"] for t in tags), what
        assert "<script" not in r["html"] and "<b>note" not in r["html"]
        assert r["html"].count("<ul>") == r["html"].count("</ul>")
    bad = {"project": {**p, "gear1": {**p["gear1"], "teeth": 1}}, "what": "report", "lang": "en", "notes": [],
           "picture": ""}
    r = client.post("/api/preview", json=bad)
    assert r.status_code == 200


def test_mathml():
    text = mathml(parse(r"\frac{a_1}{2}"), "=", parse(r"\sqrt{x}"))
    assert re.sub(r'<math[^>]*>', "<math>", text).startswith("<math>")
    assert all(t in text for t in ("<mfrac", "<msub", "<msqrt"))
    assert "&lt;" in mathml("a < b") and "<b" not in mathml("a <b")


def test_part_as_stl(tmp_path):
    body = {"project": Project().model_dump(), "path": str(tmp_path / "a.stl")}
    mesh = bytes(80) + (1).to_bytes(4, "little") + bytes(50)
    for bad in ("", "data:model/stl;base64,AAAA", "data:model/stl;base64," + base64.b64encode(mesh[:-1]).decode()):
        assert client.post("/api/export", json={**body, "picture": bad}).status_code == 400
    r = client.post("/api/export", json={**body, "picture": "data:model/stl;base64," + base64.b64encode(mesh).decode()})
    assert r.json()["path"] and (tmp_path / "a.stl").read_bytes() == mesh
    fine, usual = (client.post("/api/compute", json={"project": body["project"], "detail": n}).json() for n in (3, 1))
    assert len(fine["design"]["gears"][0]["outer"]) > 1.5 * len(usual["design"]["gears"][0]["outer"])


def test_video(tmp_path):
    body = {"project": Project().model_dump()}
    films = {"mp4": ("video/mp4", bytes([0, 0, 0, 32]) + b"ftypisom" + bytes(40)),
             "gif": ("image/gif", b"GIF89a" + bytes(40))}
    for ext, (kind, data) in films.items():
        path = tmp_path / f"a.{ext}"
        for bad in ("", f"data:{kind};base64,AAAA", "data:image/png;base64," + base64.b64encode(data).decode()):
            assert client.post("/api/export", json={**body, "path": str(path), "picture": bad}).status_code == 400
        assert not path.exists()
        picture = f"data:{kind};base64," + base64.b64encode(data).decode()
        assert client.post("/api/export", json={**body, "path": str(path), "picture": picture}).json()["error"] is None
        assert path.read_bytes() == data


def test_3d_view_as_png(tmp_path):
    body = {"project": Project().model_dump(), "path": str(tmp_path / "a.png")}
    assert client.post("/api/export", json={**body, "picture": "data:image/png;base64,AAAA"}).status_code == 400
    picture = "data:image/png;base64," + base64.b64encode(PNG).decode()
    assert client.post("/api/export", json={**body, "picture": picture}).json()["error"] is None
    assert (tmp_path / "a.png").read_bytes() == PNG


def test_no_torque():
    for kind in ("external", "worm", "bevel"):
        p = Project(kind=kind, load=Load(on=True, torque=0, speed=100))
        if kind == "worm":
            p.gear1.teeth, p.gear2.teeth = 1, 30
        assert build(p, "en", [], None).blocks


def test_part_that_is_not_there():
    body = {"project": Project(kind="single").model_dump(), "options": {"views": ["front"], "gear": 2}}
    r = client.post("/api/drawing", json=body)
    assert r.status_code == 200 and "<svg" in r.json()["svg"]


def test_tall_picture_is_limited():
    from io import BytesIO

    from PIL import Image

    p = Project(kind="rack", gear1=G(teeth=12), gear2=G(teeth=400))
    for views in (("front",), ("left",)):
        size = Image.open(BytesIO(raster(sheet(p, Options(views=views, table=False))))).size
        assert size[0] <= 2010 and size[1] <= 2620


def test_dxf_for_the_way_to_dwg(tmp_path):
    s = sheet(SETS["external"], Options())
    write_dxf(s, tmp_path / "a.dxf")
    write_dxf(s, tmp_path / "b.dxf", for_dwg=True)
    a, b = (ezdxf.readfile(tmp_path / n) for n in ("a.dxf", "b.dxf"))
    assert len(a.modelspace().query("DIMENSION")) >= 3
    assert not b.modelspace().query("DIMENSION")  # SOLIDWORKS reads their size wrongly
    assert all(e.dxf.layer.startswith("GEAR_") for e in b.modelspace())
