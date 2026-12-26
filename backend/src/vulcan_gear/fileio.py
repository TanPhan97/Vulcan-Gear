"""Safe replacement of files that the app writes.

The same file in Vulcan Instruct, Studio, Promap and Diagram; change all copies together."""

from __future__ import annotations

import contextlib
import os
import tempfile
import time
from pathlib import Path


def write_atomic(path: Path, data: str | bytes) -> None:
    """Replace the content of `path`. Whatever happens meanwhile, the old or the new file is there.

    The new file is on disk before the old one goes (power failure). A virus scanner or a sync
    client that holds the old file for a moment is waited for."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data.encode("utf-8") if isinstance(data, str) else data)
            f.flush()
            os.fsync(f.fileno())
        for wait in (0.1, 0.2, 0.4, 0.8, None):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if wait is None:
                    raise
                time.sleep(wait)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
