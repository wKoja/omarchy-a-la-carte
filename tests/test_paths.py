from pathlib import Path

from oalc.paths import SOURCE_ROOT, Install, Paths


def test_defaults_under_home():
    p = Paths.from_env({"HOME": "/home/u"})
    assert p.config == Path("/home/u/.config/oalc")
    assert p.state == Path("/home/u/.local/state/oalc")
    assert p.cache == Path("/home/u/.cache/oalc")
    assert p.data == Path("/home/u/.local/share/oalc")


def test_xdg_overrides():
    p = Paths.from_env({"HOME": "/home/u", "XDG_CONFIG_HOME": "/cfg", "XDG_CACHE_HOME": "/c"})
    assert p.config == Path("/cfg/oalc")
    assert p.cache == Path("/c/oalc")


def test_derived_paths():
    p = Paths.from_env({"HOME": "/home/u"})
    assert p.catalog_file == Path("/home/u/.cache/oalc/catalog.json")
    assert p.sources_dir == Path("/home/u/.cache/oalc/sources")
    assert p.staged_dir == Path("/home/u/.local/share/oalc/staged")
    assert p.plugins_dir == Path("/home/u/.config/oalc/plugins")


def test_runtime_and_waybar_dirs():
    p = Paths.from_env({"HOME": "/home/u", "XDG_RUNTIME_DIR": "/run/user/7"})
    assert p.runtime == Path("/run/user/7/oalc")
    assert p.socket == Path("/run/user/7/oalc/bridge.sock")
    assert p.host_env == Path("/run/user/7/oalc/host.env")
    assert p.frame("acme.x") == Path("/run/user/7/oalc/acme.x.png")
    assert p.waybar == Path("/home/u/.config/waybar")


def test_runtime_override():
    p = Paths.from_env({"HOME": "/home/u", "XDG_RUNTIME_DIR": "/run/user/7", "OALC_RUNTIME_DIR": "/tmp/rt"})
    assert p.runtime == Path("/tmp/rt")


def test_waybar_dir_follows_xdg_config_home():
    assert Paths.from_env({"HOME": "/home/u", "XDG_CONFIG_HOME": "/cfg"}).waybar == Path("/cfg/waybar")


def test_oalc_files():
    p = Paths.from_env({"HOME": "/home/u"})
    assert p.shell_json == Path("/home/u/.config/oalc/shell.json")
    assert p.shell_toml == Path("/home/u/.config/oalc/shell.toml")
    assert p.settings_file == Path("/home/u/.config/oalc/oalc.toml")
    assert p.installed_file == Path("/home/u/.local/state/oalc/installed.json")


def test_install_prefix_from_env():
    i = Install.locate({"OALC_PREFIX": "/usr", "HOME": "/home/u"})
    assert i.shell_dir == Path("/usr/share/oalc/host/shell")
    assert i.defaults_file == Path("/usr/share/oalc/host/config/omarchy/shell.json")
    assert i.shim_dir == Path("/usr/lib/oalc/shims")
    assert i.launcher == Path("/usr/lib/oalc/oalc-host")
    assert i.waybar_module == Path("/usr/lib/oalc/oalc_waybar.so")
    assert i.oalc_bin == Path("/usr/bin/oalc")


def test_install_defaults_to_home_local():
    assert Install.locate({"HOME": "/home/u"}).prefix == Path("/home/u/.local")


def test_shims_fall_back_to_source_tree(tmp_path):
    assert Install(tmp_path).shims == SOURCE_ROOT / "host" / "shims"


def test_installed_shims_win(tmp_path):
    (tmp_path / "lib/oalc/shims").mkdir(parents=True)
    assert Install(tmp_path).shims == tmp_path / "lib/oalc/shims"


def test_desktop_paths():
    p = Paths.from_env({"HOME": "/h"})
    assert p.desktop_file == Path("/h/.local/state/oalc/desktop")
    assert p.plasma_geometry_file == Path("/h/.local/state/oalc/plasma-panel.json")
    assert p.plasma_appletsrc == Path("/h/.config/plasma-org.kde.plasma.desktop-appletsrc")


def test_host_dirs_override(tmp_path):
    # The host unit's ExecStartPre (`oalc host sync`) inherits these from host.env:
    # keep the dirs the host was started with rather than re-deriving them.
    p = Paths.from_env({"HOME": "/h", "OALC_CONFIG_DIR": "/x/cfg", "OALC_STATE_DIR": "/x/state"})
    assert p.config == Path("/x/cfg")
    assert p.state == Path("/x/state")
    assert p.installed_file == Path("/x/state/installed.json")
    assert p.plasma_appletsrc == Path("/h/.config/plasma-org.kde.plasma.desktop-appletsrc")
    assert p.waybar == Path("/h/.config/waybar")
