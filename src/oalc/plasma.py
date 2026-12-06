"""KDE Plasma: bar widgets are oalc.widget applets in Plasma's own panel.

Placement is fixed: just left of the system tray, in the panel that holds it.
oalc places a widget once; if the user drags it elsewhere, reinstalling keeps
it there and removing finds it wherever it is.
"""
import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TextIO

from oalc.desktop import Geometry
from oalc.installer import InstallError, InstallOptions
from oalc.paths import Paths
from oalc.plasmashell import APPLET, TRAY, Panel, PlasmaShell

# Plasma 6 floats panels this far from the screen edge (Panel.qml's fallback,
# which Breeze uses; spec Spike S3).
FLOATING_GAP = 8
QML_MODULE = Path("usr/lib/qt6/qml/oalc/plasma/qmldir")
PLASMOID = Path("usr/share/plasma/plasmoids/oalc.widget/metadata.json")
STALE_MARKER = "oalc/plasma/liboalcplasma.so (deleted)"

PLACEMENT_REFUSAL = (
    "on KDE Plasma oalc always places widgets just left of the system tray; "
    "--after, --before, --replace, --bar and --no-place are for Waybar"
)
PACKAGE_HINT = "on KDE Plasma, install oalc as a pacman package (cd packaging && makepkg -si)"
NO_TRAY = "no Plasma panel has a System Tray; add one to a panel, then retry"
VERTICAL = "the System Tray is in a vertical panel; oalc supports horizontal panels only for now"
RESTART_NOTE = "restarting Plasma's desktop shell to put the widget in place"
REMOVE_RESTART_NOTE = "restarting Plasma's desktop shell to take the widget out"
STALE_NOTE = (
    "oalc's Plasma widget was upgraded; restart Plasma's desktop shell to load it: "
    "systemctl --user restart plasma-plasmashell"
)


def tray_panel(panels: list[Panel]) -> Panel:
    """The panel holding the system tray (the first screen's, if several do)."""
    with_tray = [p for p in panels if not p.is_desktop and any(a.type == TRAY for a in p.applets)]
    if not with_tray:
        raise InstallError(NO_TRAY)
    panel = min(with_tray, key=lambda p: (p.screen, p.id))
    if panel.location not in ("top", "bottom"):
        raise InstallError(VERTICAL)
    return panel


@dataclass
class PlasmaDesktop:
    paths: Paths
    out: TextIO
    shell: PlasmaShell = field(default_factory=PlasmaShell)
    root: Path = Path("/")
    proc: Path = Path("/proc")
    now: Callable[[], datetime] = datetime.now
    backed_up: bool = False

    name = "plasma"
    default_terminal = "konsole"

    def say(self, text: str = "") -> None:
        print(text, file=self.out)

    def check_options(self, opts: InstallOptions) -> None:
        if opts.placement or opts.bar or opts.no_place:
            raise InstallError(PLACEMENT_REFUSAL)

    def preflight(self) -> None:
        if not ((self.root / QML_MODULE).is_file() and (self.root / PLASMOID).is_file()):
            raise InstallError(PACKAGE_HINT)
        tray_panel(self.shell.panels())  # fail before anything is fetched or changed

    def geometry(self, live: bool) -> Geometry | None:
        if not live:
            try:
                data = json.loads(self.paths.plasma_geometry_file.read_text())
                return Geometry(str(data["position"]), int(data["size"]))
            except (OSError, ValueError, KeyError, TypeError):
                return None
        panel = tray_panel(self.shell.panels())
        geometry = Geometry(panel.location, panel.height + (FLOATING_GAP if panel.floating else 0))
        self.paths.plasma_geometry_file.parent.mkdir(parents=True, exist_ok=True)
        self.paths.plasma_geometry_file.write_text(json.dumps({"position": geometry.position, "size": geometry.size}) + "\n")
        return geometry

    def place(self, plugin_id: str, route: str, scale: int, section: str, opts: InstallOptions, record: dict) -> None:
        panels = self.shell.panels()
        existing = [(p, a) for p in panels for a in p.applets if a.type == APPLET and a.plugin_id == plugin_id]
        if existing:
            # Placed by an earlier install, maybe moved by the user since: update it where it is.
            self._backup()
            for _, applet in existing:
                self.shell.configure(applet.id, route, scale)
            panel, applet = existing[0]
            record["module"] = f"plasma/{panel.id}/{applet.id}"
        else:
            panel = tray_panel(panels)
            tray = next(a for a in panel.applets if a.type == TRAY)
            self._backup()
            applet_id = self.shell.add_applet(panel.id, plugin_id, route, scale)
            record["module"] = f"plasma/{panel.id}/{applet_id}"
            if not self.shell.move_before(panel.id, applet_id, tray.id):
                self.say(RESTART_NOTE)
                self.shell.restart()
        if self.module_is_stale():
            self.say(STALE_NOTE)

    def unplace(self, plugin_id: str, record: dict) -> None:
        ids = [a.id for p in self.shell.panels() for a in p.applets if a.type == APPLET and a.plugin_id == plugin_id]
        if ids:
            self._backup()
            if not self.shell.remove_applets(ids):
                self.say(REMOVE_RESTART_NOTE)
                self.shell.restart()
        record["module"] = None

    def module_is_stale(self) -> bool:
        """plasmashell still maps a copy of oalc's QML module that was since replaced."""
        try:
            entries = list(self.proc.iterdir())
        except OSError:
            return False
        for entry in entries:
            if not entry.name.isdigit():
                continue
            try:
                if (entry / "comm").read_text().strip() == "plasmashell" and STALE_MARKER in (entry / "maps").read_text():
                    return True
            except OSError:
                continue
        return False

    def _backup(self) -> None:
        """Copy Plasma's panel layout next to itself before oalc's first edit in this run."""
        path = self.paths.plasma_appletsrc
        if self.backed_up or not path.is_file():
            return
        stamp = f"{path.name}.oalc-{self.now():%Y%m%d-%H%M%S}"
        backup, n = path.with_name(stamp), 2
        while backup.exists():
            backup, n = path.with_name(f"{stamp}-{n}"), n + 1
        shutil.copy2(path, backup)
        self.backed_up = True
        self.say(f"backed up {path} to {backup}")
