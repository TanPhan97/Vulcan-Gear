# Vulcan Gear

Involute gear designer for SOLIDWORKS 2026 and later: type the gear data, check the mesh in a live 3D preview, then let
the app build native, editable parts and the mated assembly in SOLIDWORKS.

Gear pairs, ring gears, racks, planetary sets with carrier, worm gears, straight and spiral bevel gears, free trains of up
to 24 gears, timing belt pulleys, chain sprockets and involute splines. Exports DXF, DWG, STEP, STL, a data sheet (Excel,
PDF) and a Word report with the calculation. Works with a 3Dconnexion SpaceMouse (desktop window, 3DxWare 10).

The turning set can be saved as a video (MP4 or GIF) straight from the 3D view. After printing or milling, View > Check a made
gear turns caliper readings into the error of the part, the backlash that is left and the correction for the slicer.

The belt or chain is built as one rigid part. As an option it is built tooth by tooth or link by link: with the Vulcan Gear
panel on, it then runs when a wheel is dragged in SOLIDWORKS, but the assembly is heavier. The panel sits in the Task Pane
(turn it on in Settings) and shows the data of the open gear. Every part carries its project: File > Open from SOLIDWORKS
brings it back.

The handbook (F1, English and Vietnamese) explains every drive in the app: how it works, the formulas, a worked example,
a sample drawing and the ISO or DIN sources. It can be saved as a Word file.

- Run: `VulcanGear.bat` (`/build` rebuilds the UI, `/debug` opens a console). Needs uv and Node.js >= 22 the first time.
- Command line: `uv run vulcan-gear --help`
- MCP server for AI assistants: `uv run vulcan-gear mcp` (see `.mcp.json`)
- Plan and status: `docs/ROADMAP.md`
- Videos are written with [Mediabunny](https://github.com/Vanilagy/mediabunny) (MPL-2.0, unchanged) and gifenc (MIT)
