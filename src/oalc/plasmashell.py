"""plasmashell's scripting interface (org.kde.PlasmaShell.evaluateScript), over D-Bus.

Every script prints exactly one JSON value, which Python parses. Values go into
the JavaScript through json.dumps, never by hand-quoting. The calls are the
ones verified on Plasma 6.8 (spec section 3, "Verified scripting calls"): add,
configure, reorder and remove all take effect live.
"""
import json
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

APPLET = "oalc.widget"
TRAY = "org.kde.plasma.systemtray"
BUSCTL = ["busctl", "--user", "--json=short", "call", "org.kde.plasmashell", "/PlasmaShell",
          "org.kde.PlasmaShell", "evaluateScript", "s"]
SCRIPT_ERROR = "Call failed: Error: "

# Every containment a widget can live in: the panels, and the desktops (a widget
# dragged off a panel in Edit Mode lands on the desktop).
ALL = "panels().concat(desktops())"

# Finds a widget by id in one containment, or in any of them.
FIND = f"""
function findIn(p, id) {{ var r = null; p.widgets().forEach(function (w) {{ if (w.id === id) r = w; }}); return r; }}
function findAnywhere(id) {{ var r = null; {ALL}.forEach(function (p) {{ r = r || findIn(p, id); }}); return r; }}
"""


class PlasmaError(Exception):
    pass


@dataclass(frozen=True)
class Applet:
    id: int
    type: str
    index: int
    plugin_id: str  # "" unless type == APPLET


@dataclass(frozen=True)
class Panel:
    id: int
    screen: int
    location: str  # "top" | "bottom" | "left" | "right"
    height: int  # thickness, without the floating margin
    floating: bool
    applets: tuple[Applet, ...]
    is_desktop: bool = False  # a desktop containment, not a panel


def _config_writes(route: str, scale: int) -> str:
    return (f'w.currentConfigGroup = ["General"]; '
            f'w.writeConfig("route", {json.dumps(route)}); w.writeConfig("scale", {json.dumps(scale)});')


@dataclass
class PlasmaShell:
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run

    def evaluate(self, script: str) -> str:
        """Run `script` in plasmashell and return what it printed."""
        try:
            proc = self.run([*BUSCTL, script], capture_output=True, text=True, timeout=10)
        except FileNotFoundError as exc:
            raise PlasmaError("busctl not found (systemd)") from exc
        except subprocess.TimeoutExpired as exc:
            raise PlasmaError("can't reach Plasma's desktop shell (plasmashell): no reply in 10s") from exc
        if proc.returncode != 0:
            message = (proc.stderr or proc.stdout or "").strip()
            if message.startswith(SCRIPT_ERROR):
                first = message[len(SCRIPT_ERROR):].splitlines()[0]
                raise PlasmaError(f"plasmashell rejected oalc's script: {first}")
            raise PlasmaError(f"can't reach Plasma's desktop shell (plasmashell): {message or 'busctl failed'}")
        try:
            return str(json.loads(proc.stdout)["data"][0])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise PlasmaError(f"unexpected reply from plasmashell: {proc.stdout!r}") from exc

    def _json(self, script: str):
        text = self.evaluate(script)
        try:
            return json.loads(text)
        except ValueError as exc:
            raise PlasmaError(f"unexpected reply from plasmashell: {text!r}") from exc

    def panels(self) -> list[Panel]:
        """The panels, then the desktop containments (is_desktop), with their widgets."""
        data = self._json(f"""
function describe(p, isDesktop) {{
  return {{id: p.id, screen: p.screen, location: isDesktop ? "desktop" : p.location,
    height: isDesktop ? 0 : p.height, floating: !isDesktop && !!p.floating, isDesktop: isDesktop,
    applets: p.widgets().map(function (w) {{
      var pid = "";
      if (w.type === {json.dumps(APPLET)}) {{ w.currentConfigGroup = ["General"]; pid = String(w.readConfig("pluginId") || ""); }}
      return {{id: w.id, type: w.type, index: w.index, pluginId: pid}};
    }})}};
}}
var out = panels().map(function (p) {{ return describe(p, false); }})
  .concat(desktops().map(function (d) {{ return describe(d, true); }}));
print(JSON.stringify(out));
""")
        try:
            return [
                Panel(int(p["id"]), int(p["screen"]), str(p["location"]), int(p["height"]), bool(p["floating"]),
                      tuple(Applet(int(a["id"]), str(a["type"]), int(a["index"]), str(a["pluginId"])) for a in p["applets"]),
                      bool(p.get("isDesktop", False)))
                for p in data
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise PlasmaError(f"unexpected panel list from plasmashell: {data!r}") from exc

    def add_applet(self, panel_id: int, plugin_id: str, route: str, scale: int) -> int:
        """Add an oalc widget for `plugin_id` to the panel; returns its applet id."""
        new_id = self._json(f"""
var p = panelById({int(panel_id)});
if (!p) throw new Error("no panel {int(panel_id)}");
var w = p.addWidget({json.dumps(APPLET)});
w.currentConfigGroup = ["General"]; w.writeConfig("pluginId", {json.dumps(plugin_id)});
{_config_writes(route, scale)}
print(JSON.stringify(w.id));
""")
        if not isinstance(new_id, int):
            raise PlasmaError(f"unexpected reply from plasmashell: {new_id!r}")
        return new_id

    def configure(self, applet_id: int, route: str, scale: int) -> None:
        found = self._json(f"""{FIND}
var w = findAnywhere({int(applet_id)});
if (w) {{ {_config_writes(route, scale)} }}
print(JSON.stringify(!!w));
""")
        if found is not True:
            raise PlasmaError(f"no Plasma widget {applet_id} to configure")

    def move_before(self, panel_id: int, applet_id: int, anchor_id: int) -> bool:
        """Put the applet just before `anchor_id`. True when it took effect live."""
        return self._json(f"""{FIND}
var p = panelById({int(panel_id)});
var w = p ? findIn(p, {int(applet_id)}) : null;
var anchor = p ? findIn(p, {int(anchor_id)}) : null;
if (!w || !anchor) throw new Error("no widget {int(applet_id)} or {int(anchor_id)} in panel {int(panel_id)}");
var target = anchor.index;
w.index = target;
print(JSON.stringify(w.index === target));
""") is True

    def remove_applets(self, applet_ids: list[int]) -> bool:
        """Remove these applets from every panel. True when it took effect live."""
        ids = json.dumps([int(i) for i in applet_ids])
        return self._json(f"""
var ids = {ids};
{ALL}.forEach(function (p) {{
  p.widgets().forEach(function (w) {{ if (ids.indexOf(w.id) !== -1) w.remove(); }});
}});
print(JSON.stringify(true));
""") is True

    def restart(self) -> None:
        """Restart plasmashell (its panels and desktop blank for a second or two)."""
        try:
            proc = self.run(["systemctl", "--user", "restart", "plasma-plasmashell"], capture_output=True, text=True)
        except FileNotFoundError as exc:
            raise PlasmaError("systemctl not found") from exc
        if proc.returncode != 0:
            raise PlasmaError(f"restarting plasmashell failed: {(proc.stderr or '').strip()}")
