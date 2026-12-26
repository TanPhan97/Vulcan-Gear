"""HTTP API and the build job, without SOLIDWORKS."""

import time
import typing

import pytest
from fastapi.testclient import TestClient

from vulcan_gear import app as app_module
from vulcan_gear import store, sw_build
from vulcan_gear.app import app
from vulcan_gear.design import design
from vulcan_gear.model import Kind, Project
from vulcan_gear.sw_link import SolidWorksError

client = TestClient(app)


def test_compute_default_and_errors():
    p = client.get("/api/state").json()["project"]
    r = client.post("/api/compute", json={"project": p}).json()
    assert r["error"] is None and len(r["design"]["gears"]) == 2
    p["center_mode"], p["center"] = "fixed", 5
    r = client.post("/api/compute", json={"project": p}).json()
    assert r["design"] is None and "{min}" in r["error"]["text"] and r["error"]["vars"]["a"] == 5
    p["module"] = -1
    r = client.post("/api/compute", json={"project": p})
    assert r.status_code == 422 and r.json()["detail"].startswith("module: ")


def test_every_kind_computes():
    for kind in typing.get_args(Kind):
        for beta in (0, 25):
            p = Project(kind=kind, helix_angle=beta)
            p.gear1.teeth = 1 if kind == "worm" else 20
            r = client.post("/api/compute", json={"project": p.model_dump()}).json()
            assert r["error"] is None, (kind, beta, r)


def test_save_open_and_conflict(tmp_path):
    p = Project(name="A").model_dump()
    f = str(tmp_path / "Hand V4.0")
    saved = client.post("/api/save", json={"project": p, "path": f}).json()
    assert saved["path"].endswith("Hand V4.0.vgear")
    opened = client.post("/api/open", json={"path": saved["path"]}).json()
    assert opened["project"] == p and opened["rev"] == saved["rev"]
    time.sleep(0.02)
    store.save(Project(name="B"), tmp_path / "Hand V4.0.vgear")  # another window
    body = {"project": p, "path": saved["path"], "current": saved["path"], "rev": saved["rev"]}
    assert client.post("/api/save", json=body).status_code == 409
    assert client.post("/api/save", json={**body, "overwrite": True}).status_code == 200


def test_damaged_file(tmp_path):
    f = tmp_path / "x.vgear"
    f.write_text("{")
    assert client.post("/api/open", json={"path": str(f)}).status_code == 400


def wait():
    for _ in range(100):
        s = client.get("/api/sw/job").json()
        if not s["running"]:
            return s
        time.sleep(0.02)
    raise AssertionError("the job does not end")


def test_build_job(monkeypatch):
    def fake(p, order, report):
        report("Gear {n}: {step}", {"n": 1, "step": "Blank"})
        return sw_build.Result([sw_build.Built("a", "b", 101, 100, "1")], "c")

    monkeypatch.setattr(app_module.sw_build, "run", fake)
    body = {"project": Project().model_dump(), "folder": "", "assembly": False}
    assert client.post("/api/sw/build", json=body).status_code == 200
    s = wait()
    assert s["error"] is None and s["result"]["parts"][0]["deviation"] == pytest.approx(0.01)
    assert s["result"]["links"] == {"folder": "", "parts": {"1": "b"}, "assembly": "c"}

    def broken(p, order, report):
        raise SolidWorksError("The folder {folder} does not exist", folder="X")

    monkeypatch.setattr(app_module.sw_build, "run", broken)
    client.post("/api/sw/build", json=body)
    assert wait()["error"] == {"text": "The folder {folder} does not exist", "vars": {"folder": "X"}}

    def slow(p, order, report):
        while True:
            report("Mates", {})
            time.sleep(0.01)

    monkeypatch.setattr(app_module.sw_build, "run", slow)
    client.post("/api/sw/build", json=body)
    assert client.post("/api/sw/build", json=body).status_code == 409  # one at a time
    client.post("/api/sw/cancel", json={})
    assert wait()["error"]["text"] == "Cancelled"


def test_file_names(tmp_path):
    p = Project(name="A/B: 1")
    names = sw_build.part_names(p, design(p))
    assert names == {"1": "A-B- 1 - Gear 1", "2": "A-B- 1 - Gear 2", "assembly": "A-B- 1 - Assembly"}
    assert sw_build.free_names(tmp_path, names, set()) == names
    (tmp_path / f"{names['2']}.SLDPRT").touch()
    assert sw_build.free_names(tmp_path, names, set())["1"].endswith("(2)")
    assert sw_build.free_names(tmp_path, names, {f"{names['1']} (2).sldprt".lower()})["assembly"].endswith("(3)")


def test_an_assembly_needs_a_folder():
    with pytest.raises(SolidWorksError, match="Choose a folder"):
        sw_build.run(Project(), sw_build.Order(""))


def test_double_clicked_file_is_told_once(tmp_path):
    from vulcan_gear import app as module

    module.startup["file"] = str(tmp_path / "a.vgear")
    assert client.get("/api/state").json()["open"] == str(tmp_path / "a.vgear")
    assert client.get("/api/state").json()["open"] is None
