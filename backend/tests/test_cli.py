import json

from typer.testing import CliRunner

from vulcan_gear import store
from vulcan_gear.cli import app
from vulcan_gear.model import Project


def test_calc(tmp_path):
    store.save(Project(gear1={"teeth": 8, "bore": 2}), tmp_path / "a.vgear")
    r = CliRunner().invoke(app, ["calc", str(tmp_path / "a.vgear")])
    out = json.loads(r.stdout)
    assert out["meshes"][0]["a"] == 24 and any("Undercut" in i["text"] for i in out["issues"])
