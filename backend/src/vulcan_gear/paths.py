"""Shared paths - source checkout or PyInstaller bundle. Override data dir with VGEAR_DATA_DIR."""

from __future__ import annotations

import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))

if FROZEN:
    BUNDLE = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parents[3]
    BUNDLE = ROOT

DIST = BUNDLE / "frontend" / "dist"
ICON = BUNDLE / "assets" / "icon.ico" if FROZEN else ROOT / "packaging" / "icon.ico"


def data_dir() -> Path:
    env = os.environ.get("VGEAR_DATA_DIR")
    if env:
        return Path(env)
    if FROZEN:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "VulcanGear"
    return ROOT / ".cache"


CACHE_DIR = data_dir()
LOG_DIR = CACHE_DIR / "logs"
