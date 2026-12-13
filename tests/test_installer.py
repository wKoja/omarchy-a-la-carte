import io
import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from oalc.catalog import Catalog, Entry
from oalc.desktop import Geometry
from oalc.hyprland import HyprlandDesktop
from oalc.installer import InstallError, Installer, InstallOptions
from oalc.paths import Install, Paths
from oalc.settings import Settings
from oalc.waybar import Placement, Waybar, add_include, text_module

class TtyStringIO(io.StringIO):
    def isatty(self):
        return True


ROOT = Path(__file__).resolve().parents[1]
CONFIG = '[\n  {\n    "output": "DP-2",\n    "modules-left": ["custom/layout"],\n    "modules-right": ["custom/weather", "clock"]\n  }\n]\n'
TEXT_QML = 'import qs.Ui\nBarWidget { BarIconButton { text: "W" } }\n'
PIXEL_QML = "import qs.Ui\nBarWidget { Canvas { } }\n"


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit_all(repo, message):
    git("-c", "user.email=t@t", "-c", "user.name=t", "add", ".", cwd=repo)
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", message, cwd=repo)
    return git("rev-parse", "HEAD", cwd=repo)


def make_plugin(tmp_path, plugin_id, kinds=("bar-widget",), qml=TEXT_QML, section="right"):
    repo = tmp_path / "repos" / plugin_id
    repo.mkdir(parents=True)
    entry_points = {}
    if "bar-widget" in kinds:
        entry_points["barWidget"] = "BarWidget.qml"
        (repo / "BarWidget.qml").write_text(qml)
    if "service" in kinds:
        entry_points["service"] = "Service.qml"
        (repo / "Service.qml").write_text("import QtQuick\nItem {}\n")
    (repo / "manifest.json").write_text(json.dumps({
        "schemaVersion": 1, "id": plugin_id, "name": plugin_id, "version": "1.0.0", "kinds": list(kinds),
        "entryPoints": entry_points, "barWidget": {"defaultSection": section},
    }))
    git("init", "-q", "-b", "main", cwd=repo)
    return repo, commit_all(repo, "v1")


def entry(repo, commit, **over):
    fields = dict(id="acme.weather", name="Weather", description="", kind="Bar widget", status="Available",
                  repo=repo.as_uri(), version="1.0.0", listing_commit=commit, upstream_commit=None,
                  upstream_check="", verified=True, install_available=True, install_note="", tags=(),
                  stars=0, builtin=False)
    fields.update(over)
    return Entry(**fields)


class FakeHost:
    def __init__(self):
        self.restarts = 0
        self.enables = 0
        self.waited = []

    def restart(self):
        self.restarts += 1

    def enable(self):
        self.enables += 1

    def wait_for_plugin(self, plugin_id, timeout=10.0):
        self.waited.append(plugin_id)

    def active(self):
        return True


@pytest.fixture
def world(tmp_path):
    paths = Paths.from_env({"HOME": str(tmp_path / "home"), "OALC_RUNTIME_DIR": str(tmp_path / "rt")})
    install = Install(tmp_path / "prefix")
    install.defaults_file.parent.mkdir(parents=True)
    shutil.copy(ROOT / "host/defaults/shell.json", install.defaults_file)
    install.shim_dir.mkdir(parents=True)
    (install.shim_dir / "omarchy-notification-send").write_text("#!/bin/bash\n")
    paths.waybar.mkdir(parents=True)
    (paths.waybar / "config").write_text(CONFIG)
    (paths.waybar / "style.css").write_text("* {}\n")
    (tmp_path / "proc").mkdir()
    out = io.StringIO()
    ns = SimpleNamespace(tmp=tmp_path, paths=paths, install=install, out=out, host=FakeHost(), answers=[], diffs=[])
    waybar = Waybar(paths, out, proc=tmp_path / "proc", now=lambda: datetime(2026, 9, 18, 20, 0, 0))
    settings = Settings(waybar_height=40)
    ns.installer = Installer(
        paths, install, settings, ns.host, HyprlandDesktop(paths, install, settings, waybar, out), out=out,
        confirm=lambda prompt: ns.answers.pop(0) if ns.answers else True,
        diff=lambda old, new: ns.diffs.append((old, new)), schemes=("file",),
    )
    return ns


def read(path):
    return json.loads(path.read_text())


def test_install_text_widget(world):
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True, placement=Placement("after", "custom/weather")))
    p = world.paths
    assert (p.plugins_dir / "acme.weather" / "manifest.json").is_file()
    config = read(p.shell_json)
    assert config["bar"]["layout"]["right"] == [{"id": "acme.weather", "oalcRender": "text", "oalcScale": 1}]
    assert "omarchy.notifications" in config["disabledPlugins"]
    assert "size-horizontal = 40" in p.shell_toml.read_text()
    assert (world.host.restarts, world.host.enables, world.host.waited) == (1, 1, ["acme.weather"])
    assert read(p.waybar / "oalc.json")["custom/oalc-weather"]["exec"].endswith("bridge watch acme.weather")
    assert read(p.waybar / "config")[0]["modules-right"] == ["custom/weather", "custom/oalc-weather", "clock"]
    assert read(p.installed_file)["acme.weather"] == {
        "commit": sha, "commitSource": "listing", "module": "custom/oalc-weather",
        "placement": {"mode": "after", "anchor": "custom/weather", "bar": None, "section": None},
    }


def test_install_pixel_widget(world):
    repo, sha = make_plugin(world.tmp, "acme.cat", qml=PIXEL_QML, section="left")
    world.installer.install_plugin(entry(repo, sha, id="acme.cat"),
                                   InstallOptions(yes=True, placement=Placement("replace", "custom/layout")))
    p = world.paths
    assert read(p.waybar / "oalc.json")["cffi/oalc-cat"] == {
        "module_path": str(world.install.waybar_module), "id": "acme.cat", "crop-height": 36}
    assert read(p.shell_json)["bar"]["layout"]["left"] == [{"id": "acme.cat", "oalcRender": "pixel", "oalcScale": 1}]
    assert read(p.waybar / "config")[0]["modules-left"] == ["cffi/oalc-cat"]


def test_install_service(world):
    repo, sha = make_plugin(world.tmp, "acme.svc", kinds=("service",))
    world.installer.install_plugin(entry(repo, sha, id="acme.svc"), InstallOptions(yes=True))
    assert read(world.paths.shell_json)["plugins"] == [{"id": "acme.svc"}]
    assert not (world.paths.waybar / "oalc.json").exists()


def test_red_grade_needs_force(world):
    qml = 'import qs.Ui\nBarWidget { BarIconButton { onPressed: bar.run("omarchy-theme-set x") } }\n'
    repo, sha = make_plugin(world.tmp, "acme.theme", qml=qml)
    e = entry(repo, sha, id="acme.theme")
    with pytest.raises(InstallError, match="--force"):
        world.installer.install_plugin(e, InstallOptions(yes=True))
    assert not (world.paths.plugins_dir / "acme.theme").exists()
    world.installer.install_plugin(e, InstallOptions(yes=True, force=True))
    assert (world.paths.plugins_dir / "acme.theme").exists()


def test_declining_cancels(world):
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.answers.append(False)
    with pytest.raises(InstallError, match="cancelled"):
        world.installer.install_plugin(entry(repo, sha), InstallOptions())
    assert not (world.paths.plugins_dir / "acme.weather").exists()
    assert world.host.restarts == 0


def test_newer_commit_is_offered(world):
    repo, first = make_plugin(world.tmp, "acme.weather")
    (repo / "BarWidget.qml").write_text(PIXEL_QML)
    second = commit_all(repo, "v2")
    world.answers.extend([True, True])  # use the newer commit? install?
    world.installer.install_plugin(entry(repo, first, upstream_commit=second, upstream_check="passed"), InstallOptions())
    prov = read(world.paths.plugins_dir / "acme.weather" / ".oalc.json")
    assert (prov["commit"], prov["commitSource"], prov["route"]) == (second, "upstream", "pixel")


def test_remove_restores_everything(world):
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True, placement=Placement("after", "custom/weather")))
    world.installer.remove_plugin("acme.weather")
    p = world.paths
    assert (p.waybar / "config").read_text() == add_include(CONFIG, str(p.waybar / "oalc.json"))
    assert read(p.waybar / "oalc.json") == {}
    assert read(p.shell_json)["bar"]["layout"]["right"] == []
    assert not (p.plugins_dir / "acme.weather").exists()
    assert read(p.installed_file) == {}
    assert world.host.restarts == 2


def test_remove_unknown_plugin(world):
    with pytest.raises(InstallError, match="not installed"):
        world.installer.remove_plugin("acme.nope")


@pytest.mark.parametrize("bad", ["", ".", "..", "../..", "a/b", "/etc", "acme..x"])
def test_remove_rejects_ids_that_are_not_plugin_ids(world, bad):
    keep = world.paths.plugins_dir / "acme.keep"
    keep.mkdir(parents=True)
    with pytest.raises(InstallError, match="not a plugin id"):
        world.installer.remove_plugin(bad)
    assert keep.is_dir()
    assert world.paths.config.is_dir()


def test_corrupt_installed_file_is_an_install_error(world):
    world.paths.installed_file.parent.mkdir(parents=True, exist_ok=True)
    world.paths.installed_file.write_text("{trunc")
    with pytest.raises(InstallError, match="installed.json"):
        world.installer.remove_plugin("acme.nope")


def test_corrupt_provenance_is_an_install_error(world):
    plugin = world.paths.plugins_dir / "acme.broken"
    plugin.mkdir(parents=True)
    (plugin / ".oalc.json").write_text("{trunc")
    with pytest.raises(InstallError, match="acme.broken"):
        world.installer.installed()


def test_reinstall_keeps_a_single_placement(world):
    repo, sha = make_plugin(world.tmp, "acme.weather")
    opts = InstallOptions(yes=True, placement=Placement("after", "custom/weather"))
    world.installer.install_plugin(entry(repo, sha), opts)
    world.installer.install_plugin(entry(repo, sha), opts)
    assert read(world.paths.waybar / "config")[0]["modules-right"].count("custom/oalc-weather") == 1


def test_installed_rows(world):
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    rows = world.installer.installed()
    assert [(r["id"], r["commit"], r["route"], r["module"]) for r in rows] == [
        ("acme.weather", sha, "text", "custom/oalc-weather")]


def test_update_moves_to_the_new_listing_commit(world):
    repo, first = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, first), InstallOptions(yes=True))
    (repo / "BarWidget.qml").write_text(TEXT_QML.replace('"W"', '"X"'))
    second = commit_all(repo, "v2")
    catalog = Catalog([entry(repo, second)])
    world.installer.update(catalog, [], yes=True)
    assert read(world.paths.plugins_dir / "acme.weather" / ".oalc.json")["commit"] == second
    assert world.diffs == [(world.paths.plugins_dir / "acme.weather", world.paths.staged_dir / "acme.weather")]
    world.installer.update(catalog, [], yes=True)
    assert "acme.weather: up to date" in world.out.getvalue()


def test_update_skips_red_grade_and_continues(world):
    red_qml = 'import qs.Ui\nBarWidget { BarIconButton { onPressed: bar.run("omarchy-theme-set x") } }\n'
    repo1, first1 = make_plugin(world.tmp, "acme.weather")
    repo2, first2 = make_plugin(world.tmp, "acme.other", section="left")
    world.installer.install_plugin(entry(repo1, first1), InstallOptions(yes=True))
    world.installer.install_plugin(entry(repo2, first2, id="acme.other"), InstallOptions(yes=True))

    (repo1 / "BarWidget.qml").write_text(red_qml)
    second1 = commit_all(repo1, "v2-red")
    (repo2 / "BarWidget.qml").write_text(TEXT_QML.replace('"W"', '"X"'))
    second2 = commit_all(repo2, "v2-green")
    catalog = Catalog([entry(repo1, second1), entry(repo2, second2, id="acme.other")])

    world.installer.update(catalog, [], yes=True)  # must not raise despite the red-graded plugin

    assert "acme.weather: acme.weather calls Omarchy commands oalc can't provide" in world.out.getvalue()
    assert "; skipped" in world.out.getvalue()
    assert not (world.paths.staged_dir / "acme.weather").exists()
    assert read(world.paths.plugins_dir / "acme.weather" / ".oalc.json")["commit"] == first1
    assert read(world.paths.plugins_dir / "acme.other" / ".oalc.json")["commit"] == second2


def test_install_no_flag_appends_to_declared_section(world):
    repo, sha = make_plugin(world.tmp, "acme.weather", section="right")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    p = world.paths
    right = read(p.waybar / "config")[0]["modules-right"]
    assert right == ["custom/weather", "custom/oalc-weather", "clock"]  # before the last item
    assert read(p.installed_file)["acme.weather"]["placement"] == {
        "mode": "append", "anchor": "", "bar": None, "section": "right"}


def test_install_left_widget_appends_to_left(world):
    repo, sha = make_plugin(world.tmp, "acme.cat", qml=PIXEL_QML, section="left")
    world.installer.install_plugin(entry(repo, sha, id="acme.cat"), InstallOptions(yes=True))
    assert read(world.paths.waybar / "config")[0]["modules-left"] == ["cffi/oalc-cat", "custom/layout"]


def test_no_place_defines_but_does_not_place(world):
    repo, sha = make_plugin(world.tmp, "acme.weather", section="right")
    before = (world.paths.waybar / "config").read_text()
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True, no_place=True))
    assert "custom/oalc-weather" not in (world.paths.waybar / "config").read_text()
    assert "custom/oalc-weather" in read(world.paths.waybar / "oalc.json")
    assert read(world.paths.installed_file)["acme.weather"]["placement"] is None


def test_remove_after_default_install_restores_config(world):
    repo, sha = make_plugin(world.tmp, "acme.weather", section="right")
    with_include = add_include(CONFIG, str(world.paths.waybar / "oalc.json"))
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    world.installer.remove_plugin("acme.weather")
    assert (world.paths.waybar / "config").read_text() == with_include


def test_remove_cleans_orphaned_waybar_module(world):
    # Simulates an install that wrote the module into oalc.json but failed
    # before installed.json recorded it: the plugin's files are in place,
    # but there is no installed.json entry to drive the normal removal.
    p = world.paths
    p.plugins_dir.mkdir(parents=True)
    (p.plugins_dir / "acme.orphan").mkdir()
    (p.plugins_dir / "acme.orphan" / "manifest.json").write_text("{}")
    (p.waybar / "oalc.json").write_text(json.dumps({
        "custom/oalc-orphan": text_module(world.install.oalc_bin, "acme.orphan"),
        "custom/oalc-weather": text_module(world.install.oalc_bin, "acme.weather"),
    }))
    world.installer.remove_plugin("acme.orphan")
    assert read(p.waybar / "oalc.json") == {
        "custom/oalc-weather": text_module(world.install.oalc_bin, "acme.weather")}
    assert not (p.plugins_dir / "acme.orphan").exists()


def test_install_summary_uses_emoji_on_a_tty(world, monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    world.installer.out = TtyStringIO()
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    out = world.installer.out.getvalue()
    assert "🟢 compatibility: should work under the oalc host" in out
    assert "📦 acme.weather 1.0.0 @" in out
    assert "marketplace: ✅ verified" in out
    assert "⚠️" in out  # the unsandboxed-code warning
    assert "✅ installed acme.weather" in out


def test_remove_uses_emoji_on_a_tty(world, monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    world.installer.out = TtyStringIO()
    world.installer.remove_plugin("acme.weather")
    assert "🗑️  removed acme.weather" in world.installer.out.getvalue()


class FakeDesktop:
    """A non-Hyprland desktop: records what the installer asks of it."""

    name = "plasma"
    default_terminal = "konsole"

    def __init__(self):
        self.calls = []
        self.refuse = None

    def check_options(self, opts):
        self.calls.append("check_options")
        if self.refuse:
            raise self.refuse

    def preflight(self):
        self.calls.append("preflight")

    def geometry(self, live):
        return Geometry("bottom", 52)

    def place(self, plugin_id, route, scale, section, opts, record):
        self.calls.append(("place", plugin_id, route))
        record["module"] = "plasma/2/31"

    def unplace(self, plugin_id, record):
        self.calls.append(("unplace", plugin_id))


@pytest.fixture
def world_plasma(world):
    world.desktop = FakeDesktop()
    world.installer.desktop = world.desktop
    return world


def test_plasma_install_records_desktop_and_bottom_bar(world_plasma):
    repo, sha = make_plugin(world_plasma.tmp, "acme.weather")
    world_plasma.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    p = world_plasma.paths
    assert read(p.installed_file)["acme.weather"]["desktop"] == "plasma"
    assert read(p.installed_file)["acme.weather"]["module"] == "plasma/2/31"
    assert read(p.shell_json)["bar"]["position"] == "bottom"
    assert "size-horizontal = 52" in p.shell_toml.read_text()
    assert world_plasma.desktop.calls == ["check_options", "preflight", ("place", "acme.weather", "text")]


def test_hyprland_record_has_no_desktop_key(world):
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    assert "desktop" not in read(world.paths.installed_file)["acme.weather"]
    assert read(world.paths.shell_json)["bar"]["position"] == "top"


def test_remove_refuses_other_desktop(world):
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    plasma = FakeDesktop()
    world.installer.desktop = plasma
    with pytest.raises(InstallError, match="acme.weather was installed under Hyprland; run oalc remove there"):
        world.installer.remove_plugin("acme.weather")
    assert plasma.calls == []
    assert (world.paths.plugins_dir / "acme.weather").is_dir()


def test_plasma_remove_unplaces(world_plasma):
    repo, sha = make_plugin(world_plasma.tmp, "acme.weather")
    world_plasma.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    world_plasma.installer.remove_plugin("acme.weather")
    assert world_plasma.desktop.calls[-1] == ("unplace", "acme.weather")
    assert "acme.weather" not in read(world_plasma.paths.installed_file)


def test_update_skips_other_desktop(world):
    repo, first = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, first), InstallOptions(yes=True))
    (repo / "BarWidget.qml").write_text(TEXT_QML.replace('"W"', '"X"'))
    second = commit_all(repo, "v2")
    world.installer.desktop = FakeDesktop()
    world.installer.update(Catalog([entry(repo, second)]), [], yes=True)
    assert "acme.weather: installed under Hyprland; skipped" in world.out.getvalue()
    assert read(world.paths.plugins_dir / "acme.weather" / ".oalc.json")["commit"] == first


def test_check_options_runs_first(world_plasma):
    repo, sha = make_plugin(world_plasma.tmp, "acme.weather")
    world_plasma.desktop.refuse = InstallError("nope")
    with pytest.raises(InstallError, match="nope"):
        world_plasma.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True, bar="DP-2"))
    assert not world_plasma.paths.plugins_dir.exists()
    assert not world_plasma.paths.sources_dir.exists()


def test_orphan_without_record_removes_on_any_desktop(world_plasma):
    (world_plasma.paths.plugins_dir / "acme.orphan").mkdir(parents=True)
    world_plasma.installer.remove_plugin("acme.orphan")
    assert not (world_plasma.paths.plugins_dir / "acme.orphan").exists()


def test_report_lines_on_plasma():
    from oalc.analyze import Report
    from oalc.installer import PLASMA_HYPRLAND_TEXT, report_lines
    from oalc.style import Style
    lines = report_lines(Report("p", ("bar-widget",), uses_hyprland=True, desktop="plasma", route="text"), Style(False))
    assert lines[0] == f"compatibility: yellow: {PLASMA_HYPRLAND_TEXT}"
    assert "  panel:    text route" in lines and not any(l.startswith("  waybar:") for l in lines)


def test_plasma_install_grades_with_the_desktop(world_plasma):
    qml = "import qs.Ui\nimport Quickshell.Hyprland\nBarWidget { BarIconButton { text: \"W\" } }\n"
    repo, sha = make_plugin(world_plasma.tmp, "acme.weather", qml=qml)
    world_plasma.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    assert read(world_plasma.paths.plugins_dir / "acme.weather" / ".oalc.json")["grade"] == "yellow"
    assert "uses Hyprland APIs; parts may not work on Plasma" in world_plasma.out.getvalue()


def test_install_refuses_plugin_recorded_under_other_desktop(world):
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    plasma = FakeDesktop()
    world.installer.desktop = plasma
    before = world.paths.installed_file.read_text()
    with pytest.raises(InstallError, match="acme.weather was installed under Hyprland; run oalc remove there first"):
        world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    assert plasma.calls == []
    assert world.paths.installed_file.read_text() == before


def test_install_refuses_plasma_record_on_hyprland(world):
    world.paths.installed_file.parent.mkdir(parents=True, exist_ok=True)
    world.paths.installed_file.write_text(json.dumps({"acme.weather": {
        "commit": "a" * 40, "commitSource": "listing", "module": "plasma/2/31", "placement": None, "desktop": "plasma"}}))
    repo, sha = make_plugin(world.tmp, "acme.weather")
    with pytest.raises(InstallError, match="installed under KDE Plasma; run oalc remove there first"):
        world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    assert not (world.paths.waybar / "oalc.json").exists()


from oalc.installer import Installed, search_installed


def test_removable_lists_installed_plugins_with_their_purpose(world):
    p = world.paths
    (p.plugins_dir / "acme.weather").mkdir(parents=True)
    (p.plugins_dir / "acme.weather" / "manifest.json").write_text(json.dumps(
        {"id": "acme.weather", "name": "Weather", "description": "Rain radar in the bar"}))
    (p.plugins_dir / "acme.orphan").mkdir()  # a directory with no record
    p.installed_file.parent.mkdir(parents=True, exist_ok=True)
    p.installed_file.write_text(json.dumps({"acme.weather": {}, "acme.ghost": {}}))  # a record with no directory
    assert world.installer.removable() == [
        Installed("acme.ghost", "acme.ghost", ""),
        Installed("acme.orphan", "acme.orphan", ""),
        Installed("acme.weather", "Weather", "Rain radar in the bar"),
    ]


def test_removable_survives_a_broken_manifest(world):
    (world.paths.plugins_dir / "acme.weather").mkdir(parents=True)
    (world.paths.plugins_dir / "acme.weather" / "manifest.json").write_text("{nope")
    assert world.installer.removable() == [Installed("acme.weather", "acme.weather", "")]


def test_removable_with_nothing_installed(world):
    assert world.installer.removable() == []


INSTALLED = [
    Installed("acme.agenda", "Agenda", "Upcoming events from your calendar"),
    Installed("eduardodallecort.weather-radar", "Weather Radar", "Rain radar and forecast"),
    Installed("io.github.sspaeti.timezones", "Timezones", "World clock bar pill with an hour-grid popup"),
    Installed("tmn73.calendar", "Calendar", "Your calendar in the bar"),
]


@pytest.mark.parametrize("query, want", [
    ("timezones", ["io.github.sspaeti.timezones"]),  # name
    ("sspaeti", ["io.github.sspaeti.timezones"]),  # id
    ("clock", ["io.github.sspaeti.timezones"]),  # purpose, from the description
    ("WEATHER", ["eduardodallecort.weather-radar"]),  # any case
    ("world clock", ["io.github.sspaeti.timezones"]),  # every word, anywhere
    ("world calendar", []),  # ...in the same plugin
    ("calendar", ["tmn73.calendar", "acme.agenda"]),  # id/name hits before description-only ones
    ("calender", ["tmn73.calendar", "acme.agenda"]),  # a typo
    ("wether radr", ["eduardodallecort.weather-radar"]),  # typos in every word
    ("wether-radr", ["eduardodallecort.weather-radar"]),  # ...joined
    ("zzz", []),
    ("!!!", []),
])
def test_search_installed(query, want):
    assert [p.id for p in search_installed(INSTALLED, query)] == want
