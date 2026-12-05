import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = os.environ.get("OALC_OMARCHY_SRC")
PIN = next(l for l in (ROOT / "host/UPSTREAM").read_text().splitlines() if not l.startswith("#")).split()[1]

pytestmark = pytest.mark.skipif(not SRC, reason="set OALC_OMARCHY_SRC to a checkout of the pinned Omarchy commit")


def build(tmp_path):
    out = tmp_path / "host"
    proc = subprocess.run([ROOT / "scripts/build-host", out], capture_output=True, text=True)
    return proc, out


def test_build_host_applies_patches(tmp_path):
    proc, out = build(tmp_path)
    assert proc.returncode == 0, proc.stderr
    bar = (out / "shell/plugins/bar/Bar.qml").read_text()
    assert "OalcBridge {" in bar
    assert 'Quickshell.env("OALC_GHOST") === "1"' in bar
    assert (out / "shell/plugins/bar/OalcBridge.qml").is_file()
    assert '"/.config/oalc"' in (out / "shell/shell.qml").read_text()
    assert "omarchy.notifications" in (out / "config/omarchy/shell.json").read_text()
    assert (out / "LICENSE").is_file()
    assert (out / "UPSTREAM").read_text().split()[1] == PIN


def test_build_host_reports_patch_failure(tmp_path):
    # A copy of the repo's build-host + host/, so a bad patch can be added
    # without touching the real one.
    repo = tmp_path / "repo"
    shutil.copytree(ROOT / "scripts", repo / "scripts")
    shutil.copytree(ROOT / "host", repo / "host")
    (repo / "host/patches/99-bad.patch").write_text(
        "diff --git a/shell/shell.qml b/shell/shell.qml\n"
        "index 0000000..1111111 100644\n"
        "--- a/shell/shell.qml\n"
        "+++ b/shell/shell.qml\n"
        "@@ -1,3 +1,3 @@\n"
        " this context line does not exist in shell.qml\n"
        "-neither does this one\n"
        "+so git apply must reject this patch\n"
        " nor this one\n"
    )
    out = tmp_path / "out"
    proc = subprocess.run([repo / "scripts/build-host", out], capture_output=True, text=True)
    assert proc.returncode != 0
    assert "99-bad.patch does not apply" in proc.stderr
    assert not out.exists()


def test_build_host_refuses_existing_out_without_upstream(tmp_path):
    out = tmp_path / "host"
    out.mkdir()
    (out / "not-a-build-output").write_text("keep me")
    proc = subprocess.run([ROOT / "scripts/build-host", out], capture_output=True, text=True)
    assert proc.returncode != 0
    assert (out / "not-a-build-output").read_text() == "keep me"
    assert not (out / "UPSTREAM").exists()


def test_build_host_applies_plasma_patch(tmp_path):
    proc, out = build(tmp_path)
    assert proc.returncode == 0, proc.stderr
    gate = 'Quickshell.env("OALC_DESKTOP") === "plasma"'
    assert 'property string oalcLastScreen: ""' in (out / "shell/Commons/Style.qml").read_text()
    overlay = (out / "shell/Ui/OverlayWindow.qml").read_text()
    assert gate in overlay and "Commons.Style.oalcLastScreen" in overlay
    popup = (out / "shell/Ui/PopupCard.qml").read_text()
    assert gate in popup and "oalc-popup-dismiss" in popup
    bar = (out / "shell/plugins/bar/Bar.qml").read_text()
    assert "Commons.Style.oalcLastScreen" in bar
    assert "Commons.Style.oalcLastScreen = " in (out / "shell/plugins/bar/OalcBridge.qml").read_text()
