import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = os.environ.get("OALC_OMARCHY_SRC")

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
    assert (out / "UPSTREAM").read_text().split()[1] == "8675600e9ea0c6b6011de378b0625172b9cfdd46"
