"""Which desktop oalc is running on, and what each desktop must provide.

Hyprland puts bar widgets in Waybar; KDE Plasma puts them in Plasma's own
panel. Everything desktop-specific sits behind the `Desktop` protocol, so the
installer and the CLI don't care which one they're talking to.
"""
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from oalc.paths import Paths

if TYPE_CHECKING:
    from oalc.installer import InstallOptions

DESKTOPS = ("hyprland", "plasma")
LABELS = {"hyprland": "Hyprland", "plasma": "KDE Plasma"}


class DesktopError(Exception):
    pass


@dataclass(frozen=True)
class Geometry:
    """Where the host's hidden bar sits: the screen edge and its thickness in px."""

    position: str  # "top" | "bottom"
    size: int


class Desktop(Protocol):
    name: str
    default_terminal: str

    def check_options(self, opts: "InstallOptions") -> None:
        """Raise InstallError for install options this desktop doesn't support."""

    def preflight(self) -> None:
        """Raise InstallError when something this desktop needs isn't installed."""

    def geometry(self, live: bool) -> Geometry | None:
        """The hidden bar's geometry. live: ask the running bar (and remember the
        answer); otherwise use what was remembered, or None if nothing was."""

    def place(self, plugin_id: str, route: str, scale: int, section: str, opts: "InstallOptions", record: dict) -> None:
        """Show the plugin's bar widget in this desktop's bar; note what was done in `record`."""

    def unplace(self, plugin_id: str, record: dict) -> None:
        """Take the plugin's bar widget out of this desktop's bar."""


class LazyDesktop:
    """Stands in for the session's desktop and looks it up on first use, so commands
    that never touch the bar (`oalc list`) work where no desktop can be detected."""

    def __init__(self, resolve: Callable[[], "Desktop"]):
        self._resolve = resolve

    def __getattr__(self, name: str):
        return getattr(self._resolve(), name)


def detect(env: Mapping[str, str]) -> str:
    if forced := env.get("OALC_DESKTOP"):
        if forced not in DESKTOPS:
            raise DesktopError(f"OALC_DESKTOP={forced} isn't one of: {', '.join(DESKTOPS)}")
        return forced
    if env.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    current = env.get("XDG_CURRENT_DESKTOP", "")
    if "KDE" in current.split(":"):
        if env.get("WAYLAND_DISPLAY") or env.get("XDG_SESSION_TYPE") == "wayland":
            return "plasma"
        raise DesktopError("KDE Plasma on X11 isn't supported; log in to a Plasma (Wayland) session")
    raise DesktopError(
        f"oalc supports Hyprland and KDE Plasma (Wayland); this session is {current or 'unknown'}. "
        "Set OALC_DESKTOP=hyprland or plasma to override"
    )


def remember(paths: Paths, name: str) -> None:
    """Record the desktop of the last successful detection, for sessions that can't tell."""
    paths.desktop_file.parent.mkdir(parents=True, exist_ok=True)
    paths.desktop_file.write_text(name + "\n")


def remembered(paths: Paths) -> str | None:
    try:
        name = paths.desktop_file.read_text().strip()
    except OSError:
        return None
    return name if name in DESKTOPS else None
