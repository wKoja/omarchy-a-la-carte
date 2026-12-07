import difflib
import json
import os
import shlex
import signal
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TextIO

from oalc import backup, jsonspan
from oalc.jsonspan import JsonSpanError, Span
from oalc.paths import Paths

MODULE_LISTS = ("modules-left", "modules-center", "modules-right")
CONFIG_NAMES = ("config", "config.jsonc")  # Waybar's order (Config::load)
# Waybar loads style-dark.css / style-light.css instead of style.css when the desktop
# reports a dark or light appearance (Client::getStyle).
STYLE_NAMES = ("style.css", "style-dark.css", "style-light.css")
# What oalc wrote before its import became absolute. A relative import breaks Waybar's
# style (and Waybar with it) when the style sheet isn't next to oalc.css, or when Waybar
# loads it as data because it has #rrggbbaa colours.
OLD_CSS_IMPORT = '@import "oalc.css";'
OALC_CSS = """/* Managed by oalc; rewritten on every install. Every oalc module carries the
   `oalc` class. Override this in your own style.css to match your theme, e.g.
   #custom-oalc-weather-radar or .oalc { padding: 2px 12px; border: ...; }. */
.oalc {
    padding: 0 8px;
}
.oalc-down {
    opacity: 0.4;
}
"""
DEFAULT_HEIGHT = 30


class WaybarError(Exception):
    pass


class ManualEdit(WaybarError):
    """oalc can't edit the file safely; the message says what to add by hand."""


@dataclass(frozen=True)
class Placement:
    mode: str  # "after" | "before" | "replace" | "append"
    anchor: str = ""  # an existing module (for after/before/replace)
    bar: str | None = None  # output name; None: first bar that lists `anchor`, or all bars for append
    section: str | None = None  # for mode "append": the modules-<section> to append to


def module_name(plugin_id: str, route: str, taken: set[str]) -> str:
    base = plugin_id.rsplit(".", 1)[-1]
    kind = "custom" if route == "text" else "cffi"
    name, n = f"{kind}/oalc-{base}", 2
    while name in taken:
        name, n = f"{kind}/oalc-{base}-{n}", n + 1
    return name


def text_module(oalc_bin: Path | str, plugin_id: str) -> dict:
    bridge = f"{shlex.quote(str(oalc_bin))} bridge"
    return {
        "exec": f"{bridge} watch {plugin_id}",
        "return-type": "json",
        "on-click": f"{bridge} click {plugin_id} left",
        "on-click-middle": f"{bridge} click {plugin_id} middle",
        "on-click-right": f"{bridge} click {plugin_id} right",
        "on-scroll-up": f"{bridge} scroll {plugin_id} up",
        "on-scroll-down": f"{bridge} scroll {plugin_id} down",
    }


def pixel_module(module_path: Path | str, plugin_id: str, bar_height: int, scale: int) -> dict:
    crop = max(1, bar_height - 4)
    module = {"module_path": str(module_path), "id": plugin_id, "crop-height": crop}
    if scale > 1:
        # 2x frames of icon art: keep the centre, at 1:1 pixels.
        module["crop-width"] = crop
    return module


# --- text splices on the user's config ----------------------------------------


def bars(text: str) -> list[Span]:
    root = jsonspan.parse(text)
    if isinstance(root.value, dict):
        return [root]
    if isinstance(root.value, list):
        return [item for item in root.items if isinstance(item.value, dict)]
    raise JsonSpanError("the config is neither a bar object nor an array of bars")


def add_include(text: str, path: str) -> str:
    for bar in reversed(bars(text)):  # splice from the end so earlier offsets stay valid
        text = _add_include(text, bar, path)
    return text


def _add_include(text: str, bar: Span, path: str) -> str:
    quoted = json.dumps(path)
    current = bar.members.get("include")
    if current is None:
        if not bar.key_starts:
            return text[: bar.start + 1] + f'"include": [{quoted}]' + text[bar.start + 1 :]
        first = min(bar.key_starts.values())
        indent = text[text.rfind("\n", 0, first) + 1 : first]
        separator = " " if indent.strip() else "\n" + indent
        return text[:first] + f'"include": [{quoted}],{separator}' + text[first:]
    if isinstance(current.value, list):
        if path in current.value:
            return text
        if current.items:
            last = current.items[-1]
            return text[: last.end] + f", {quoted}" + text[last.end :]
        return text[: current.start + 1] + quoted + text[current.start + 1 :]
    if current.value == path:
        return text
    if isinstance(current.value, str):
        return text[: current.start] + f"[{text[current.start:current.end]}, {quoted}]" + text[current.end :]
    raise ManualEdit(f'"include" has an unexpected type; add {quoted} to it by hand')


def on_output(bar: dict, name: str | None, env: Mapping[str, str] = os.environ) -> bool:
    """Whether Waybar shows this bar on output `name` (None: any output).

    Mirrors Waybar's isValidOutput: no "output" shows the bar everywhere; "!X" excludes
    X; "*" in a list matches any output; "$VAR" names an environment variable.
    """
    if name is None:
        return True

    def matches(output: str) -> bool:
        if output.startswith("$") and output[1:] in env:
            return env[output[1:]] == name
        return output == name

    output = bar.get("output")
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, str):
                continue
            if item.startswith("!"):
                if matches(item[1:]):
                    return False
                continue
            if matches(item) or item.startswith("*"):
                return True
        return False
    if isinstance(output, str) and output:
        return not matches(output[1:]) if output.startswith("!") else matches(output)
    return True


def _shown_lists(bar: Span) -> list[Span]:
    """The bar's modules lists, then the "modules" of every group they show (nested too)."""
    lists = [bar.members[key] for key in MODULE_LISTS
             if key in bar.members and isinstance(bar.members[key].value, list)]
    seen: set[str] = set()
    for modules in lists:  # grows as groups are found
        for name in modules.value:
            group = bar.members.get(name) if isinstance(name, str) and name.startswith("group/") else None
            if name in seen or group is None or not isinstance(group.value, dict):
                continue
            seen.add(name)
            inner = group.members.get("modules")
            if inner is not None and isinstance(inner.value, list):
                lists.append(inner)
    return lists


def _find(text: str, module: str, output: str | None) -> tuple[Span, int] | None:
    for bar in bars(text):
        if not on_output(bar.value, output):
            continue
        for modules in _shown_lists(bar):
            for index, item in enumerate(modules.items):
                if item.value == module:
                    return modules, index
    return None


def place(text: str, module: str, placement: Placement) -> str:
    found = _find(text, placement.anchor, placement.bar)
    if found is None:
        where = f" on output {placement.bar}" if placement.bar else ""
        raise WaybarError(f"no bar{where} lists the module '{placement.anchor}'")
    modules, index = found
    item = modules.items[index]
    quoted = json.dumps(module)
    if placement.mode == "after":
        return text[: item.end] + ", " + quoted + text[item.end :]
    if placement.mode == "before":
        return text[: item.start] + quoted + ", " + text[item.start :]
    if placement.mode == "replace":
        return text[: item.start] + quoted + text[item.end :]
    raise WaybarError(f"unknown placement '{placement.mode}'")


def unplace(text: str, module: str, placement: Placement) -> str:
    """Undo `place`. Restores the original bytes when nothing else changed."""
    found = _find(text, module, placement.bar)
    if found is None:
        return text  # already taken out by hand
    modules, index = found
    item = modules.items[index]
    if placement.mode == "replace":
        return text[: item.start] + json.dumps(placement.anchor) + text[item.end :]
    if placement.mode == "before" and index + 1 < len(modules.items):
        return text[: item.start] + text[modules.items[index + 1].start :]
    if index > 0:
        return text[: modules.items[index - 1].end] + text[item.end :]
    if index + 1 < len(modules.items):
        return text[: item.start] + text[modules.items[index + 1].start :]
    return text[: item.start] + text[item.end :]


def _target_list(bar: Span, section: str) -> Span | None:
    """The bar's modules-<section> list, else modules-right/center/left, else None."""
    for key in (f"modules-{section}", "modules-right", "modules-center", "modules-left"):
        span = bar.members.get(key)
        if span is not None and isinstance(span.value, list):
            return span
    return None


def append_to_section(text: str, module: str, section: str, bar: str | None = None) -> str:
    """Insert `module` before the last item of each bar's declared section (with fallback),
    so it never becomes the last/rightmost widget. Splices bars from the end so earlier
    offsets stay valid. Idempotent.
    """
    quoted = json.dumps(module)
    found = False
    for span in reversed(bars(text)):
        if bar is not None and not on_output(span.value, bar):
            continue
        target = _target_list(span, section)
        if target is None:
            continue
        found = True
        if module in target.value:
            continue
        items = target.items
        if len(items) >= 2:  # before the last item, left separator (byte-exact removal)
            at = items[-2].end
            text = text[:at] + f", {quoted}" + text[at:]
        elif len(items) == 1:  # before the only item, right separator
            at = items[0].start
            text = text[:at] + f"{quoted}, " + text[at:]
        else:  # empty list
            at = target.start + 1
            text = text[:at] + quoted + text[at:]
    if not found:
        where = f" on output {bar}" if bar else ""
        raise WaybarError(
            f"no bar{where} in the config has a modules list to put \"{module}\" in "
            "(if your modules lists are in an included file, add it there)"
        )
    return text


def remove_everywhere(text: str, module: str, bar: str | None = None) -> str:
    """Remove `module` from every modules list of every bar. Byte-exact when nothing else changed."""
    cuts: list[tuple[int, int]] = []
    for span in bars(text):
        if bar is not None and not on_output(span.value, bar):
            continue
        for key in MODULE_LISTS:
            modules = span.members.get(key)
            if modules is None or not isinstance(modules.value, list):
                continue
            for index, item in enumerate(modules.items):
                if item.value != module:
                    continue
                if index > 0:
                    cuts.append((modules.items[index - 1].end, item.end))
                elif index + 1 < len(modules.items):
                    cuts.append((item.start, modules.items[index + 1].start))
                else:
                    cuts.append((item.start, item.end))
                break  # oalc places a module at most once per list; taking the first
                # occurrence keeps the cuts non-overlapping even on a hand-edited config
    for start, end in sorted(cuts, reverse=True):
        text = text[:start] + text[end:]
    return text


# --- files and the running Waybar ---------------------------------------------


@dataclass
class Waybar:
    paths: Paths
    out: TextIO
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run
    spawn: Callable[..., object] = subprocess.Popen
    kill: Callable[[int, int], None] = os.kill
    proc: Path = Path("/proc")
    now: Callable[[], datetime] = datetime.now
    sleep: Callable[[float], None] = time.sleep
    uid: int = field(default_factory=os.getuid)

    @property
    def oalc_json(self) -> Path:
        return self.paths.waybar / "oalc.json"

    @property
    def oalc_css(self) -> Path:
        return self.paths.waybar / "oalc.css"

    def say(self, text: str) -> None:
        print(text, file=self.out)

    # running processes

    def pids(self) -> list[int]:
        """The user's own running Waybars. /proc lists every user's processes, and another
        account's "waybar" (any program can take that name) must not choose what oalc edits."""
        pids = []
        for entry in self.proc.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                if entry.stat().st_uid == self.uid and (entry / "comm").read_text().strip() == "waybar":
                    pids.append(int(entry.name))
            except OSError:
                continue
        return sorted(pids)

    def _cmdline(self, pid: int) -> list[str]:
        raw = (self.proc / str(pid) / "cmdline").read_bytes()
        return [arg.decode(errors="replace") for arg in raw.split(b"\0") if arg]

    def _option(self, short: str, long: str) -> str | None:
        for pid in self.pids():
            try:
                args = self._cmdline(pid)
            except OSError:
                continue
            for i, arg in enumerate(args):
                if arg in (short, long) and i + 1 < len(args):
                    return args[i + 1]
                if arg.startswith(long + "="):
                    return arg.split("=", 1)[1]
        return None

    def _dirs(self) -> tuple[Path, ...]:
        return self.paths.waybar_dirs or (self.paths.waybar,)

    def config_file(self) -> Path:
        if value := self._option("-c", "--config"):
            return Path(value).expanduser()
        for directory in self._dirs():
            for name in CONFIG_NAMES:
                if (directory / name).is_file():
                    return directory / name
        raise WaybarError(
            f"no Waybar config in {', '.join(map(str, self._dirs()))}; if Waybar runs on its default "
            f"(/etc/xdg/waybar/config.jsonc), copy that to {self.paths.waybar}/ first"
        )

    def style_files(self) -> list[Path]:
        """Every style sheet the running Waybar may load."""
        if value := self._option("-s", "--style"):
            return [Path(value).expanduser()]
        found = []
        for name in STYLE_NAMES:
            found += [d / name for d in self._dirs() if (d / name).is_file()][:1]
        return found

    @property
    def css_import(self) -> str:
        path = str(self.oalc_css).replace("\\", "\\\\").replace('"', '\\"')
        return f'@import "{path}";'

    # oalc.json

    def modules(self) -> dict:
        if not self.oalc_json.exists():
            return {}
        try:
            data = json.loads(self.oalc_json.read_text())
        except ValueError as exc:
            raise WaybarError(f"{self.oalc_json} is not valid JSON: {exc}") from exc
        return data if isinstance(data, dict) else {}

    def _write_modules(self, modules: dict) -> None:
        self.paths.waybar.mkdir(parents=True, exist_ok=True)
        self.oalc_json.write_text(json.dumps(modules, indent=2) + "\n")

    def set_module(self, name: str, definition: dict) -> None:
        modules = self.modules()
        modules[name] = definition
        self._write_modules(modules)

    def drop_module(self, name: str) -> None:
        modules = self.modules()
        if modules.pop(name, None) is not None:
            self._write_modules(modules)

    def drop_modules_for(self, plugin_id: str) -> bool:
        """Safety net: remove any oalc.json entry whose definition references
        `plugin_id`, even one an install/remove failure left with no
        installed.json record. Returns whether anything was dropped.
        """
        modules = self.modules()
        remaining = {name: d for name, d in modules.items() if not self._references(d, plugin_id)}
        if remaining == modules:
            return False
        self._write_modules(remaining)
        return True

    @staticmethod
    def _references(definition: object, plugin_id: str) -> bool:
        if not isinstance(definition, dict):
            return False
        if definition.get("id") == plugin_id:
            return True  # pixel module
        exec_cmd = definition.get("exec")
        return isinstance(exec_cmd, str) and plugin_id in exec_cmd.split()  # text module: "... watch <id>"

    # edits of user files: timestamped backup next to the file, then a diff

    def edit(self, path: Path, new: str) -> None:
        old = path.read_text()
        if new == old:
            return
        saved = backup.write(path, self.now())
        path.write_text(new)
        self.say(f"edited {path} (backup: {saved})")
        self.out.writelines(difflib.unified_diff(old.splitlines(True), new.splitlines(True), str(saved), str(path)))

    def _manual(self, config: Path, name: str, reason: str) -> str:
        return (
            f"oalc can't edit {config}: {reason}.\n"
            f'  Add "include": ["{self.oalc_json}"] to each bar in it,\n'
            f"  add {self.css_import} at the top of your Waybar style sheet,\n"
            f'  and put "{name}" in a modules list.'
        )

    def add(self, name: str, definition: dict, placement: Placement | None) -> bool:
        """Define the module, include oalc.json/oalc.css once, and place it.

        Returns True when the module was placed in a modules list.
        """
        self.set_module(name, definition)
        self.oalc_css.write_text(OALC_CSS)
        config = self.config_file()
        text = config.read_text()
        try:
            new = add_include(text, str(self.oalc_json))
        except JsonSpanError as exc:
            raise ManualEdit(self._manual(config, name, f"it isn't plain JSON ({exc})")) from exc
        placed = False
        if placement:
            try:
                if placement.mode == "append":
                    new = append_to_section(new, name, placement.section, placement.bar)
                else:
                    new = place(new, name, placement)
                placed = True
            except WaybarError as exc:
                self.say(f"{exc}; add \"{name}\" to a modules list in {config} by hand")
        self.edit(config, new)
        styles = [style for style in self.style_files() if style.is_file()]
        for style in styles:
            css = style.read_text()
            if self.css_import in css:
                continue
            if OLD_CSS_IMPORT in css:
                self.edit(style, css.replace(OLD_CSS_IMPORT, self.css_import, 1))
            else:
                self.edit(style, f"{self.css_import}\n{css}")
        if not styles:
            self.say(f"no Waybar style sheet found: add {self.css_import} to yours to get oalc's styles")
        return placed

    def remove(self, name: str, placement: Placement | None) -> None:
        self.drop_module(name)
        if placement is None:
            return
        config = self.config_file()
        try:
            if placement.mode == "append":
                new = remove_everywhere(config.read_text(), name, placement.bar)
            else:
                new = unplace(config.read_text(), name, placement)
        except JsonSpanError as exc:
            raise ManualEdit(f"oalc can't edit {config} ({exc}); remove \"{name}\" from its modules list") from exc
        self.edit(config, new)

    # reload / restart

    def module_is_stale(self, so: Path) -> bool:
        """A running Waybar still maps a copy of `so` that was since replaced."""
        marker = f"{so} (deleted)"
        for pid in self.pids():
            try:
                if marker in (self.proc / str(pid) / "maps").read_text():
                    return True
            except OSError:
                continue
        return False

    def reload(self, restart: bool = False) -> None:
        pids = self.pids()
        if not pids:
            self.say("Waybar isn't running; oalc modules show up when it starts")
            return
        if not restart:
            for pid in pids:
                self._kill(pid, signal.SIGUSR2)
            self.say("reloaded Waybar")
            return
        for pid in pids:
            self._restart(pid)
        self.say("restarted Waybar (its oalc module was replaced)")

    def _kill(self, pid: int, sig: int) -> None:
        # The process can exit on its own between pids() and here.
        try:
            self.kill(pid, sig)
        except ProcessLookupError:
            pass

    def _restart(self, pid: int) -> None:
        base = self.proc / str(pid)
        argv = self._cmdline(pid)
        raw_env = (base / "environ").read_bytes().decode(errors="replace").split("\0")
        env = dict(item.split("=", 1) for item in raw_env if "=" in item)
        try:
            cwd = os.readlink(base / "cwd")
        except OSError:
            cwd = str(Path.home())
        self._kill(pid, signal.SIGTERM)
        for _ in range(50):
            if not base.exists():
                break
            self.sleep(0.1)
        else:
            self._kill(pid, signal.SIGKILL)
        self.spawn(argv, env=env, cwd=cwd, start_new_session=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # position and height

    def detect_position(self) -> str:
        """The first bar's "position" (Waybar's default is top); top when unreadable."""
        try:
            first = bars(self.config_file().read_text())[0].value.get("position")
        except (WaybarError, JsonSpanError, OSError, IndexError):
            return "top"
        return first if first in ("top", "bottom", "left", "right") else "top"

    def detect_height(self) -> int:
        """The rendered height of the horizontal Waybar, else the config's, else 30."""
        try:
            proc = self.run(["hyprctl", "-j", "layers"], capture_output=True, text=True, timeout=3)
            layers = json.loads(proc.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            layers = {}
        heights = [
            layer.get("h", 0)
            for monitor in layers.values()
            if isinstance(monitor, dict)
            for level in (monitor.get("levels") or {}).values()
            for layer in level
            if layer.get("namespace") == "waybar" and layer.get("w", 0) > layer.get("h", 0)
        ]
        if heights:
            return max(heights)
        try:
            for bar in bars(self.config_file().read_text()):
                if isinstance(bar.value.get("height"), int):
                    return bar.value["height"]
        except (WaybarError, JsonSpanError, OSError):
            pass
        return DEFAULT_HEIGHT
