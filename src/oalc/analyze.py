import re
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files
from pathlib import Path

from oalc.scan import NATIVE_SUFFIXES, is_code, read_text, walk

# Commands the oalc host provides shims for (implemented in Phase 3). Keep in
# sync with shims/bin/ once it exists.
SHIMMED_COMMANDS = frozenset(
    {
        "omarchy-shell",
        "omarchy-restart-shell",
        "omarchy-notification-send",
        "omarchy-launch-terminal",
        "omarchy-launch-editor",
        "omarchy-launch-browser",
        "omarchy-launch-webapp",
        "omarchy-launch-floating-terminal-with-presentation",
    }
)

# Candidate tokens; only names in Omarchy's real bin/ list count as commands,
# so plugin names like "omarchy-tesla" or files like "omarchy-boot.script" don't.
COMMAND_RE = re.compile(r"(?<![\w-])(omarchy-[a-z0-9]+(?:-[a-z0-9]+)*)(?![\w.-])")
OMARCHY_PATH_RE = re.compile(r"\.(?:config|local/state|local/share)/omarchy(?![\w.-])|\bOMARCHY_PATH\b")
HYPRLAND_RE = re.compile(r"\bQuickshell\.Hyprland\b|\bhyprctl\b")
INSTALL_SCRIPT_RE = re.compile(r"^(install|setup)(\.(sh|py))?$|^Makefile$", re.I)


@dataclass
class Report:
    plugin_id: str
    kinds: tuple[str, ...]
    commands: dict[str, bool] = field(default_factory=dict)
    omarchy_paths: set[str] = field(default_factory=set)
    uses_hyprland: bool = False
    native_files: list[str] = field(default_factory=list)
    install_scripts: list[str] = field(default_factory=list)

    @property
    def unsupported_commands(self) -> list[str]:
        return sorted(c for c, ok in self.commands.items() if not ok)

    @property
    def grade(self) -> str:
        if self.unsupported_commands:
            return "red"
        if self.native_files or self.install_scripts:
            return "yellow"
        return "green"


@cache
def omarchy_commands() -> frozenset[str]:
    text = files("oalc").joinpath("data/omarchy-commands.txt").read_text()
    return frozenset(line for line in text.splitlines() if line and not line.startswith("#"))


def analyze(
    plugin_dir: Path,
    plugin_id: str,
    kinds: tuple[str, ...],
    known_commands: frozenset[str] | None = None,
) -> Report:
    known = omarchy_commands() if known_commands is None else known_commands
    report = Report(plugin_id=plugin_id, kinds=kinds)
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
                report.commands[cmd] = cmd in SHIMMED_COMMANDS
        report.omarchy_paths.update(OMARCHY_PATH_RE.findall(text))
        if HYPRLAND_RE.search(text):
            report.uses_hyprland = True
    return report
