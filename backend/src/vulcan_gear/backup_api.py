"""HTTP API of backup.py for the web apps: settings, version history and recovery copies.

Opening a version or a recovery copy is not here: the page opens the file with the project API of
the app, which treats a file inside the backup folders as an unsaved copy (``Backup.owns``).
The page uses it through frontend/src/backup. The same file in Vulcan Instruct, Studio and Promap;
change all copies together.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .backup import Backup, FolderError


class SettingsReq(BaseModel):
    autosave: bool | None = None
    minutes: int | None = None
    versions: bool | None = None
    keep: int | None = None
    folder: str | None = None


class DocReq(BaseModel):
    doc: str


class AutosaveReq(DocReq):
    name: str
    source: str | None = None
    content: dict


class CopyReq(BaseModel):
    id: str


def _write_json(path: Path, content: dict) -> None:
    path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")


def router(
    backup: Backup, suffix: str, write: Callable[[Path, dict], object] = _write_json
) -> APIRouter:
    """`write(path, content)` stores what the page sends as a recovery copy, a `suffix` file."""
    r = APIRouter(prefix="/api/backup")

    @r.get("")
    def status() -> dict:
        return backup.status()

    @r.put("")
    def change(req: SettingsReq) -> dict:
        try:
            backup.update(**req.model_dump(exclude_none=True))
        except FolderError as e:
            raise HTTPException(400, f"folder-{e.code}: {e}") from e
        except OSError as e:
            raise HTTPException(500, f"settings: {e}") from e
        return backup.status()

    @r.post("/open-folder")
    def open_folder() -> dict:
        root = backup.root()
        try:
            root.mkdir(parents=True, exist_ok=True)
            if hasattr(os, "startfile"):
                os.startfile(root)
        except OSError as e:
            raise HTTPException(400, f"folder-write: {e}") from e
        return {"path": str(root)}

    @r.get("/files")
    def files() -> list[dict]:
        return backup.projects()

    @r.get("/files/{key}")
    def versions(key: str) -> list[dict]:
        return [v.to_dict() for v in backup.versions_of(key)]

    @r.post("/recovery")
    def recovery() -> list[dict]:
        """The page starts: work that a crashed app, or the page before this one, left behind."""
        backup.abandon()
        return backup.recoverable()

    @r.post("/recovery/discard")
    def discard(req: CopyReq) -> dict:
        backup.discard(req.id)
        return {"ok": True}

    @r.post("/autosave")
    def autosave(req: AutosaveReq) -> dict:
        path = backup.autosave(
            req.doc, req.name, req.source, suffix, lambda p: write(p, req.content)
        )
        return {"saved": path is not None}

    @r.post("/autosave/drop")
    def drop(req: DocReq) -> dict:
        backup.drop(req.doc)
        return {"ok": True}

    return r
