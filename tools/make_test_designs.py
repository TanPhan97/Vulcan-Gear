"""Writes frontend/src/testdata: designs.json, designs of the backend for the tests of the 3D preview,
and project.json, a new project.

Run it after a change of design.py: uv run python tools/make_test_designs.py"""

import json
from pathlib import Path

from vulcan_gear.design import design, to_dict
from vulcan_gear.model import GearSpec, Load, Project, TrainGear

G = GearSpec
CASES = {
    "spur": Project(gear1=G(teeth=12, bore=4), gear2=G(teeth=20, bore=6, bore_type="keyway")),
    "helical": Project(helix_angle=20, gear1=G(teeth=12, bore=4, bore_type="dcut", hub_diameter=9, hub_length=5),
                       gear2=G(teeth=17, bore=6)),
    "internal": Project(kind="internal", helix_angle=15, gear1=G(teeth=12, bore=4), gear2=G(teeth=36)),
    "rack": Project(kind="rack", helix_angle=15, gear1=G(teeth=12, bore=4), gear2=G(teeth=10)),
    "herringbone": Project(helix_angle=25, herringbone=True, load=Load(on=True), thick_upper=-20, thick_lower=-50,
                           gear1=G(teeth=12, bore=4, chamfer=0.4, bore_type="keyway", key=True),
                           gear2=G(teeth=30, bore=6, chamfer=0.5, holes=5, hole_diameter=5, hub_diameter=10,
                                   hub_length=3)),
    "planetary": Project(kind="planetary", gear1=G(teeth=12, bore=4), gear2=G(teeth=12, bore=4, chamfer=0.3),
                         gear3=G(rim=3, chamfer=0.3)),
    "train": Project(kind="train", train=[
        TrainGear(teeth=12, bore=4, link="free", name="Input"), TrainGear(teeth=20, to=1),
        TrainGear(teeth=12, bore=4, link="shaft", to=2, z=10), TrainGear(teeth=36, shape="internal", to=3, angle=90)]),
    "worm": Project(kind="worm", gear1=G(teeth=2, width=24, bore=3), gear2=G(teeth=30, chamfer=0.3)),
    "bevel": Project(kind="bevel", gear1=G(teeth=16, width=5, bore=4, bore_type="keyway", key=True, hub_diameter=8,
                                           hub_length=4), gear2=G(teeth=24, bore=6)),
    "spiral": Project(kind="bevel", helix_angle=35, gear1=G(teeth=16, width=5, bore=4), gear2=G(teeth=24, bore=6)),
    "throated": Project(kind="worm", throated=True, gear1=G(teeth=2, width=24, bore=3),
                        gear2=G(teeth=30, width=8, hub_diameter=12, hub_length=3, color="#3388cc")),
    "carrier": Project(kind="planetary", carrier=True, gear1=G(teeth=12, bore=4), gear2=G(teeth=12, bore=4),
                       gear4=G(width=3, bore=5, hub_diameter=10, hub_length=3)),
    "belt": Project(kind="belt", gear1=G(teeth=16, width=7, bore=4, flange="both", hub_diameter=9, hub_length=5),
                    gear2=G(teeth=30, width=7, flange="front", holes=4, hole_diameter=3)),
    "chain": Project(kind="chain", chain="06b", gear1=G(teeth=13, bore=8, hub_diameter=20, hub_length=8),
                     gear2=G(teeth=19, bore=10, bore_type="keyway")),
    "spline": Project(kind="spline", module=1, spline_diameter=16, backlash=0.05,
                      gear1=G(width=20, bore_type="none"), gear2=G(width=10, rim=4)),
}

out = Path(__file__).parents[1] / "frontend/src/testdata/designs.json"
data = {k: to_dict(design(p)) for k, p in CASES.items()}
out.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8", newline="\n")
print(out, out.stat().st_size)
out.with_name("project.json").write_text(Project().model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
