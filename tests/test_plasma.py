import dataclasses
import io
import json
from datetime import datetime

import pytest

from oalc.desktop import Geometry
from oalc.installer import InstallError, InstallOptions
from oalc.paths import Paths
from oalc.plasma import (
    FLOATING_GAP, NO_TRAY, PACKAGE_HINT, PLACEMENT_REFUSAL, RESTART_NOTE, STALE_NOTE, VERTICAL, PlasmaDesktop,
)
from oalc.plasmashell import APPLET, TRAY, Applet, Panel, PlasmaError
from oalc.waybar import Placement

STOCK = (
    Applet(3, "org.kde.plasma.kickoff", 0, ""),
    Applet(5, "org.kde.plasma.icontasks", 3, ""),
    Applet(7, TRAY, 5, ""),
    Applet(18, "org.kde.plasma.digitalclock", 6, ""),
)


def laptop_panel(location="bottom", floating=True, extra=()):
    """The test laptop's panel (spec "Test machine"): id 2, 44 px, tray applet 7."""
    return Panel(2, 0, location, 44, floating, STOCK + tuple(extra))


class FakeShell:
    def __init__(self, panels):
        self.panels_ = panels
        self.added, self.moved, self.configured, self.removed = [], [], [], []
        self.restarts = 0
        self.live = True
        self.fail = None
        self.next_id = 31

    def _check(self):
        if self.fail:
            raise self.fail

    def panels(self):
        self._check()
        return self.panels_

    def add_applet(self, panel_id, plugin_id, route, scale):
        self._check()
        self.added.append((panel_id, plugin_id, route, scale))
        new_id, self.next_id = self.next_id, self.next_id + 1
        self.panels_ = [dataclasses.replace(p, applets=p.applets + (Applet(new_id, APPLET, 99, plugin_id),))
                        if p.id == panel_id else p for p in self.panels_]
        return new_id

    def configure(self, applet_id, route, scale):
        self._check()
        self.configured.append((applet_id, route, scale))

    def move_before(self, panel_id, applet_id, anchor_id):
        self._check()
        self.moved.append((panel_id, applet_id, anchor_id))
        return self.live

    def remove_applets(self, applet_ids):
        self._check()
        self.removed.append(list(applet_ids))
        return self.live

    def restart(self):
        self.restarts += 1


def touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("")


def write_proc(proc, pid, comm, maps):
    (proc / str(pid)).mkdir(parents=True)
    (proc / str(pid) / "comm").write_text(comm + "\n")
    (proc / str(pid) / "maps").write_text(maps)


@pytest.fixture
def d(tmp_path):
    paths = Paths.from_env({"HOME": str(tmp_path / "home"), "OALC_RUNTIME_DIR": str(tmp_path / "rt")})
    (tmp_path / "proc").mkdir()
    return PlasmaDesktop(paths, io.StringIO(), shell=FakeShell([laptop_panel()]), root=tmp_path / "root",
                         proc=tmp_path / "proc", now=lambda: datetime(2026, 12, 5, 12, 0, 0))


def install_package(d):
    touch(d.root / "usr/lib/qt6/qml/oalc/plasma/qmldir")
    touch(d.root / "usr/share/plasma/plasmoids/oalc.widget/metadata.json")


def test_names(d):
    assert (d.name, d.default_terminal) == ("plasma", "konsole")
    assert FLOATING_GAP == 8


def test_check_options_refuses_waybar_flags(d):
    for opts in (InstallOptions(placement=Placement("after", "clock")), InstallOptions(bar="eDP-1"),
                 InstallOptions(no_place=True)):
        with pytest.raises(InstallError, match="just left of the system tray") as exc:
            d.check_options(opts)
        assert str(exc.value) == PLACEMENT_REFUSAL
    d.check_options(InstallOptions())
    d.check_options(InstallOptions(render="pixel", scale=2))


def test_preflight_needs_the_package(d):
    with pytest.raises(InstallError, match="makepkg -si") as exc:
        d.preflight()
    assert str(exc.value) == PACKAGE_HINT
    install_package(d)
    d.preflight()


def test_preflight_checks_the_tray_panel_before_anything_changes(d):
    install_package(d)
    d.shell.panels_ = [Panel(4, 0, "bottom", 44, False, STOCK[:2])]
    with pytest.raises(InstallError, match="add one to a panel"):
        d.preflight()


def test_place_before_tray(d):
    d.place("acme.weather", "text", 1, "right", InstallOptions(), record := {})
    assert d.shell.added == [(2, "acme.weather", "text", 1)]
    assert d.shell.moved == [(2, 31, 7)]  # 7 = the tray applet on the laptop layout
    assert record["module"] == "plasma/2/31"
    assert d.shell.restarts == 0


def test_place_restarts_when_move_needs_it(d):
    d.shell.live = False
    d.place("acme.weather", "text", 1, "right", InstallOptions(), {})
    assert RESTART_NOTE in d.out.getvalue() and d.shell.restarts == 1


def test_reinstall_keeps_position(d):
    d.shell.panels_ = [laptop_panel(extra=[Applet(40, APPLET, 1, "acme.weather")])]
    d.place("acme.weather", "pixel", 2, "right", InstallOptions(), record := {})
    assert d.shell.added == [] and d.shell.moved == []
    assert d.shell.configured == [(40, "pixel", 2)]
    assert record["module"] == "plasma/2/40"


def test_place_picks_the_tray_panel_on_the_first_screen(d):
    other = Panel(9, 1, "bottom", 30, False, STOCK)
    d.shell.panels_ = [other, Panel(5, 0, "top", 30, False, STOCK[:2]), laptop_panel()]
    d.place("acme.weather", "text", 1, "right", InstallOptions(), {})
    assert d.shell.added[0][0] == 2


def test_remove_sweeps_every_panel(d):
    top = Panel(3, 0, "top", 30, False, (Applet(50, APPLET, 0, "acme.weather"), Applet(51, APPLET, 1, "other")))
    d.shell.panels_ = [laptop_panel(extra=[Applet(40, APPLET, 1, "acme.weather")]), top]
    d.unplace("acme.weather", record := {"module": "plasma/2/40"})
    assert d.shell.removed == [[40, 50]]
    assert record["module"] is None


def test_remove_with_nothing_placed_does_nothing(d):
    d.unplace("acme.weather", {})
    assert d.shell.removed == [] and d.shell.restarts == 0


def test_no_tray_and_vertical(d):
    d.shell.panels_ = [Panel(4, 0, "bottom", 44, False, STOCK[:2])]
    with pytest.raises(InstallError, match="add one to a panel") as exc:
        d.place("acme.weather", "text", 1, "right", InstallOptions(), {})
    assert str(exc.value) == NO_TRAY
    d.shell.panels_ = [laptop_panel(location="left")]
    with pytest.raises(InstallError, match="vertical panel") as exc:
        d.place("acme.weather", "text", 1, "right", InstallOptions(), {})
    assert str(exc.value) == VERTICAL


def test_geometry_live_caches_and_adds_floating_gap(d):
    assert d.geometry(live=True) == Geometry("bottom", 44 + FLOATING_GAP)
    assert json.loads(d.paths.plasma_geometry_file.read_text()) == {"position": "bottom", "size": 52}
    d.shell.fail = PlasmaError("gone")
    assert d.geometry(live=False) == Geometry("bottom", 52)


def test_geometry_not_floating(d):
    d.shell.panels_ = [laptop_panel(floating=False)]
    assert d.geometry(live=True) == Geometry("bottom", 44)


def test_geometry_not_live_without_cache_is_none(d):
    assert d.geometry(live=False) is None
    d.paths.plasma_geometry_file.parent.mkdir(parents=True)
    d.paths.plasma_geometry_file.write_text("not json")
    assert d.geometry(live=False) is None


def test_backup_once_per_run(d):
    d.paths.plasma_appletsrc.parent.mkdir(parents=True)
    d.paths.plasma_appletsrc.write_text("[x]\n")
    d.place("a.one", "text", 1, "right", InstallOptions(), {})
    d.unplace("a.one", {})
    backups = list(d.paths.plasma_appletsrc.parent.glob("plasma-org.kde.plasma.desktop-appletsrc.oalc-*"))
    assert [b.name for b in backups] == ["plasma-org.kde.plasma.desktop-appletsrc.oalc-20261205-120000"]
    assert backups[0].read_text() == "[x]\n"
    assert f"backed up {d.paths.plasma_appletsrc}" in d.out.getvalue()


def test_backup_never_writes_through_a_link_planted_at_its_name(d, tmp_path):
    d.paths.plasma_appletsrc.parent.mkdir(parents=True)
    d.paths.plasma_appletsrc.write_text("[x]\n")
    target = tmp_path / "home" / ".zshenv"
    (d.paths.plasma_appletsrc.parent / "plasma-org.kde.plasma.desktop-appletsrc.oalc-20261205-120000").symlink_to(target)
    d.place("a.one", "text", 1, "right", InstallOptions(), {})
    assert not target.exists()
    second = d.paths.plasma_appletsrc.parent / "plasma-org.kde.plasma.desktop-appletsrc.oalc-20261205-120000-2"
    assert second.read_text() == "[x]\n"


def test_place_with_plasmashell_down_changes_nothing(d):
    d.paths.plasma_appletsrc.parent.mkdir(parents=True)
    d.paths.plasma_appletsrc.write_text("[x]\n")
    d.shell.fail = PlasmaError("can't reach Plasma's desktop shell (plasmashell): x")
    with pytest.raises(PlasmaError):
        d.place("acme.weather", "text", 1, "right", InstallOptions(), record := {})
    assert record == {}
    assert not list(d.paths.plasma_appletsrc.parent.glob("*.oalc-*"))


def test_stale_module_note(d):
    write_proc(d.proc, 900, "plasmashell", "7f00-7f10 r-xp 0 00:1 5 /usr/lib/qt6/qml/oalc/plasma/liboalcplasma.so (deleted)\n")
    d.place("acme.weather", "text", 1, "right", InstallOptions(), {})
    assert STALE_NOTE in d.out.getvalue()


def test_fresh_module_no_note(d):
    write_proc(d.proc, 900, "plasmashell", "7f00-7f10 r-xp 0 00:1 5 /usr/lib/qt6/qml/oalc/plasma/liboalcplasma.so\n")
    write_proc(d.proc, 901, "waybar", "x oalc/plasma/liboalcplasma.so (deleted)\n")
    d.place("acme.weather", "text", 1, "right", InstallOptions(), {})
    assert STALE_NOTE not in d.out.getvalue()


def desktop_containment(applets=()):
    return Panel(1, 0, "desktop", 0, False, tuple(applets), is_desktop=True)


def test_remove_reaches_a_widget_dragged_onto_the_desktop(d):
    d.shell.panels_ = [laptop_panel(), desktop_containment([Applet(50, APPLET, -1, "acme.weather")])]
    d.unplace("acme.weather", {})
    assert d.shell.removed == [[50]]


def test_reinstall_keeps_a_widget_on_the_desktop(d):
    d.shell.panels_ = [laptop_panel(), desktop_containment([Applet(50, APPLET, -1, "acme.weather")])]
    d.place("acme.weather", "text", 1, "right", InstallOptions(), record := {})
    assert d.shell.added == [] and d.shell.configured == [(50, "text", 1)]
    assert record["module"] == "plasma/1/50"


def test_tray_search_ignores_desktop_containments(d):
    d.shell.panels_ = [desktop_containment(STOCK)]  # a tray widget on the desktop isn't a panel
    with pytest.raises(InstallError, match="add one to a panel"):
        d.place("acme.weather", "text", 1, "right", InstallOptions(), {})
