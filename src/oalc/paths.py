import os
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

APP = "oalc"
# The checkout this module runs from; used when nothing is installed yet.
SOURCE_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Paths:
    config: Path
    state: Path
    cache: Path
    data: Path
    runtime: Path
    waybar: Path
    xdg_config: Path | None = None  # None: config's parent
    # Where Waybar looks for its config and style, in its order (Config::CONFIG_DIRS);
    # empty: just `waybar`. /etc/xdg/waybar is left out: oalc doesn't edit system files.
    waybar_dirs: tuple[Path, ...] = ()

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Paths":
        env = os.environ if env is None else env
        home = Path(env.get("HOME") or Path.home())

        def base(var: str, fallback: str) -> Path:
            value = env.get(var)
            return Path(value) if value else home / fallback

        def override(var: str, default: Path) -> Path:
            # OALC_CONFIG_DIR/OALC_STATE_DIR come from host.env when the host unit runs
            # `oalc host sync`: keep the dirs the host was started with.
            return Path(env[var]) if env.get(var) else default

        runtime_base = Path(env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
        waybar_dirs = [base("XDG_CONFIG_HOME", ".config") / "waybar", home / ".config/waybar", home / "waybar"]
        if env.get("WAYBAR_CONFIG_DIR"):
            waybar_dirs.insert(0, Path(env["WAYBAR_CONFIG_DIR"]))
        return cls(
            config=override("OALC_CONFIG_DIR", base("XDG_CONFIG_HOME", ".config") / APP),
            state=override("OALC_STATE_DIR", base("XDG_STATE_HOME", ".local/state") / APP),
            cache=base("XDG_CACHE_HOME", ".cache") / APP,
            data=base("XDG_DATA_HOME", ".local/share") / APP,
            runtime=Path(env["OALC_RUNTIME_DIR"]) if env.get("OALC_RUNTIME_DIR") else runtime_base / APP,
            waybar=base("XDG_CONFIG_HOME", ".config") / "waybar",
            xdg_config=base("XDG_CONFIG_HOME", ".config"),
            waybar_dirs=tuple(dict.fromkeys(waybar_dirs)),
        )

    @property
    def catalog_file(self) -> Path:
        return self.cache / "catalog.json"

    @property
    def sources_dir(self) -> Path:
        return self.cache / "sources"

    @property
    def staged_dir(self) -> Path:
        return self.data / "staged"

    @property
    def plugins_dir(self) -> Path:
        return self.config / "plugins"

    @property
    def shell_json(self) -> Path:
        return self.config / "shell.json"

    @property
    def shell_toml(self) -> Path:
        return self.config / "shell.toml"

    @property
    def settings_file(self) -> Path:
        return self.config / "oalc.toml"

    @property
    def installed_file(self) -> Path:
        return self.state / "installed.json"

    @property
    def socket(self) -> Path:
        return self.runtime / "bridge.sock"

    @property
    def host_env(self) -> Path:
        return self.runtime / "host.env"

    def frame(self, plugin_id: str) -> Path:
        return self.runtime / f"{plugin_id}.png"

    @property
    def desktop_file(self) -> Path:
        return self.state / "desktop"

    @property
    def plasma_geometry_file(self) -> Path:
        return self.state / "plasma-panel.json"

    @property
    def plasma_appletsrc(self) -> Path:
        # Plasma's panel layout, in XDG_CONFIG_HOME.
        return (self.xdg_config or self.config.parent) / "plasma-org.kde.plasma.desktop-appletsrc"


@dataclass(frozen=True)
class Install:
    """Where `make install` put oalc's non-Python parts."""

    prefix: Path

    @classmethod
    def locate(cls, env: Mapping[str, str] | None = None) -> "Install":
        env = os.environ if env is None else env
        if env.get("OALC_PREFIX"):
            return cls(Path(env["OALC_PREFIX"]))
        try:
            return cls(Path(import_module("oalc._prefix").PREFIX))
        except ImportError:
            return cls(Path(env.get("HOME") or Path.home()) / ".local")

    @property
    def host_dir(self) -> Path:
        return self.prefix / "share/oalc/host"

    @property
    def shell_dir(self) -> Path:
        return self.host_dir / "shell"

    @property
    def defaults_file(self) -> Path:
        return self.host_dir / "config/omarchy/shell.json"

    @property
    def lib_dir(self) -> Path:
        return self.prefix / "lib/oalc"

    @property
    def shim_dir(self) -> Path:
        return self.lib_dir / "shims"

    @property
    def launcher(self) -> Path:
        return self.lib_dir / "oalc-host"

    @property
    def waybar_module(self) -> Path:
        return self.lib_dir / "oalc_waybar.so"

    @property
    def oalc_bin(self) -> Path:
        return self.prefix / "bin/oalc"

    @property
    def shims(self) -> Path:
        """Installed stand-ins, or the checkout's when running from source."""
        if self.shim_dir.is_dir():
            return self.shim_dir
        return SOURCE_ROOT / "host" / "shims"
