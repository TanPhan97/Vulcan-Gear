"""Native file dialogs (desktop mode only; web mode has no window -> `available()` False)."""

from __future__ import annotations

import os
import re
from typing import Any

_window: Any = None


def set_window(window: Any) -> None:
    global _window
    _window = window


def available() -> bool:
    return _window is not None


def _kind(name: str) -> Any:
    import webview

    fd = getattr(webview, "FileDialog", None)
    return getattr(fd, name) if fd is not None else getattr(webview, f"{name}_DIALOG")


def _first(result: Any) -> str | None:
    if not result:
        return None
    return result if isinstance(result, str) else str(result[0])


def _folder(path: str) -> str:
    """Windows shows an error when a dialog starts in a folder that is gone."""
    return path if path and os.path.isdir(path) else ""


def open_file(file_types: tuple[str, ...], folder: str = "") -> str | None:
    return _first(
        _window.create_file_dialog(_kind("OPEN"), directory=_folder(folder), file_types=file_types)
    )


def save_file(filename: str, file_types: tuple[str, ...], folder: str = "") -> str | None:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", filename)  # not allowed in a file name
    return _first(
        _window.create_file_dialog(
            _kind("SAVE"), directory=_folder(folder), save_filename=name, file_types=file_types
        )
    )


def open_folder(folder: str = "") -> str | None:
    return _first(_window.create_file_dialog(_kind("FOLDER"), directory=_folder(folder)))
