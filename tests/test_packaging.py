import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def upstream_pin() -> str:
    line = next(l for l in (ROOT / "host/UPSTREAM").read_text().splitlines() if l and not l.startswith("#"))
    return line.split()[1]


def test_pkgbuild_builds_the_pinned_omarchy_commit():
    # build-host refuses an OALC_OMARCHY_SRC checkout at any other commit, so a
    # stale PKGBUILD pin breaks makepkg.
    pkgbuild = (ROOT / "packaging/PKGBUILD").read_text()
    match = re.search(r"^_omarchy=(\S+)$", pkgbuild, re.M)
    assert match, "PKGBUILD has no _omarchy= line"
    assert match.group(1) == upstream_pin()


def test_unit_rebuilds_env_before_start():
    unit = (ROOT / "host/oalc-host.service.in").read_text()
    assert "ExecStartPre=-@BINDIR@/oalc host sync" in unit
    assert unit.index("ExecStartPre=") < unit.index("ExecStart=")
    assert "s|@BINDIR@|$(PREFIX)/bin|" in (ROOT / "Makefile").read_text()


def _section(pkgbuild: str, name: str) -> str:
    return re.search(rf"^{name}\(\) \{{(.*?)^\}}", pkgbuild, re.S | re.M).group(1)


def _array(pkgbuild: str, name: str) -> str:
    return re.search(rf"^{name}=\((.*)\)$", pkgbuild, re.M).group(1)


def test_pkgbuild_builds_plasma_parts():
    pkgbuild = (ROOT / "packaging/PKGBUILD").read_text()
    assert "make plasma PLASMA_PREFIX=/usr" in _section(pkgbuild, "build")
    assert 'make install-plasma DESTDIR="$pkgdir"' in _section(pkgbuild, "package")
    depends = _array(pkgbuild, "depends").split()
    assert "ttf-nerd-fonts-symbols" in depends and "inotify-tools" in depends
    assert {"cmake", "qt6-declarative"} <= set(_array(pkgbuild, "makedepends").split())
    assert "Plasma" in re.search(r'^pkgdesc="(.*)"$', pkgbuild, re.M).group(1)


def test_applet_metadata():
    meta = json.loads((ROOT / "plasma/package/metadata.json").read_text())
    assert meta["KPlugin"]["Id"] == "oalc.widget"
    assert meta["KPackageStructure"] == "Plasma/Applet"
    assert meta["X-Plasma-API-Minimum-Version"] == "6.0"
    main = (ROOT / "plasma/package/contents/ui/main.qml").read_text()
    assert "import oalc.plasma" in main and "preferredRepresentation: fullRepresentation" in main
    config = (ROOT / "plasma/package/contents/config/main.xml").read_text()
    assert all(f'name="{key}"' in config for key in ("pluginId", "route", "scale"))


def test_cmake_installs_the_applet_package():
    cmake = (ROOT / "plasma/CMakeLists.txt").read_text()
    assert "share/plasma/plasmoids/oalc.widget" in cmake


def test_make_check_does_not_need_cmake():
    recipe = re.search(r"^check:\n((?:\t.*\n)+)", (ROOT / "Makefile").read_text(), re.M).group(1)
    assert "cmake" not in recipe and "plasma" not in recipe


def test_applet_shows_its_own_tooltip():
    # The panel shows the full representation inline, so Plasma's own compact-applet
    # tooltip (toolTipMainText) never appears: the applet needs a ToolTipArea.
    main = (ROOT / "plasma/package/contents/ui/main.qml").read_text()
    assert "import org.kde.plasma.core as PlasmaCore" in main
    assert "PlasmaCore.ToolTipArea" in main
    assert "oalc host is not running" in main
    # A pixel widget's tooltip arrives after the pointer enters; show it then.
    assert "showToolTip()" in main
