import io
import json
import subprocess
from datetime import datetime

from oalc.desktop import Geometry
from oalc.hyprland import HyprlandDesktop
from oalc.installer import InstallOptions
from oalc.paths import Install, Paths
from oalc.settings import Settings
from oalc.waybar import Placement, Waybar


def make(tmp_path, settings, layers=None):
    paths = Paths.from_env({"HOME": str(tmp_path / "home"), "OALC_RUNTIME_DIR": str(tmp_path / "rt")})
    paths.waybar.mkdir(parents=True, exist_ok=True)
    (paths.waybar / "config").write_text('{"height": 26, "modules-right": []}\n')
    (tmp_path / "proc").mkdir(exist_ok=True)
    out = io.StringIO()

    def run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, json.dumps(layers or {}), "")

    waybar = Waybar(paths, out, run=run, proc=tmp_path / "proc", now=lambda: datetime(2026, 12, 5))
    return HyprlandDesktop(paths, Install(tmp_path / "prefix"), settings, waybar, out)


def test_names(tmp_path):
    d = make(tmp_path, Settings())
    assert (d.name, d.default_terminal) == ("hyprland", "xdg-terminal-exec")


def test_geometry_saved_height(tmp_path):
    assert make(tmp_path, Settings(waybar_height=40)).geometry(live=False) == Geometry("top", 40)
    assert make(tmp_path, Settings(waybar_height=40)).geometry(live=True) == Geometry("top", 40)


def test_geometry_unsaved_not_live_is_none(tmp_path):
    assert make(tmp_path, Settings()).geometry(live=False) is None


def test_geometry_unsaved_live_detects_and_saves(tmp_path):
    settings = Settings()
    d = make(tmp_path, settings)
    assert d.geometry(live=True) == Geometry("top", 26)
    assert settings.waybar_height == 26
    assert "height = 26" in d.paths.settings_file.read_text()
    assert "Waybar height: 26px" in d.out.getvalue()


def test_check_options_allows_everything(tmp_path):
    d = make(tmp_path, Settings())
    d.check_options(InstallOptions(placement=Placement("after", "clock"), bar="DP-2", no_place=True))
    d.preflight()
