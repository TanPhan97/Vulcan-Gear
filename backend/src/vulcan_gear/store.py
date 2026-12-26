""".vgear project file (JSON, atomic write) and its version history."""

from __future__ import annotations

from pathlib import Path

from . import paths
from .backup import Backup
from .fileio import write_atomic
from .model import Project

EXT = ".vgear"
backup = Backup("Vulcan Gear", paths.CACHE_DIR)  # version history + recovery copies


def with_ext(path: str | Path) -> Path:
    """Adds the extension unless it is there. "Hand V4.0" becomes "Hand V4.0.vgear"."""
    path = Path(path)
    return path if path.suffix.lower() == EXT else path.with_name(path.name + EXT)


def save(project: Project, path: Path) -> None:
    write_atomic(path, project.model_dump_json(indent=1))
    backup.version(path)


def load(path: str | Path) -> Project:
    """An opened project gets into the version history, a backup copy does not."""
    try:
        project = Project.model_validate_json(Path(path).read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"Not a valid {EXT} project: {path}") from e
    if not backup.owns(path):
        backup.version(path)
    return project
