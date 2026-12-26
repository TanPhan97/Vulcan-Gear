"""Entry point of VulcanGear.exe (window, no console): `VulcanGear.exe [project.vgear] [--from-solidworks]`.
A double-clicked .vgear file comes as argument, the option from the panel in the SOLIDWORKS Task Pane."""

import sys

from vulcan_gear import __version__, updater
from vulcan_gear.desktop import run

if __name__ == "__main__":
    files = [a for a in sys.argv[1:] if not a.startswith("--")]
    updater.start("vulcan-gear", __version__, "Vulcan Gear")  # installed copies only
    run(file=files[0] if files else "", from_solidworks="--from-solidworks" in sys.argv[1:])
    updater.finish()  # installs an accepted update after the window has closed
