"""MCP server `vulcan-gear mcp`: an assistant designs gears in .vgear files, exports them and builds them in
SOLIDWORKS. It works on the files, the window need not be open. `GearTools` holds the logic (tests need no MCP).
"""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from . import export, store, strength, sw_link
from .design import brief, design
from .drives import BELTS, CHAINS
from .fileid import revision
from .jobs import job
from .model import GearSpec, Load, Project, TrainGear
from .sw_build import Order, run
from .tooth import GearError
from .words import Lang

INSTRUCTIONS = """\
Vulcan Gear designs involute gears and other drive elements and builds them as native SOLIDWORKS parts.
A project is a .vgear file with one design: a kind (see list_options), the tooth system and one block of
numbers per wheel (gear1, gear2...). Lengths in mm, angles in degrees, torque in N m, speed in rpm.
Usual way: list_options -> create_project -> read the issues -> change_project until no error is left ->
export_file and/or build_in_solidworks -> get_build. calculate tries numbers without writing a file.
The strength check is an estimate according to ISO 6336 and does not replace a check by an engineer; say so.
Only the MXL and XL grooves follow a standard (ISO 5294, today ISO 19347), the others catalogues: advise a test print.
If the project is open in the Vulcan Gear window, the window asks which version to keep when it saves:
tell the user to open the file again.
build_in_solidworks makes new files in the folder and never overwrites; ask the user before starting it.
"""


def _fields(model: type[BaseModel], skip: tuple[str, ...] = ()) -> dict[str, Any]:
    out = {}
    for name, f in model.model_json_schema()["properties"].items():
        if name in skip or "$ref" in f or f.get("type") in ("array", "object"):
            continue
        rules = {"minimum": "min", "exclusiveMinimum": "above", "maximum": "max", "enum": "one of"}
        out[name] = {"default": f.get("default")} | {short: f[k] for k, short in rules.items() if k in f}
    return out


def _unknown(model: type[BaseModel], values: dict[str, Any], where: str = "") -> list[str]:
    """Names that the model would drop without a word."""
    inner = {"gear1": GearSpec, "gear2": GearSpec, "gear3": GearSpec, "gear4": GearSpec, "load": Load}
    bad = []
    for k, v in values.items():
        if k not in model.model_fields or (model is Project and k in ("id", "links")):
            bad.append(where + k)
        elif model is Project and k in inner and isinstance(v, dict):
            bad += _unknown(inner[k], v, f"{k}.")
        elif model is Project and k == "train" and isinstance(v, list):
            for i, g in enumerate(v):
                bad += _unknown(TrainGear, g, f"train[{i}].") if isinstance(g, dict) else []
    return bad


def _merged(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    return old | {k: _merged(old[k], v) if isinstance(v, dict) and isinstance(old.get(k), dict) else v
                  for k, v in new.items()}


class GearTools:
    def _path(self, path: str) -> Path:
        p = store.with_ext(path)
        if not p.is_absolute():
            raise ValueError("Give the full path of the .vgear file")
        return p

    def _load(self, path: str) -> tuple[Project, Path, str | None]:
        p = self._path(path)
        if not p.is_file():
            raise ValueError(f"There is no file {p}")
        rev = revision(p)
        return store.load(p), p, rev

    @staticmethod
    def _project(base: Project, values: dict[str, Any]) -> Project:
        if bad := _unknown(Project, values):
            raise ValueError(f"Unknown fields: {', '.join(bad)}. list_options names them")
        try:
            return Project.model_validate(_merged(base.model_dump(), values))
        except ValidationError as e:
            raise ValueError("; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:8])) from e

    @staticmethod
    def _results(p: Project) -> dict[str, Any]:
        """A design that is impossible is an answer, not a failure: the numbers have to change."""
        try:
            return brief(design(p))
        except GearError as e:
            return {"error": str(e)}

    def list_options(self) -> dict[str, Any]:
        return {
            "kinds": {
                "single": "one spur or helical gear", "external": "pair", "internal": "pinion and ring gear",
                "rack": "gear and rack (gear2)", "planetary": "sun, planets, ring; carrier=true adds a carrier (gear4)",
                "train": "free set of up to 24 gears in the list train", "worm": "worm (gear1) and wheel; throated",
                "bevel": "straight, or spiral with helix_angle", "belt": "timing belt and two pulleys",
                "chain": "roller chain and two sprockets", "spline": "DIN 5480 shaft and hub",
            },
            "belts": list(BELTS), "chains": list(CHAINS),
            "materials": {k: {"plastic": m.life == "plastic", "sigma_H_lim": m.sh, "sigma_F_lim": m.sf, "E": m.e,
                              "estimate": m.estimate} for k, m in strength.MATERIALS.items()},
            "project": _fields(Project, ("id", "links")),
            "gear": _fields(GearSpec), "train_gear": {k: v for k, v in _fields(TrainGear).items()
                                                      if k not in GearSpec.model_fields},
            "load": _fields(Load),
            "notes": "0 often means: usual value. Gears are the objects gear1..gear4, the load the object load. "
                     "load.spectrum is a list of up to 12 levels {torque %, speed %, share of the time} for a load "
                     "that changes; empty: always the same.",
        }

    def calculate(self, values: dict[str, Any]) -> dict[str, Any]:
        return self._results(self._project(Project(), values))

    def create_project(self, path: str, values: dict[str, Any]) -> dict[str, Any]:
        file = self._path(path)
        if file.exists():
            raise ValueError(f"{file} exists already: use change_project or another name")
        if not file.parent.is_dir():
            raise ValueError(f"The folder {file.parent} does not exist")
        p = self._project(Project(name=file.stem[:100]), values)
        store.save(p, file)
        return {"path": str(file), **self._results(p)}

    def get_project(self, path: str) -> dict[str, Any]:
        p, file, _ = self._load(path)
        data = p.model_dump(exclude={"id"})
        if p.kind != "train":
            data.pop("train")
        return {"path": str(file), "project": data, "results": self._results(p)}

    def change_project(self, path: str, values: dict[str, Any]) -> dict[str, Any]:
        old, file, rev = self._load(path)
        p = self._project(old, values)
        if revision(file) != rev:
            raise ValueError(f"{file.name} was saved by somebody else just now: try again")
        store.save(p, file)
        return {"path": str(file), **self._results(p)}

    def suggest_module(self, path: str) -> dict[str, Any]:
        p, _, _ = self._load(path)
        try:
            return {"module": strength.smallest_module(p)}
        except GearError as e:
            return {"module": None, "error": str(e)}

    def export_file(self, path: str, target: str, lang: Lang = "en", views: list[str] | None = None, gear: int = 0,
                    overwrite: bool = False) -> dict[str, Any]:
        p, _, _ = self._load(path)
        file = Path(target)
        if file.suffix.lower() in (".png", ".stl", ".mp4", ".gif"):
            raise ValueError("Pictures, videos and STL come from the 3D view of the window")
        if file.exists() and not overwrite:
            raise ValueError(f"{file} exists already: ask the user before setting overwrite")
        o = export.DrawingOptions(gear=gear, **({"views": views} if views else {}))
        issues = self._results(p).get("issues", [])
        export.write(p, file, o, lang, [i["text"] for i in issues], "")
        return {"path": str(file), "bytes": file.stat().st_size}

    def solidworks_status(self) -> dict[str, Any]:
        return sw_link.status()

    def build(self, path: str, folder: str, assembly: bool = True, step: bool = False,
              moving: bool = False) -> dict[str, Any]:
        p, _, _ = self._load(path)
        target = Path(folder)
        if not target.is_absolute() or not target.is_dir():
            raise ValueError(f"The folder {folder} does not exist")
        if any(i["level"] == "error" for i in self._results(p).get("issues", [])):
            raise ValueError("The design has errors: correct them first")
        order = Order(str(target), assembly=assembly, step=step, moving=moving)
        if not job.start(lambda report: run(p, order, report)):
            raise ValueError("SOLIDWORKS is still working on the last request")
        return self.get_build(20)

    def get_build(self, wait_s: float = 30) -> dict[str, Any]:
        end = time.monotonic() + min(max(wait_s, 0), 50)
        while job.state["running"] and time.monotonic() < end:
            time.sleep(0.2)
        s = job.state
        out: dict[str, Any] = {"running": s["running"]}
        if s["running"] and s["step"]:
            out["step"] = s["step"]["text"].format(**s["step"]["vars"])
        if s["error"]:
            out["error"] = s["error"]["text"].format(**s["error"]["vars"])
        if s["result"]:
            out |= {"assembly": s["result"]["assembly"], "warnings": s["result"]["warnings"],
                    "parts": [{"path": b["path"], "volume_mm3": round(b["volume"], 2),
                               "deviation": round(b["deviation"], 6)} for b in s["result"]["parts"]]}
        return out

    def cancel_build(self) -> dict[str, bool]:
        job.cancel()
        return {"ok": True}

    def read_from_solidworks(self, path: str) -> dict[str, Any]:
        from .sw_build import read_project

        file = self._path(path)
        if file.exists():
            raise ValueError(f"{file} exists already")
        with sw_link.session(start=False) as app:
            p = read_project(app)
        store.save(p, file)
        return {"path": str(file), **self._results(p)}


def build_server(tools: GearTools | None = None) -> Any:
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    t = tools or GearTools()
    srv = MCPServer("vulcan-gear", instructions=INSTRUCTIONS)

    def tool(f: Callable[..., Any]) -> Callable[..., Any]:
        """The assistant only gets to read the text of a ToolError."""

        @functools.wraps(f)
        def safe(*args: Any, **kwargs: Any) -> Any:
            try:
                return f(*args, **kwargs)
            except (ValueError, OSError, GearError, sw_link.SolidWorksError) as e:
                raise ToolError(str(e)) from e

        return srv.tool()(safe)

    @tool
    def list_options() -> dict:
        """Kinds of drives, belts, chains, materials, and every field with its default and limits."""
        return t.list_options()

    @tool
    def calculate(values: dict) -> dict:
        """Dimensions, checks and strength for these project fields, without a file. Example:
        {"kind": "external", "module": 1.5, "gear1": {"teeth": 18, "width": 10}, "gear2": {"teeth": 45}}."""
        return t.calculate(values)

    @tool
    def create_project(path: str, values: dict) -> dict:
        """New .vgear file (full path) from project fields; what is left out gets its default. Returns the results."""
        return t.create_project(path, values)

    @tool
    def get_project(path: str) -> dict:
        """All fields of a .vgear file and its results: dimensions, contact ratios, strength, issues."""
        return t.get_project(path)

    @tool
    def change_project(path: str, values: dict) -> dict:
        """Change only the given fields, e.g. {"module": 2, "gear1": {"shift": 0.3}}; `train` is replaced as a
        whole. The version before stays in the backups of Vulcan Gear."""
        return t.change_project(path, values)

    @tool
    def suggest_module(path: str) -> dict:
        """Smallest standard module that carries the load of the project (load.on has to be true)."""
        return t.suggest_module(path)

    @tool
    def export_file(path: str, target: str, lang: Lang = "en", views: list[str] | None = None, gear: int = 0,
                    overwrite: bool = False) -> dict:
        """Write a drawing (.dxf, .dwg), a data sheet (.xlsx, .pdf) or the calculation report (.docx); the
        extension of target decides. views: front, back, left, right, top, bottom, section; gear: 0 = the set."""
        return t.export_file(path, target, lang, views, gear, overwrite)

    @tool
    def solidworks_status() -> dict:
        """Which SOLIDWORKS is installed, running or busy. Starts nothing."""
        return t.solidworks_status()

    @tool
    def build_in_solidworks(path: str, folder: str, assembly: bool = True, step: bool = False,
                            moving: bool = False) -> dict:
        """Build native parts (and the assembly with mates) into an existing folder; starts SOLIDWORKS if needed.
        Ask the user first. moving: the belt or chain consists of single teeth or links that follow the wheels;
        the assembly is heavier. Returns after 20 s at most; go on with get_build."""
        return t.build(path, folder, assembly, step, moving)

    @tool
    def get_build(wait_s: float = 30) -> dict:
        """State of the build: current step, or files, volumes against the calculation, warnings, error."""
        return t.get_build(wait_s)

    @tool
    def cancel_build() -> dict:
        """Stop the build before its next step."""
        return t.cancel_build()

    @tool
    def read_from_solidworks(path: str) -> dict:
        """Save the project that the part or assembly in front of SOLIDWORKS carries as a new .vgear file."""
        return t.read_from_solidworks(path)

    @srv.prompt()
    def size_a_gear_pair(torque: str, speed: str, ratio: str) -> str:
        """Find a gear pair for a load."""
        return (f"Design a gear pair for {torque} N m and {speed} rpm at the pinion, ratio {ratio}. Read list_options. "
                "Compare 3 variants with calculate (table: teeth, module, width, material, centre distance, S_H, S_F, "
                "contact ratio), name the assumptions, and create the project only when the user has chosen one.")

    return srv


def run_stdio() -> None:
    build_server().run("stdio")


__all__ = ["GearTools", "build_server", "run_stdio"]
