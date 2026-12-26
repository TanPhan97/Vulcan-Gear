"""Files for other programs: DXF, DWG, XLSX, PDF, DOCX, PNG, STL, MP4, GIF."""

from __future__ import annotations

import base64
import binascii
import tempfile
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from .drawing import Options, ViewName, section_plane, sheet, to_svg, write_dxf
from .model import Project
from .words import Lang

KINDS = {".dxf", ".dwg", ".xlsx", ".pdf", ".docx", ".png", ".stl", ".mp4", ".gif"}
# made by the window (frontend/src/video.ts): head of the data URL, place and bytes of the file's own mark
FILMS = {".mp4": ("data:video/mp4;base64,", 4, b"ftyp"), ".gif": ("data:image/gif;base64,", 0, b"GIF89a")}
written: set[str] = set()  # files of this session, the only ones the window may open


class DrawingOptions(BaseModel):
    views: list[ViewName] = ["front", "section"]
    gear: int = 0
    teeth: Literal["true", "simple"] = "true"
    angle: Literal["first", "third"] = "first"
    dims: bool = True
    table: bool = True
    hidden: bool = True
    centers: bool = True

    def options(self, p: Project, lang: Lang) -> Options:
        count = len(p.train) if p.kind == "train" else {"single": 1, "planetary": 3 + p.carrier}.get(p.kind, 2)
        gear = self.gear if 0 <= self.gear <= count else 0
        return Options(tuple(self.views), gear, self.teeth, self.angle, self.dims, self.table, self.hidden,
                       self.centers, lang)


def preview(p: Project, o: DrawingOptions, lang: Lang) -> dict[str, Any]:
    from .design import design

    d = design(p)
    options = o.options(p, lang)
    s = sheet(p, options)
    return {"svg": to_svg(s) if s.items else "", "scale": s.scale,
            "section": section_plane(d, options.gear) is not None}


def write(p: Project, path: Path, o: DrawingOptions, lang: Lang, notes: list[str], picture: str,
          handbook: bool = False) -> None:
    ext = path.suffix.lower()
    if ext not in KINDS:
        raise ValueError(f"Unknown kind of file: {path.name}")
    if not path.is_absolute() or not path.parent.is_dir():
        raise ValueError(f"The folder {path.parent} does not exist")
    # in a temporary folder first: a failure in the middle leaves the old file as it was
    with tempfile.TemporaryDirectory(prefix="vgear-") as folder:
        temp = Path(folder) / f"{path.stem}{ext}"
        if ext in (".dxf", ".dwg"):
            drawn = sheet(p, o.options(p, lang))
            if not drawn.items:
                raise ValueError("Choose at least one view")
            dxf = temp.with_suffix(".dxf")
            write_dxf(drawn, dxf, for_dwg=ext == ".dwg")
            if ext == ".dwg":
                from .sw_build import dxf_to_dwg

                dxf_to_dwg(dxf, temp)
        elif ext == ".png":
            data = png_of(picture)
            if data is None:
                raise ValueError("There is no 3D view to save")
            temp.write_bytes(data)
        elif ext == ".stl":
            data = _decode(picture, "data:model/stl;base64,")
            if data is None or len(data) < 134 or len(data) != 84 + 50 * int.from_bytes(data[80:84], "little"):
                raise ValueError("There is no mesh to save")
            temp.write_bytes(data)
        elif ext in FILMS:
            head, at, mark = FILMS[ext]
            data = _decode(picture, head)
            if data is None or data[at:at + len(mark)] != mark:
                raise ValueError("There is no video to save")
            temp.write_bytes(data)
        elif ext == ".docx" and handbook:
            from .handbook import write_docx as write_handbook

            write_handbook(temp, lang)
        elif ext == ".docx":
            from .report import build, write_docx

            write_docx(build(p, lang, notes, png_of(picture)), p, temp)
        else:
            from . import datasheet

            (datasheet.write_xlsx if ext == ".xlsx" else datasheet.write_pdf)(p, lang, temp)
        path.write_bytes(temp.read_bytes())
    written.add(str(path))


def png_of(url: str) -> bytes | None:
    data = _decode(url, "data:image/png;base64,")
    return data if data and data[:8] == b"\x89PNG\r\n\x1a\n" else None


def _decode(url: str, head: str) -> bytes | None:
    if not url.startswith(head):
        return None
    try:
        return base64.b64decode(url[len(head):], validate=True)
    except (binascii.Error, ValueError):
        return None
