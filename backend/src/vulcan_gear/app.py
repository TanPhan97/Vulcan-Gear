"""FastAPI backend, bound to 127.0.0.1. The page holds the project; the server calculates, reads and
writes files and talks to SOLIDWORKS.

Only pages of this computer may use it (localweb.protect), and every non-GET API call must be JSON:
another site can only send JSON after a CORS preflight, which this server never grants.
"""

from __future__ import annotations

import contextlib
import os
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import (
    __version__,
    addin,
    backup_api,
    dialogs,
    export,
    handbook,
    localweb,
    measured,
    paths,
    store,
    strength,
    sw_build,
    sw_link,
)
from .design import design, to_dict, view_detail
from .fileid import revision
from .jobs import job
from .model import Project
from .tooth import GearError
from .words import Lang, w

app = FastAPI(title="Vulcan Gear", version=__version__)
app.include_router(backup_api.router(store.backup, store.EXT))


@app.middleware("http")
async def json_only(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
        ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return JSONResponse({"detail": "JSON requests only"}, status_code=415)
    return await call_next(request)


localweb.protect(app)


@app.exception_handler(RequestValidationError)
async def invalid(_request: Request, e: RequestValidationError) -> JSONResponse:
    """One readable line instead of a list."""
    first = e.errors()[0]
    where = ".".join(str(p) for p in first["loc"] if p not in ("body", "project"))
    return JSONResponse({"detail": f"{where}: {first['msg']}"}, status_code=422)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


# what the program was started with; the page asks once
startup: dict[str, Any] = {"file": None, "solidworks": False}


@app.get("/api/state")
def state() -> dict[str, Any]:
    materials = [{"key": k, "name": {"en": w(f"m_{k}", "en"), "vi": w(f"m_{k}", "vi")}, "plastic": m.life == "plastic",
                  "sh": m.sh, "sf": m.sf, "e": m.e, "estimate": m.estimate} for k, m in strength.MATERIALS.items()]
    opened, active = startup["file"], startup["solidworks"]
    startup.update(file=None, solidworks=False)
    return {"desktop": dialogs.available(), "project": Project().model_dump(), "materials": materials, "open": opened,
            "solidworks": active}


class ProjectBody(BaseModel):
    project: Project


class ComputeBody(ProjectBody):
    detail: int = Field(0, ge=0, le=4)  # 0 = as fine as the 3D view needs


@app.post("/api/compute")
def compute(body: ComputeBody) -> dict[str, Any]:
    """Numbers that make no gear are a normal answer while the user is typing."""
    try:
        return {"error": None, "design": to_dict(design(body.project, body.detail or view_detail(body.project)))}
    except GearError as e:
        return {"error": {"text": e.text, "vars": e.vars}, "design": None}


@app.post("/api/suggest")
def suggest(body: ProjectBody) -> dict[str, float | None]:
    """The smallest standard module that carries the load."""
    try:
        return {"module": strength.smallest_module(body.project)}
    except GearError:
        return {"module": None}


class MeasuredBody(ProjectBody):
    gear: int = 1
    values: measured.Measured = measured.Measured()


@app.post("/api/measured")
def check_measurements(body: MeasuredBody) -> dict[str, Any]:
    """What a made gear lacks, from its measurements."""
    try:
        return {"error": None, "result": measured.check(body.project, body.gear, body.values)}
    except GearError as e:
        return {"error": {"text": e.text, "vars": e.vars}, "result": None}


# --- drawing, data sheet, report -----------------------------------------------------------------

class DrawingBody(ProjectBody):
    options: export.DrawingOptions = export.DrawingOptions()
    lang: Lang = "en"


@app.post("/api/drawing")
def drawing(body: DrawingBody) -> dict[str, Any]:
    try:
        return {"error": None, **export.preview(body.project, body.options, body.lang)}
    except GearError as e:
        return {"error": {"text": e.text, "vars": e.vars}}


class PreviewBody(ProjectBody):
    what: Literal["report", "sheet"]
    lang: Lang = "en"
    notes: list[str] = []
    picture: str = ""


@app.post("/api/preview")
def preview(body: PreviewBody) -> dict[str, Any]:
    """The report or the data sheet as HTML."""
    from .preview import report_html, sheet_html

    try:
        if body.what == "sheet":
            return {"error": None, "html": sheet_html(body.project, body.lang)}
        picture = export.png_of(body.picture)
        return {"error": None, "html": report_html(body.project, body.lang, body.notes, picture)}
    except GearError as e:
        return {"error": {"text": e.text, "vars": e.vars}, "html": ""}


class ExportBody(DrawingBody):
    path: str
    overwrite: bool = False  # the Windows dialog has asked
    notes: list[str] = []  # warnings of the design in the language of the window
    picture: str = ""  # data URL: the 3D view as PNG, the STL of a part, or a video
    handbook: bool = False  # the whole handbook as DOCX


@app.post("/api/export")
def export_file(body: ExportBody) -> dict[str, Any]:
    """The extension says what is written: dxf, dwg, xlsx, pdf, docx, png, stl, mp4 or gif."""
    path = Path(body.path)
    if path.exists() and not body.overwrite:
        return {"error": None, "path": None, "exists": path.name}
    try:
        export.write(body.project, path, body.options, body.lang, body.notes, body.picture, body.handbook)
    except (GearError, sw_link.SolidWorksError) as e:
        return {"error": {"text": e.text, "vars": e.vars}, "path": None}
    except PermissionError as e:
        raise HTTPException(400, f"Cannot write {path.name}: it is open in another program or write-protected") from e
    except (OSError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
    return {"error": None, "path": str(path)}


class ShowBody(BaseModel):
    path: str


@app.post("/api/show")
def show_file(body: ShowBody) -> dict[str, bool]:
    """Opens a file that this program has just written, with the program Windows has for it."""
    if body.path not in export.written or not Path(body.path).is_file():
        raise HTTPException(404, "This file was not written here")
    os.startfile(body.path)
    return {"ok": True}


# --- handbook ------------------------------------------------------------------------------------

@app.get("/api/handbook")
def handbook_contents(lang: Lang = "en") -> list[dict[str, Any]]:
    return handbook.contents(lang)


@app.get("/api/handbook/{key}")
def handbook_chapter(key: str, lang: Lang = "en") -> dict[str, str]:
    from .preview import blocks_html

    try:
        return {"html": blocks_html(handbook.chapter(key, lang).blocks)}
    except KeyError as e:
        raise HTTPException(404, "No such chapter") from e


@app.get("/api/handbook/{key}/example")
def handbook_example(key: str, lang: Lang = "en") -> dict[str, Any]:
    if key not in handbook.SAMPLES:
        raise HTTPException(404, "No such example")
    return handbook.example(key, lang).model_dump()


# --- files ---------------------------------------------------------------------------------------

class OpenBody(BaseModel):
    path: str
    source: str | None = None  # of a backup copy: the project file it belongs to


@app.post("/api/open")
def open_project(body: OpenBody) -> dict[str, Any]:
    """An earlier version or a recovery copy opens without a path, as an unsaved project."""
    rev = revision(body.path)  # before reading: a later change is a conflict
    try:
        project = store.load(body.path)
    except (OSError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
    if store.backup.owns(body.path):
        return {"project": project.model_dump(), "path": None, "restored": body.source, "rev": None}
    return {"project": project.model_dump(), "path": body.path, "restored": None, "rev": rev}


class SaveBody(ProjectBody):
    path: str
    current: str | None = None  # the file that is open, and its revision when it was read
    rev: str | None = None
    overwrite: bool = False


@app.post("/api/save")
def save_project(body: SaveBody) -> dict[str, Any]:
    """409: the open file was changed outside this window. Whatever is replaced unseen stays in the
    version history."""
    dest = store.with_ext(body.path)
    if store.backup.owns(dest):
        raise HTTPException(400, "This folder is for backups, choose another one")
    on_disk = revision(dest)
    ours = bool(body.current) and os.path.normcase(body.current or "") == os.path.normcase(dest)
    if on_disk and not (ours and on_disk == body.rev):
        if ours and not body.overwrite:
            raise HTTPException(409, f"{dest.name} was changed outside this window")
        store.backup.version(dest)
        store.backup.flush(2.0)
    try:
        store.save(body.project, dest)
    except PermissionError as e:
        raise HTTPException(400, f"Cannot write {dest.name}: it is open in another program or write-protected") from e
    except OSError as e:
        raise HTTPException(400, str(e)) from e
    return {"path": str(dest), "rev": revision(dest)}


class DialogBody(BaseModel):
    folder: str = ""  # where it starts; "" = where Windows was last
    name: str = ""
    ext: Literal["", "dxf", "dwg", "xlsx", "pdf", "docx", "png", "stl", "mp4", "gif"] = ""  # for "export"


@app.post("/api/dialog/{kind}")
def dialog(kind: Literal["open_project", "save_project", "folder", "export"],
           body: DialogBody) -> dict[str, str | None]:
    if not dialogs.available():
        raise HTTPException(409, "No native dialogs in web mode - type a path instead")
    types = (f"Vulcan Gear project (*{store.EXT})",)
    if kind == "folder":
        return {"path": dialogs.open_folder(body.folder)}
    if kind == "export":
        ext = body.ext or "dxf"
        path = dialogs.save_file(f"{body.name or 'Gear'}.{ext}", (f"{ext.upper()} (*.{ext})",), body.folder)
        return {"path": path and (path if path.lower().endswith(f".{ext}") else f"{path}.{ext}")}
    if kind == "open_project":
        return {"path": dialogs.open_file(types, body.folder)}
    return {"path": dialogs.save_file(store.with_ext(body.name or "Gear pair").name, types, body.folder)}


# --- SOLIDWORKS ----------------------------------------------------------------------------------

_panel = {"tried": False}


@app.get("/api/sw/status")
def sw_status() -> dict[str, Any]:
    """The first look at a running SOLIDWORKS also brings the panel into its Task Pane, if that is switched on."""
    s = sw_link.status()
    ready = bool(s["running"] and s["supported"] and s["version"])
    if not s["busy"]:
        if ready and not _panel["tried"] and addin.installed():
            with contextlib.suppress(sw_link.SolidWorksError), sw_link.session(start=False) as sw:
                addin.attach(sw)
        _panel["tried"] = ready
    return s


@app.post("/api/sw/open")
def sw_open() -> dict[str, Any]:
    """The project that the document in front carries."""
    try:
        with sw_link.session(start=False) as sw:
            return {"error": None, "project": sw_build.read_project(sw).model_dump()}
    except sw_link.SolidWorksError as e:
        return {"error": {"text": e.text, "vars": e.vars}, "project": None}


@app.get("/api/sw/addin")
def addin_state() -> dict[str, bool]:
    return {"available": addin.available(), "on": addin.installed()}


class AddinBody(BaseModel):
    on: bool
    lang: Lang = "en"


@app.post("/api/sw/addin")
def addin_switch(body: AddinBody) -> dict[str, bool]:
    """Also at once in a running SOLIDWORKS."""
    try:
        addin.switch(body.on, body.lang)
    except OSError as e:
        raise HTTPException(400, f"The add-in could not be switched: {e}") from e
    if sw_link.status()["running"]:
        try:
            with sw_link.session(start=False) as sw:
                (addin.attach if body.on else addin.detach)(sw)
        except sw_link.SolidWorksError:
            pass  # busy: with the next build
    return addin_state()


class BuildBody(ProjectBody):
    folder: str = ""
    gears: list[int] = []  # empty: all
    assembly: bool = True
    keys: bool = True
    loop: bool = True
    moving: bool = False  # the belt or chain follows the wheels; a heavier assembly
    update: bool = False  # into the files of project.links
    step: bool = False


@app.post("/api/sw/build")
def sw_start(body: BuildBody) -> dict[str, Any]:
    order = sw_build.Order(body.folder, tuple(body.gears), body.assembly, body.keys, body.loop, body.moving,
                           body.update, body.step)
    if not job.start(lambda report: sw_build.run(body.project, order, report)):
        raise HTTPException(409, "SOLIDWORKS is still working on the last request")
    return job.state


@app.get("/api/sw/job")
def sw_job() -> dict[str, Any]:
    return job.state


@app.post("/api/sw/cancel")
def sw_cancel() -> dict[str, bool]:
    job.cancel()
    return {"ok": True}


if (Path(paths.DIST) / "index.html").is_file():
    app.mount("/", StaticFiles(directory=paths.DIST, html=True), name="ui")
