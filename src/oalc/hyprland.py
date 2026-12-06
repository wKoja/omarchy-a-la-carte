"""Hyprland: bar widgets are Waybar modules (the original oalc behaviour)."""
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, TextIO

from oalc.desktop import Geometry
from oalc.paths import Install, Paths
from oalc.settings import Settings
from oalc.waybar import Placement, Waybar, WaybarError, module_name, pixel_module, text_module

if TYPE_CHECKING:
    from oalc.installer import InstallOptions


@dataclass
class HyprlandDesktop:
    paths: Paths
    install: Install
    settings: Settings
    waybar: Waybar
    out: TextIO

    name = "hyprland"
    default_terminal = "xdg-terminal-exec"

    def say(self, text: str = "") -> None:
        print(text, file=self.out)

    def check_options(self, opts: "InstallOptions") -> None:
        pass  # every placement option is Waybar's

    def preflight(self) -> None:
        pass

    def geometry(self, live: bool) -> Geometry | None:
        if self.settings.waybar_height is None:
            if not live:
                return None
            self.settings.waybar_height = self.waybar.detect_height()
            self.settings.save(self.paths.settings_file)
            self.say(f"Waybar height: {self.settings.waybar_height}px (saved as [waybar] height in {self.paths.settings_file})")
        # The hidden bar sits on the same edge as Waybar, so plugin panels open next to it.
        position = self.waybar.detect_position()
        if position in ("left", "right"):
            self.say(f"Waybar is vertical (position {position}); oalc supports horizontal bars only, "
                     "so plugin panels open as if it were at the top")
            position = "top"
        return Geometry(position, self.settings.waybar_height)

    def place(self, plugin_id: str, route: str, scale: int, section: str, opts: "InstallOptions", record: dict) -> None:
        old = record.get("module")
        prefix = "custom/" if route == "text" else "cffi/"
        if old and not old.startswith(prefix):
            self._remove_from_waybar(record)  # the route changed; the old module goes
            old = None
        name = old or module_name(plugin_id, route, set(self.waybar.modules()))
        if route == "text":
            definition = text_module(self.install.oalc_bin, plugin_id)
        else:
            definition = pixel_module(self.install.waybar_module, plugin_id, self.settings.waybar_height, scale)
        placement = opts.placement
        if record.get("placement"):
            placement = None  # placed by an earlier install; keep it
        elif placement is None and not opts.no_place:
            placement = Placement("append", section=section, bar=opts.bar)  # default: the plugin's section
        try:
            placed = self.waybar.add(name, definition, placement)
        except WaybarError as exc:
            self.say(str(exc))
            placed = False
        if placed:
            record["placement"] = asdict(placement)
        elif not record.get("placement"):
            self.say(f'Waybar module "{name}" is defined; put it in a modules list in your Waybar config to show it.')
        record["module"] = name
        stale = route == "pixel" and self.waybar.module_is_stale(self.install.waybar_module)
        self.waybar.reload(restart=stale)

    def unplace(self, plugin_id: str, record: dict) -> None:
        if record.get("module"):
            self._remove_from_waybar(record)
        if self.waybar.drop_modules_for(plugin_id):  # safety net: an orphaned module a failed install left behind
            self.waybar.reload()

    def _remove_from_waybar(self, record: dict) -> None:
        name, placement = record["module"], record.get("placement")
        try:
            self.waybar.remove(name, Placement(**placement) if placement else None)
        except WaybarError as exc:
            self.say(str(exc))
        if not placement:
            self.say(f'Take "{name}" out of your Waybar modules list if you added it by hand.')
        self.waybar.reload()
        record["module"] = None
        record["placement"] = None
