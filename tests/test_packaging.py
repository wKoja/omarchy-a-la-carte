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
