import glob
import re
import struct
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files
from pathlib import Path

from oalc.scan import NATIVE_SUFFIXES, is_code, read_text, walk

# Candidate tokens; only names in Omarchy's real bin/ list count as commands,
# so plugin names like "omarchy-tesla" or files like "omarchy-boot.script" don't.
COMMAND_RE = re.compile(r"(?<![\w-])(omarchy-[a-z0-9]+(?:-[a-z0-9]+)*)(?![\w.-])")
OMARCHY_PATH_RE = re.compile(r"\.(?:config|local/state|local/share)/omarchy(?![\w.-])|\bOMARCHY_PATH\b")
HYPRLAND_RE = re.compile(r"\bQuickshell\.Hyprland\b|\bhyprctl\b")
INSTALL_SCRIPT_RE = re.compile(r"^(install|setup)(\.(sh|py))?$|^Makefile$", re.I)

# Render route. A bar entry made of one button (plus plain containers and
# things that draw nothing in the bar) can be mirrored as Waybar text; anything
# else is captured as pixels.
BUTTON_TYPES = frozenset({"WidgetButton", "BarIconButton", "BarIndicator"})
PLAIN_TYPES = frozenset({"BarWidget", "Item", "Rectangle"})
NON_VISUAL_TYPES = frozenset(
    {
        "Behavior", "Binding", "ColorAnimation", "Component", "Connections", "FileView",
        "FontMetrics", "Instantiator", "IpcHandler", "JsonAdapter", "LazyLoader", "Loader",
        "NumberAnimation", "ParallelAnimation", "Process", "PropertyAnimation", "QtObject",
        "SequentialAnimation", "Socket", "SocketServer", "SplitParser", "StdioCollector",
        "TextMetrics", "Timer", "Variants",
    }
)
LITERAL_OR_COMMENT_RE = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?\*/', re.S)
ELEMENT_RE = re.compile(r"(?<![\w.])([A-Z]\w*)\s*\{")
IMAGE_RE = re.compile(r"(?<![\w.])Image\s*\{")
SOURCE_RE = re.compile(r"\bsource:\s*([^\n]+)")
STRING_RE = re.compile(r'"([^"\\]+)"|\'([^\'\\]+)\'')
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Wider than 1.5x the host's 16px icon canvas: art drawn for HiDPI, which loses
# pixels unless captured at 2x.
HIDPI_ASSET_WIDTH = 24


@dataclass
class Report:
    plugin_id: str
    kinds: tuple[str, ...]
    commands: dict[str, bool] = field(default_factory=dict)
    omarchy_paths: set[str] = field(default_factory=set)
    uses_hyprland: bool = False
    native_files: list[str] = field(default_factory=list)
    install_scripts: list[str] = field(default_factory=list)
    route: str | None = None
    scale: int = 1
    desktop: str = "hyprland"

    @property
    def unsupported_commands(self) -> list[str]:
        return sorted(c for c, ok in self.commands.items() if not ok)

    @property
    def grade(self) -> str:
        if self.unsupported_commands:
            return "red"
        if self.native_files or self.install_scripts:
            return "yellow"
        if self.desktop == "plasma" and self.uses_hyprland:
            return "yellow"
        return "green"


@cache
def omarchy_commands() -> frozenset[str]:
    text = files("oalc").joinpath("data/omarchy-commands.txt").read_text()
    return frozenset(line for line in text.splitlines() if line and not line.startswith("#"))


def shimmed_commands(shim_dir: Path) -> frozenset[str]:
    """Commands with a real stand-in script (links to _fallback don't count)."""
    if not shim_dir.is_dir():
        return frozenset()
    return frozenset(
        p.name for p in shim_dir.iterdir() if p.name.startswith("omarchy-") and p.is_file() and not p.is_symlink()
    )


def render_route(qml: str) -> str:
    code = LITERAL_OR_COMMENT_RE.sub(lambda m: '""' if m.group(0)[0] in "\"'" else " ", qml)
    names = ELEMENT_RE.findall(code)
    buttons = [n for n in names if n in BUTTON_TYPES]
    others = [n for n in names if n not in BUTTON_TYPES | PLAIN_TYPES | NON_VISUAL_TYPES]
    return "text" if len(buttons) == 1 and not others else "pixel"


def png_width(path: Path) -> int:
    with path.open("rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or head[:8] != PNG_SIGNATURE:
        return 0
    return struct.unpack(">I", head[16:20])[0]


def pixel_scale(plugin_dir: Path, qml: str) -> int:
    for image in IMAGE_RE.finditer(qml):
        source = SOURCE_RE.search(qml, image.end(), image.end() + 2000)
        if not source:
            continue
        for double, single in STRING_RE.findall(source.group(1)):
            prefix = (double or single).removeprefix("./")
            if not prefix or prefix.startswith("/") or ".." in prefix:
                continue
            for path in plugin_dir.glob(glob.escape(prefix) + "*"):
                if path.is_file() and path.suffix.lower() == ".png" and png_width(path) > HIDPI_ASSET_WIDTH:
                    return 2
    return 1


def analyze(
    plugin_dir: Path,
    plugin_id: str,
    kinds: tuple[str, ...],
    *,
    bar_entry: str | None = None,
    known_commands: frozenset[str] | None = None,
    shimmed: frozenset[str] = frozenset(),
    desktop: str = "hyprland",
) -> Report:
    known = omarchy_commands() if known_commands is None else known_commands
    report = Report(plugin_id=plugin_id, kinds=kinds, desktop=desktop)
    for path in walk(plugin_dir):
        rel = str(path.relative_to(plugin_dir))
        if path.suffix in NATIVE_SUFFIXES:
            report.native_files.append(rel)
        if INSTALL_SCRIPT_RE.match(path.name) and path.parent == plugin_dir:
            report.install_scripts.append(rel)
        if not is_code(path) or (text := read_text(path)) is None:
            continue
        for cmd in COMMAND_RE.findall(text):
            if cmd in known:
                report.commands[cmd] = cmd in shimmed
        report.omarchy_paths.update(OMARCHY_PATH_RE.findall(text))
        if HYPRLAND_RE.search(text):
            report.uses_hyprland = True
    if "bar-widget" in kinds and bar_entry and (qml := read_text(plugin_dir / bar_entry)) is not None:
        report.route = render_route(qml)
        report.scale = pixel_scale(plugin_dir, qml) if report.route == "pixel" else 1
    return report
