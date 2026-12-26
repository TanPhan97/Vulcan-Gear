"""The tools of the MCP server, called directly; one test goes through the server."""

import asyncio

import pytest

from vulcan_gear import mcp_server, sw_link
from vulcan_gear.jobs import job
from vulcan_gear.mcp_server import GearTools, build_server

T = GearTools()
PAIR = {"module": 2, "gear1": {"teeth": 18}, "gear2": {"teeth": 36}}


def test_options_name_every_field():
    o = T.list_options()
    assert "htd-5m" in o["belts"] and "08b" in o["chains"] and "c45" in " ".join(o["materials"]).lower()
    assert o["gear"]["teeth"]["min"] >= 1 and "torque" in o["load"]
    assert "id" not in o["project"] and "links" not in o["project"]


def test_calculate():
    r = T.calculate(PAIR)
    assert r["meshes"][0]["a"] == pytest.approx(54) and [g["d"] for g in r["gears"]] == pytest.approx([36, 72])
    assert "error" in T.calculate({"kind": "internal", "gear1": {"teeth": 40}, "gear2": {"teeth": 20}})
    with pytest.raises(ValueError, match="gear1.tooth"):
        T.calculate({"gear1": {"tooth": 18}})
    with pytest.raises(ValueError, match="teeth"):
        T.calculate({"gear1": {"teeth": -3}})


def test_a_project_from_file_to_file(tmp_path):
    file = tmp_path / "pair.vgear"
    assert T.create_project(str(file), PAIR)["path"] == str(file)
    with pytest.raises(ValueError, match="exists already"):
        T.create_project(str(file), PAIR)
    T.change_project(str(file), {"gear1": {"shift": 0.3}})
    p = T.get_project(str(file))["project"]
    assert p["gear1"]["shift"] == 0.3 and p["gear1"]["teeth"] == 18 and p["name"] == "pair"
    out = tmp_path / "pair.dxf"
    assert T.export_file(str(file), str(out))["bytes"] > 1000
    with pytest.raises(ValueError, match="exists already"):
        T.export_file(str(file), str(out))
    with pytest.raises(ValueError, match="3D view"):
        T.export_file(str(file), str(tmp_path / "pair.stl"))
    with pytest.raises(ValueError, match="full path"):
        T.get_project("pair.vgear")
    with pytest.raises(ValueError, match="no file"):
        T.get_project(str(tmp_path / "other.vgear"))


def test_build_runs_as_a_job(tmp_path, monkeypatch):
    file = tmp_path / "pair.vgear"
    T.create_project(str(file), PAIR)

    def fail(_p, order, report):
        assert order.folder == str(tmp_path) and order.loop
        report("Gear {n}: {step}", {"n": 1, "step": "Blank"})
        raise sw_link.SolidWorksError("SOLIDWORKS could not open {path}", path="x")

    monkeypatch.setattr(mcp_server, "run", fail)
    r = T.build(str(file), str(tmp_path))
    assert r == {"running": False, "error": "SOLIDWORKS could not open x"}
    assert not job.state["running"]
    with pytest.raises(ValueError, match="does not exist"):
        T.build(str(file), str(tmp_path / "none"))


def test_the_server_tells_what_is_wrong():
    from mcp.server.mcpserver.exceptions import ToolError

    srv = build_server()
    assert len(asyncio.run(srv.list_tools())) == 12
    with pytest.raises(ToolError, match="Unknown fields: nothing"):
        asyncio.run(srv.call_tool("calculate", {"values": {"nothing": 1}}))
