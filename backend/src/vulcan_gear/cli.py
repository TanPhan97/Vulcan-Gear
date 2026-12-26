"""vulcan-gear CLI: desktop / serve / mcp / calc / sw-info / sw-build / addin / selfcheck."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

import typer

app = typer.Typer(add_completion=False, help="Vulcan Gear - gears for SOLIDWORKS 2026 and later")


@app.callback()
def _utf8() -> None:
    for s in (sys.stdout, sys.stderr):  # the Windows console code page has no Vietnamese
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")


@app.command()
def desktop(file: str = typer.Argument("", help="project to open"), debug: bool = False,
            from_solidworks: bool = False) -> None:
    """Open the desktop window (pywebview)."""
    from .desktop import run

    run(debug=debug, file=file, from_solidworks=from_solidworks)


@app.command()
def mcp() -> None:
    """MCP server on stdin/stdout, for Claude and other assistants."""
    from .mcp_server import run_stdio

    run_stdio()


@app.command()
def addin(state: str = typer.Argument("", help="on, off, or nothing to ask")) -> None:
    """The panel in the Task Pane of SOLIDWORKS, for this Windows account."""
    from . import addin as panel

    if state in ("on", "off"):
        panel.switch(state == "on", "vi")
    typer.echo(f"file: {panel.DLL} ({'found' if panel.available() else 'missing'}), "
               f"{'on' if panel.installed() else 'off'}")


@app.command()
def serve(port: int = 8769, no_browser: bool = False) -> None:
    """Run the web UI on 127.0.0.1 (development)."""
    import uvicorn

    if not no_browser:
        import webbrowser

        webbrowser.open(f"http://127.0.0.1:{port}")
    uvicorn.run("vulcan_gear.app:app", host="127.0.0.1", port=port)


@app.command()
def calc(project: Path) -> None:
    """Dimensions and warnings of a .vgear project, as JSON."""
    from .design import brief, design
    from .store import load

    out = brief(design(load(project)))
    typer.echo(json.dumps(out, indent=2))


@app.command("sw-info")
def sw_info() -> None:
    """Which SOLIDWORKS is installed and running (starts nothing)."""
    from . import sw_link

    for k, v in sw_link.status().items():
        typer.echo(f"{k}: {v}")


@app.command("sw-build")
def sw_build_command(project: Path, folder: Path, no_assembly: bool = False, step: bool = False) -> None:
    """Build the parts and the assembly of a .vgear project in SOLIDWORKS and save them in FOLDER."""
    from .store import load
    from .sw_build import Order, run

    r = run(load(project), Order(str(folder.resolve()), assembly=not no_assembly, step=step),
            lambda text, values: typer.echo(text.format(**values)))
    for b in r.parts:
        typer.echo(f"{b.path}  volume {b.volume:.2f} mm3 ({b.deviation:+.4%})")
    for line in [r.assembly, *r.warnings]:
        if line:
            typer.echo(line)


@app.command()
def selfcheck() -> None:
    """Check an installation or packaged build (opens no window). Exit code 1 on a problem."""
    from importlib import import_module

    from . import __version__, paths

    failed = False

    def check(name: str, test: Callable[[], object]) -> None:
        nonlocal failed
        try:
            typer.echo(f"[OK]   {name}: {test()}")
        except Exception as e:  # noqa: BLE001 - report every problem, then go on
            failed = True
            typer.echo(f"[FAIL] {name}: {type(e).__name__}: {e}")

    def loads(*modules: str) -> Callable[[], str]:
        return lambda: ", ".join(import_module(m).__name__ for m in modules)

    def ui() -> Path:
        if not (paths.DIST / "index.html").is_file():
            raise FileNotFoundError(paths.DIST / "index.html")
        return paths.DIST

    def gears() -> str:
        from .design import design
        from .model import Project

        return f"a = {design(Project()).pair['a']} mm"

    def files() -> str:
        """Every export that needs no SOLIDWORKS, so that a packaged build misses no module or template."""
        from tempfile import TemporaryDirectory

        from .export import DrawingOptions, write
        from .model import Load, Project
        from .preview import report_html, sheet_html

        p = Project(load=Load(on=True, torque=5, speed=300))
        sizes = []
        with TemporaryDirectory(prefix="vgear-") as folder:
            for ext in ("dxf", "xlsx", "pdf", "docx"):
                f = Path(folder) / f"a.{ext}"
                write(p, f, DrawingOptions(), "vi", [], "")
                sizes.append(f"{ext} {f.stat().st_size // 1024} KB")
        sizes.append(f"previews {(len(report_html(p, 'vi', [], None)) + len(sheet_html(p, 'vi'))) // 1024} KB")
        return ", ".join(sizes)

    def handbook() -> str:
        from tempfile import TemporaryDirectory

        from .handbook import CHAPTERS, write_docx

        with TemporaryDirectory(prefix="vgear-") as folder:
            f = Path(folder) / "a.docx"
            write_docx(f, "vi")
            return f"{len(CHAPTERS)} chapters, {f.stat().st_size // 1024} KB"

    check("Calculation", gears)
    check("Files", files)
    check("Handbook", handbook)
    check("UI", ui)
    check("API", lambda: import_module("vulcan_gear.app").health())
    check("Window", loads("webview", "vulcan_gear.desktop"))
    check("SOLIDWORKS link", loads("pythoncom", "win32com.client"))
    check("MCP server", lambda: len(import_module("vulcan_gear.mcp_server").build_server()._tool_manager.list_tools()))
    from .addin import DLL
    from .addin import available as panel

    typer.echo("[--]   Task Pane add-in: " + (str(DLL) if panel() else "not in this build"))
    from .spacemouse import available

    # optional: a missing driver is no problem
    typer.echo("[--]   SpaceMouse: " + ("3DxWare 10 found" if available() else "no 3DxWare driver, switched off"))
    typer.echo(f"Vulcan Gear {__version__} | frozen={paths.FROZEN} | data: {paths.CACHE_DIR}")
    if failed:
        raise typer.Exit(1)
