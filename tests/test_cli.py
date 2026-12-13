import io
import json
import sys
from types import SimpleNamespace

import pytest

from oalc import cli
from oalc.bridge import BridgeError
from oalc.cli import App, main
from oalc.desktop import DesktopError, Geometry, remember, remembered
from oalc.paths import Install, Paths
from oalc.plasmashell import PlasmaError
from oalc.waybar import Placement


class TtyStringIO(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def app(tmp_path, catalog_file):
    paths = Paths.from_env({"HOME": str(tmp_path / "home"), "OALC_RUNTIME_DIR": str(tmp_path / "rt")})
    paths.cache.mkdir(parents=True)
    paths.catalog_file.write_text(catalog_file.read_text())
    return App(paths, Install(tmp_path / "prefix"))


class FakeInstaller:
    def __init__(self):
        self.calls = []
        self.rows = []
        self.plugins = []

    def install_plugin(self, entry, opts):
        self.calls.append(("install", entry.id, opts))

    def remove_plugin(self, plugin_id):
        self.calls.append(("remove", plugin_id))

    def installed(self):
        return self.rows

    def removable(self):
        return self.plugins


@pytest.fixture
def fake(app):
    app.installer = FakeInstaller()  # instance attributes win over the cached properties
    app.host = SimpleNamespace(active=lambda: False)
    return app.installer


def test_search_prints_hits(app, capsys):
    app.out = sys.stdout  # capsys swaps sys.stdout after the (setup-phase) `app` fixture built it
    assert main(["search", "clock"], app=app) == 0
    out = capsys.readouterr().out
    assert "bob.clock" in out
    assert "omarchy.clock" not in out


def test_search_no_hits_exits_1(app):
    assert main(["search", "zzz"], app=app) == 1


def test_info(app, capsys):
    app.out = sys.stdout  # capsys swaps sys.stdout after the (setup-phase) `app` fixture built it
    assert main(["info", "acme.weather"], app=app) == 0
    assert "https://github.com/acme/weather" in capsys.readouterr().out


def test_unknown_id_is_a_clean_error(app, capsys):
    assert main(["info", "nope"], app=app) == 1
    assert "unknown plugin id 'nope'" in capsys.readouterr().err


def test_missing_catalog_is_a_clean_error(tmp_path, capsys):
    bare = App(Paths.from_env({"HOME": str(tmp_path)}), Install(tmp_path / "prefix"))
    assert main(["search", "x"], app=bare) == 1
    assert "oalc catalog update" in capsys.readouterr().err


def test_install_passes_options(app, fake):
    assert main(["install", "acme.weather", "--newer", "--after", "custom/weather", "--bar", "DP-2", "-y"], app=app) == 0
    _, plugin_id, opts = fake.calls[0]
    assert plugin_id == "acme.weather"
    assert opts.newer and opts.yes and not opts.force
    assert opts.placement == Placement("after", "custom/weather", "DP-2")


def test_install_placements_are_exclusive(app, fake):
    with pytest.raises(SystemExit):
        main(["install", "acme.weather", "--after", "a", "--replace", "b"], app=app)


def test_remove(app, fake):
    fake.plugins = PLUGINS
    assert main(["remove", "acme.weather"], app=app) == 0
    assert fake.calls == [("remove", "acme.weather")]


def test_remove_by_purpose_with_yes(app, fake):
    fake.plugins = PLUGINS
    assert main(["remove", "forecast", "-y"], app=app) == 0
    assert fake.calls == [("remove", "acme.weather")]


def test_remove_by_purpose_off_a_tty_needs_yes(app, fake, capsys):
    fake.plugins = PLUGINS
    assert main(["remove", "forecast"], app=app) == 1
    assert fake.calls == []
    assert "acme.weather" in capsys.readouterr().err


def test_list(app, fake, capsys):
    app.out = sys.stdout  # capsys swaps sys.stdout after the (setup-phase) `app` fixture built it
    fake.rows = [{"id": "acme.weather", "commit": "a" * 40, "commitSource": "listing", "grade": "green",
                  "route": "text", "module": "custom/oalc-weather"}]
    assert main(["list"], app=app) == 0
    out = capsys.readouterr().out
    assert "acme.weather" in out and "custom/oalc-weather" in out and "host: stopped" in out


def test_bridge_click(app, monkeypatch, capsys):
    monkeypatch.setattr(cli.bridge, "click", lambda sock, plugin_id, button: {"ok": True})
    assert main(["bridge", "click", "acme.weather", "right"], app=app) == 0
    monkeypatch.setattr(cli.bridge, "click", lambda sock, plugin_id, button: {"ok": False, "error": "unknown"})
    assert main(["bridge", "click", "acme.weather"], app=app) == 1
    assert "unknown" in capsys.readouterr().err


def test_bridge_scroll_needs_a_direction(app):
    with pytest.raises(SystemExit):
        main(["bridge", "scroll", "acme.weather", "sideways"], app=app)


def test_host_enable_disable_dispatch(app):
    calls = []
    app.host = SimpleNamespace(enable=lambda: calls.append("enable"),
                               disable=lambda: calls.append("disable"))
    assert main(["host", "enable"], app=app) == 0
    assert main(["host", "disable"], app=app) == 0
    assert calls == ["enable", "disable"]


def test_host_errors_are_clean(app, monkeypatch, capsys):
    def down(sock, plugin_id):
        raise BridgeError("oalc host is not reachable")

    monkeypatch.setattr(cli.bridge, "tooltip", down)
    assert main(["bridge", "tooltip", "acme.weather"], app=app) == 1
    assert "oalc: oalc host is not reachable" in capsys.readouterr().err


from oalc.cli import resolve
from oalc.catalog import Catalog, CatalogError


def _catalog(app):
    return Catalog.load(app.paths.catalog_file)


def test_resolve_exact_id(app):
    assert resolve(_catalog(app), "acme.weather", interactive=False).id == "acme.weather"


def test_resolve_single_fuzzy_match(app):
    # "overview" only matches bob.overview
    assert resolve(_catalog(app), "overview", interactive=False).id == "bob.overview"


def test_resolve_no_match_raises(app):
    with pytest.raises(CatalogError, match="no plugin matches"):
        resolve(_catalog(app), "zzzznope", interactive=False)


def test_resolve_many_non_interactive_raises(app):
    # "bob" matches bob.clock and bob.overview
    with pytest.raises(CatalogError, match="matches 2 plugins"):
        resolve(_catalog(app), "bob", interactive=False)


def test_resolve_many_interactive_picks(app, capsys):
    picks = iter(["2"])
    entry = resolve(_catalog(app), "bob", interactive=True, prompt=lambda _: next(picks))
    out = capsys.readouterr().out
    assert "1" in out and "bob.clock" in out  # numbered list shown
    assert entry.id in ("bob.clock", "bob.overview")


def test_resolve_picker_cancel(app):
    with pytest.raises(CatalogError, match="cancelled"):
        resolve(_catalog(app), "bob", interactive=True, prompt=lambda _: "q")


def test_resolve_picker_reprompts_on_bad_input(app):
    picks = iter(["9", "x", "1"])
    entry = resolve(_catalog(app), "bob", interactive=True, prompt=lambda _: next(picks))
    assert entry.id in ("bob.clock", "bob.overview")


def test_resolve_exact_id_wins_over_builtin(app):
    # omarchy.clock is a built-in; an exact query for it is not installable, so it
    # is not returned by resolve — it falls through to search and errors/handles.
    with pytest.raises(CatalogError):
        resolve(_catalog(app), "omarchy.clock", interactive=False)


def test_install_by_exact_id(app, fake):
    assert main(["install", "acme.weather", "-y"], app=app) == 0
    assert fake.calls[0][1] == "acme.weather"


def test_install_by_name_single_match(app, fake):
    assert main(["install", "overview", "-y"], app=app) == 0
    assert fake.calls[0][1] == "bob.overview"


def test_install_ambiguous_name_with_yes_errors(app, fake, capsys):
    assert main(["install", "bob", "-y"], app=app) == 1
    assert "matches 2 plugins" in capsys.readouterr().err
    assert fake.calls == []


def test_install_no_place_flag(app, fake):
    assert main(["install", "acme.weather", "-y", "--no-place"], app=app) == 0
    _, plugin_id, opts = fake.calls[0]
    assert opts.no_place is True


def test_install_bar_flag_without_anchor(app, fake):
    assert main(["install", "acme.weather", "-y", "--bar", "DP-2"], app=app) == 0
    _, plugin_id, opts = fake.calls[0]
    assert opts.bar == "DP-2" and opts.placement is None


def test_install_unknown_name_clean_error(app, fake, capsys):
    assert main(["install", "zzzznope", "-y"], app=app) == 1
    assert "no plugin matches" in capsys.readouterr().err


def test_list_and_host_use_emoji_on_a_tty(tmp_path, catalog_file, monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    paths = Paths.from_env({"HOME": str(tmp_path / "home"), "OALC_RUNTIME_DIR": str(tmp_path / "rt")})
    paths.cache.mkdir(parents=True)
    paths.catalog_file.write_text(catalog_file.read_text())
    out = TtyStringIO()
    app = App(paths, Install(tmp_path / "prefix"), out=out)
    app.installer = FakeInstaller()
    app.installer.rows = [{"id": "acme.weather", "commit": "a" * 40, "commitSource": "listing",
                           "grade": "green", "route": "text", "module": "custom/oalc-weather"}]
    app.host = SimpleNamespace(active=lambda: False)
    assert main(["list"], app=app) == 0
    v = out.getvalue()
    assert "🟢 acme.weather" in v
    assert "host: ⚫ stopped" in v


class FakeDesktopForHost:
    name = "plasma"
    default_terminal = "konsole"

    def __init__(self, live=None, cached=None):
        self.live, self.cached = live, cached

    def geometry(self, live):
        answer = self.live if live else self.cached
        if isinstance(answer, Exception):
            raise answer
        return answer


class RecordingHost:
    def __init__(self, app):
        self.app, self.calls = app, []

    def write_env(self):
        self.calls.append("write_env")

    def start(self):
        self.calls.append("start")

    def restart(self):
        self.calls.append("restart")


def seed_shell_json(app):
    app.paths.shell_json.parent.mkdir(parents=True, exist_ok=True)
    app.paths.shell_json.write_text('{"version": 1, "bar": {"position": "top"}}')
    app.install.defaults_file.parent.mkdir(parents=True, exist_ok=True)
    app.install.defaults_file.write_text('{"version": 1}')


def test_sync_writes_env_and_geometry(app):
    app.desktop = FakeDesktopForHost(cached=Geometry("bottom", 52))
    seed_shell_json(app)
    assert main(["host", "sync"], app=app) == 0
    assert json.loads(app.paths.shell_json.read_text())["bar"]["position"] == "bottom"
    assert "size-horizontal = 52" in app.paths.shell_toml.read_text()
    assert 'OALC_DESKTOP="plasma"' in app.paths.host_env.read_text()


def test_sync_before_any_install_skips_geometry(app):
    app.desktop = FakeDesktopForHost(cached=Geometry("bottom", 52))
    assert main(["host", "sync"], app=app) == 0
    assert not app.paths.shell_json.exists()
    assert 'OALC_DESKTOP="plasma"' in app.paths.host_env.read_text()


def test_sync_falls_back_to_remembered_desktop(tmp_path):
    paths = Paths.from_env({"HOME": str(tmp_path)})
    remember(paths, "plasma")
    app = App(paths, Install(tmp_path / "prefix"), env={"HOME": str(tmp_path)})  # a systemd env without desktop vars
    assert app.desktop.name == "plasma"


def test_detection_remembers_the_desktop(tmp_path):
    paths = Paths.from_env({"HOME": str(tmp_path)})
    app = App(paths, Install(tmp_path / "prefix"), env={"XDG_CURRENT_DESKTOP": "KDE", "WAYLAND_DISPLAY": "wayland-1"})
    assert app.desktop.name == "plasma"
    assert remembered(paths) == "plasma"
    hypr = App(paths, Install(tmp_path / "prefix"), env={"HYPRLAND_INSTANCE_SIGNATURE": "x"})
    assert hypr.desktop.name == "hyprland"


def test_detection_error_without_memory(tmp_path):
    app = App(Paths.from_env({"HOME": str(tmp_path)}), Install(tmp_path / "prefix"), env={})
    with pytest.raises(DesktopError):
        app.desktop


def test_start_refreshes_geometry_live(app):
    app.desktop = FakeDesktopForHost(live=Geometry("bottom", 44), cached=Geometry("bottom", 52))
    app.host = RecordingHost(app)
    seed_shell_json(app)
    assert main(["host", "start"], app=app) == 0
    assert "size-horizontal = 44" in app.paths.shell_toml.read_text()
    assert app.host.calls == ["write_env", "start"]


def test_start_falls_back_to_cache_when_plasmashell_down(app):
    app.out = io.StringIO()
    app.desktop = FakeDesktopForHost(live=PlasmaError("x"), cached=Geometry("bottom", 52))
    app.host = RecordingHost(app)
    seed_shell_json(app)
    assert main(["host", "restart"], app=app) == 0
    assert "size-horizontal = 52" in app.paths.shell_toml.read_text()
    assert "using the last known panel size" in app.out.getvalue()
    assert app.host.calls == ["write_env", "restart"]


def test_list_does_not_detect_the_desktop(app, fake, capsys):
    app.env = {}  # no desktop: list and status must still work
    app.out = sys.stdout
    assert main(["list"], app=app) == 0


def test_list_works_where_no_desktop_is_detected(tmp_path):
    out = io.StringIO()
    app = App(Paths.from_env({"HOME": str(tmp_path)}), Install(tmp_path / "prefix"), out=out, env={})
    app.host = SimpleNamespace(active=lambda: False)  # no systemctl; the real Installer lists
    assert main(["list"], app=app) == 0
    assert "no plugins installed" in out.getvalue()


from oalc.installer import Installed
from oalc.cli import resolve_installed

PLUGINS = [
    Installed("acme.weather", "Weather", "Forecast in the bar"),
    Installed("bob.clock", "Clock", "Big clock"),
    Installed("bob.overview", "Overview", "Workspace overview"),
]


def no_prompt(text):
    raise AssertionError(f"unexpected prompt: {text}")


def answers(*replies):
    shown = []
    queue = list(replies)

    def prompt(text):
        shown.append(text)
        return queue.pop(0)
    prompt.shown = shown
    return prompt


def test_resolve_installed_exact_id_needs_no_confirmation(app):
    assert resolve_installed(PLUGINS, "bob.clock", interactive=True, yes=False, out=app.out, prompt=no_prompt) == "bob.clock"


def test_resolve_installed_single_match_asks_first(app):
    out = io.StringIO()
    prompt = answers("y")
    assert resolve_installed(PLUGINS, "forecast", interactive=True, yes=False, out=out, prompt=prompt) == "acme.weather"
    assert "acme.weather" in out.getvalue() and "Forecast in the bar" in out.getvalue()
    assert len(prompt.shown) == 1 and "acme.weather" in prompt.shown[0]


@pytest.mark.parametrize("reply", ["", "n", "no", "q"])
def test_resolve_installed_single_match_declined(app, reply):
    with pytest.raises(CatalogError, match="cancelled"):
        resolve_installed(PLUGINS, "forecast", interactive=True, yes=False, out=io.StringIO(), prompt=answers(reply))


def test_resolve_installed_single_match_eof_cancels(app):
    def eof(text):
        raise EOFError

    with pytest.raises(CatalogError, match="cancelled"):
        resolve_installed(PLUGINS, "forecast", interactive=True, yes=False, out=io.StringIO(), prompt=eof)


def test_resolve_installed_single_match_with_yes(app):
    assert resolve_installed(PLUGINS, "forecast", interactive=False, yes=True, out=io.StringIO(),
                             prompt=no_prompt) == "acme.weather"


def test_resolve_installed_single_match_off_a_tty_without_yes(app):
    with pytest.raises(CatalogError, match="acme.weather.*-y"):
        resolve_installed(PLUGINS, "forecast", interactive=False, yes=False, out=io.StringIO(), prompt=no_prompt)


def test_resolve_installed_many_matches_pick_one(app):
    out = io.StringIO()
    picked = resolve_installed(PLUGINS, "bob", interactive=True, yes=False, out=out, prompt=answers("2"))
    assert picked == "bob.overview"
    assert "bob.clock" in out.getvalue() and "bob.overview" in out.getvalue() and "acme.weather" not in out.getvalue()


@pytest.mark.parametrize("interactive, yes", [(False, False), (False, True), (True, True)])
def test_resolve_installed_many_matches_without_a_picker_lists_them(app, interactive, yes):
    with pytest.raises(CatalogError, match="bob.clock.*bob.overview"):
        resolve_installed(PLUGINS, "bob", interactive=interactive, yes=yes, out=io.StringIO(), prompt=no_prompt)


def test_resolve_installed_no_match(app):
    with pytest.raises(CatalogError, match="no installed plugin matches 'zzz'"):
        resolve_installed(PLUGINS, "zzz", interactive=True, yes=False, out=io.StringIO(), prompt=no_prompt)
