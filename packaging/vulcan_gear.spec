# PyInstaller spec - built by packaging/build_exe.ps1 (do not call it directly).
# Makes dist/VulcanGear/: VulcanGear.exe (window) + vulcan-gear-cli.exe (console),
# sharing one _internal/ folder (onedir: starts fast, nothing to unpack on each run).
# ruff: noqa
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 (SPECPATH comes from PyInstaller)
ICON = str(ROOT / "packaging" / "icon.ico")

datas = [(str(ROOT / "frontend" / "dist"), "frontend/dist"), (ICON, "assets")]
if (ROOT / "addin" / "bin" / "VulcanGearAddin.dll").is_file():
    datas.append((str(ROOT / "addin" / "bin"), "addin"))
binaries = []
hidden = collect_submodules("vulcan_gear") + collect_submodules("uvicorn")
hidden += ["win32com.client", "pythoncom", "pywintypes"]  # SOLIDWORKS link

for pkg in ("webview", "pythonnet", "clr_loader", "mcp"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hidden += h
# templates and fonts of the export modules
for pkg in ("docx", "reportlab", "ezdxf"):
    datas += collect_data_files(pkg)
hidden += collect_submodules("ezdxf", filter=lambda m: not m.startswith("ezdxf.addons"))

excludes = [
    "tkinter", "matplotlib", "vtkmodules", "vtk", "IPython", "pytest", "playwright", "shapely",
    "PySide6", "PyQt5", "PyQt6", "PySide2",
]

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "gui_main.py"), str(ROOT / "packaging" / "cli_main.py")],
    pathex=[str(ROOT / "backend" / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

gui_script = [s for s in a.scripts if s[0] == "gui_main"]
cli_script = [s for s in a.scripts if s[0] == "cli_main"]

gui = EXE(  # noqa: F821
    pyz, gui_script, [], exclude_binaries=True, name="VulcanGear",
    console=False, icon=ICON, upx=False,
)
cli = EXE(  # noqa: F821
    pyz, cli_script, [], exclude_binaries=True, name="vulcan-gear-cli",
    console=True, icon=ICON, upx=False,
)
coll = COLLECT(gui, cli, a.binaries, a.datas, name="VulcanGear", upx=False)  # noqa: F821
