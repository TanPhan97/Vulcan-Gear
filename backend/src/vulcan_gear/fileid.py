"""Identity of a file on disk."""

from __future__ import annotations

from pathlib import Path


def cache_key(path: str | Path) -> tuple[str, float]:
    """Key for data read from a CAD file; changes when the file is written again."""
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"File not found: {p}")
    return str(p.resolve()), p.stat().st_mtime


def revision(path: str | Path) -> str | None:
    """Changes whenever the file is written; None when there is no file."""
    try:
        return str(Path(path).stat().st_mtime_ns)
    except OSError:
        return None
