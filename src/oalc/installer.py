import difflib
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from oalc import layout
from oalc.analyze import Report
from oalc.catalog import Catalog, Entry
from oalc.desktop import LABELS, Desktop
from oalc.host import Host
from oalc.manifest import is_plugin_id
from oalc.paths import Install, Paths
from oalc.pipeline import PROVENANCE_FILE, CommitChoice, Inspection, choose_commit, prepare
from oalc.settings import Settings
from oalc.style import Style
from oalc.waybar import Placement

GRADE_TEXT = {
    "green": "should work under the oalc host",
    "yellow": "has native code or install scripts; manual setup likely",
    "red": "calls Omarchy commands oalc can't provide",
}
PLASMA_HYPRLAND_TEXT = "uses Hyprland APIs; parts may not work on Plasma"
WORD_RE = re.compile(r"[a-z0-9]+")
TYPO_CUTOFF = 0.8  # difflib ratio: "calender" vs "calendar" is 0.875, "cat" vs "car" 0.67
WARNING = (
    "Plugins are unsandboxed code that runs with your permissions. oalc installs exactly\n"
    "the commit shown above and never runs a plugin's install scripts."
)


class InstallError(Exception):
    pass


def report_lines(r: Report, style: Style) -> list[str]:
    lines = [
        style.grade_line(r.grade, PLASMA_HYPRLAND_TEXT if r.grade == "yellow" and not (r.native_files or r.install_scripts)
                         else GRADE_TEXT[r.grade]),
        f"  kinds:    {', '.join(r.kinds)}",
        f"  hyprland: {'yes' if r.uses_hyprland else 'no'}",
    ]
    if r.route:
        label = "panel: " if r.desktop == "plasma" else "waybar:"
        lines.append(f"  {label}   {r.route} route" + (f" at {r.scale}x" if r.route == "pixel" else ""))
    for cmd, ok in sorted(r.commands.items()):
        lines.append(style.command(cmd, ok))
    for p in sorted(r.omarchy_paths):
        lines.append(f"  path:     {p}")
    for f in r.native_files[:10]:
        lines.append(f"  native:   {f}")
    if len(r.native_files) > 10:
        lines.append(f"  native:   ... {len(r.native_files) - 10} more")
    for f in r.install_scripts:
        lines.append(f"  script:   {f} (not run by oalc; see the plugin README)")
    return lines


def ask(prompt: str) -> bool:
    try:
        return input(f"{prompt} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def show_diff(old: Path, new: Path) -> None:
    # git pages the full diff itself when stdout is a terminal.
    subprocess.run(["git", "diff", "--no-index", "--stat", "--", str(old), str(new)])
    subprocess.run(["git", "diff", "--no-index", "--", str(old), str(new)])


def load_installed(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except ValueError as exc:
        raise InstallError(f"{path} is not valid JSON: {exc}") from exc


def save_installed(path: Path, installed: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(installed, indent=2) + "\n")


@dataclass(frozen=True)
class Installed:
    """An installed plugin, as `oalc remove` searches it."""

    id: str
    name: str
    description: str


def search_installed(plugins: list[Installed], query: str) -> list[Installed]:
    """The plugins with every word of query in their id, name or description,
    id/name matches first. When none has, a word may be a typo of one of theirs."""
    words = query.lower().split()
    for found in (_contains, _resembles):
        hits = [(rank, p) for p in plugins if (rank := _rank(p, words, found)) is not None]
        if hits:
            return [p for _, p in sorted(hits, key=lambda hit: (hit[0], hit[1].id))]
    return []


def _rank(plugin: Installed, words: list[str], found: Callable[[str, str], bool]) -> int | None:
    title = f"{plugin.id} {plugin.name}".lower()
    text = f"{title} {plugin.description.lower()}"
    if not all(found(word, text) for word in words):
        return None
    return 0 if all(found(word, title) for word in words) else 1


def _contains(word: str, text: str) -> bool:
    return word in text


def _resembles(word: str, text: str) -> bool:
    parts, words = WORD_RE.findall(word), WORD_RE.findall(text)
    return bool(parts) and all(difflib.get_close_matches(part, words, n=1, cutoff=TYPO_CUTOFF) for part in parts)


@dataclass
class InstallOptions:
    newer: bool = False
    commit: str | None = None
    force: bool = False
    yes: bool = False
    render: str | None = None  # override the analyzer's Waybar route
    scale: int | None = None  # override the pixel capture scale
    placement: Placement | None = None
    bar: str | None = None  # --bar OUTPUT (also scopes the default append)
    no_place: bool = False  # define the module but edit no modules list


@dataclass
class Installer:
    paths: Paths
    install: Install
    settings: Settings
    host: Host
    desktop: Desktop
    out: TextIO = sys.stdout
    confirm: Callable[[str], bool] = ask
    diff: Callable[[Path, Path], None] = show_diff
    schemes: tuple[str, ...] = ("https",)

    def say(self, text: str = "") -> None:
        print(text, file=self.out)

    @property
    def style(self) -> Style:
        return Style.of(self.out)

    # --- install -------------------------------------------------------------

    def install_plugin(self, entry: Entry, opts: InstallOptions) -> None:
        recorded = self._other_desktop(load_installed(self.paths.installed_file).get(entry.id))
        if recorded is not None:
            raise InstallError(f"{entry.id} was installed under {LABELS[recorded]}; run oalc remove there first")
        self.desktop.check_options(opts)
        self.desktop.preflight()
        choice = choose_commit(entry, opts.newer, opts.commit)
        if choice.source == "listing" and entry.newer_commit:
            self.say(self.style.warn(
                f"{entry.id} was listed at {(entry.listing_commit or 'HEAD')[:12]}; the marketplace has since "
                f"checked {entry.newer_commit[:12]} (status: {entry.upstream_check})."
            ))
            if not opts.yes and self.confirm("Install the newer commit?"):
                choice = CommitChoice(entry.newer_commit, "upstream")
        if choice.source == "manual":
            self.say(self.style.caution(f"{choice.sha} was not checked by the marketplace"))
        insp, staged, _ = prepare(entry, self.paths, choice, self.install.shims, self.schemes, self.desktop.name)
        try:
            self._check_grade(insp, opts.force)
            self._summary(insp)
            if not opts.yes and not self.confirm(f"Install {entry.id}?"):
                raise InstallError("cancelled")
        except InstallError:
            shutil.rmtree(staged, ignore_errors=True)
            raise
        self._activate(insp, staged, opts)

    def _check_grade(self, insp: Inspection, force: bool) -> None:
        if insp.report.grade == "red" and not force:
            raise InstallError(
                f"{insp.entry.id} calls Omarchy commands oalc can't provide: "
                f"{', '.join(insp.report.unsupported_commands)} (pass --force to install it anyway)"
            )

    def _summary(self, insp: Inspection) -> None:
        self.say(self.style.pkg(
            f"{insp.manifest.name} {insp.manifest.version} @ {insp.commit[:12]} "
            f"({insp.choice.source} commit; marketplace: {self.style.verified(insp.entry.verified)})"
        ))
        for line in report_lines(insp.report, self.style):
            self.say(line)
        self.say(self.style.warn(WARNING))

    def _activate(self, insp: Inspection, staged: Path, opts: InstallOptions) -> None:
        manifest, report = insp.manifest, insp.report
        dest = self.paths.plugins_dir / manifest.id
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(staged), dest)

        is_bar = "bar-widget" in manifest.kinds
        route = opts.render or report.route or "pixel"
        scale = opts.scale or report.scale
        prov = json.loads((dest / PROVENANCE_FILE).read_text())
        prov.update(route=route if is_bar else None, scale=scale)
        (dest / PROVENANCE_FILE).write_text(json.dumps(prov, indent=2) + "\n")

        geometry = self.desktop.geometry(live=True)
        if geometry is None:
            raise InstallError("can't tell the bar's height")
        config = layout.load(self.paths.shell_json, self.install.defaults_file)
        layout.set_position(config, geometry.position)
        if is_bar:
            section = (manifest.raw.get("barWidget") or {}).get("defaultSection", "right")
            layout.add_bar_widget(config, manifest.id, section, route, scale)
        else:
            layout.add_plugin(config, manifest.id)
        layout.save(self.paths.shell_json, config)
        layout.write_shell_toml(self.paths.shell_toml, geometry.size)

        # A restart, not a rescan: the QML engine keeps serving cached
        # components for files replaced in place.
        self.say("restarting the oalc host")
        self.host.restart()
        # Installing a plugin means the host is now load-bearing: enable it so a
        # session-wide service sweep can't leave the widgets dead until the next
        # manual start. Idempotent, so it's cheap to reassert on every install.
        self.host.enable()
        self.host.wait_for_plugin(manifest.id)

        installed = load_installed(self.paths.installed_file)
        record = installed.get(manifest.id) or {"module": None, "placement": None}
        record.update(commit=insp.commit, commitSource=insp.choice.source)
        if self.desktop.name != "hyprland":  # Hyprland records stay as they always were
            record["desktop"] = self.desktop.name
        if is_bar:
            self.desktop.place(manifest.id, route, scale, section, opts, record)
        installed[manifest.id] = record
        save_installed(self.paths.installed_file, installed)
        self.say(self.style.installed(manifest.id))

    # --- remove ---------------------------------------------------------------

    def remove_plugin(self, plugin_id: str) -> None:
        # The id becomes a path under plugins_dir that gets rmtree'd: "..", "."
        # or "" would take out far more than one plugin.
        if not is_plugin_id(plugin_id):
            raise InstallError(f"'{plugin_id}' is not a plugin id")
        installed = load_installed(self.paths.installed_file)
        record = installed.pop(plugin_id, None)
        dest = self.paths.plugins_dir / plugin_id
        if record is None and not dest.exists():
            raise InstallError(f"{plugin_id} is not installed")
        if (recorded := self._other_desktop(record)) is not None:
            raise InstallError(f"{plugin_id} was installed under {LABELS[recorded]}; run oalc remove there")
        self.desktop.unplace(plugin_id, record or {})
        config = layout.load(self.paths.shell_json, self.install.defaults_file)
        if layout.remove(config, plugin_id):
            layout.save(self.paths.shell_json, config)
        shutil.rmtree(dest, ignore_errors=True)
        self.paths.frame(plugin_id).unlink(missing_ok=True)
        save_installed(self.paths.installed_file, installed)
        if self.host.active():
            self.host.restart()
        self.say(self.style.removed(plugin_id))

    def removable(self) -> list[Installed]:
        """Every plugin `remove` takes: recorded, or left in the plugins directory."""
        ids = set(load_installed(self.paths.installed_file))
        if self.paths.plugins_dir.is_dir():
            ids.update(d.name for d in self.paths.plugins_dir.iterdir() if d.is_dir())
        return [self._installed(plugin_id) for plugin_id in sorted(ids) if is_plugin_id(plugin_id)]

    def _installed(self, plugin_id: str) -> Installed:
        try:
            manifest = json.loads((self.paths.plugins_dir / plugin_id / "manifest.json").read_text())
        except (OSError, ValueError):
            manifest = None
        if not isinstance(manifest, dict):
            manifest = {}
        return Installed(plugin_id, str(manifest.get("name") or plugin_id), str(manifest.get("description") or ""))

    # --- list / update ----------------------------------------------------------

    def installed(self) -> list[dict]:
        records = load_installed(self.paths.installed_file)
        rows = []
        if not self.paths.plugins_dir.is_dir():
            return rows
        for plugin_dir in sorted(self.paths.plugins_dir.iterdir()):
            prov = plugin_dir / PROVENANCE_FILE
            if not prov.is_file():
                continue
            try:
                data = json.loads(prov.read_text())
            except ValueError as exc:
                raise InstallError(f"{prov} is not valid JSON ({exc}); reinstall {plugin_dir.name}") from exc
            rows.append({**data, "module": (records.get(plugin_dir.name) or {}).get("module")})
        return rows

    def _other_desktop(self, record: dict | None) -> str | None:
        """The desktop a plugin was installed under, when it isn't this one."""
        if record is None:
            return None  # an orphan with no record belongs to no desktop
        recorded = record.get("desktop", "hyprland")
        return recorded if recorded != self.desktop.name else None

    def update(self, catalog: Catalog, ids: list[str], yes: bool = False) -> None:
        records = load_installed(self.paths.installed_file)
        rows = {row["id"]: row for row in self.installed()}
        for plugin_id in ids or sorted(rows):
            row = rows.get(plugin_id)
            if row is None:
                raise InstallError(f"{plugin_id} is not installed")
            entry = catalog.get(plugin_id)
            if entry is None:
                self.say(f"{plugin_id}: no longer in the catalog; skipped")
                continue
            if (recorded := self._other_desktop(records.get(plugin_id))) is not None:
                self.say(f"{plugin_id}: installed under {LABELS[recorded]}; skipped")
                continue
            source = row.get("commitSource", "listing")
            if source == "manual":
                self.say(f"{plugin_id}: pinned to {row['commit'][:12]} by hand; skipped")
                continue
            target = (entry.newer_commit or entry.listing_commit) if source == "upstream" else entry.listing_commit
            if not target or target == row["commit"]:
                self.say(f"{plugin_id}: up to date")
                continue
            try:
                insp, staged, _ = prepare(entry, self.paths, CommitChoice(target, source), self.install.shims, self.schemes,
                                          self.desktop.name)
                self._check_grade(insp, force=False)
            except InstallError as exc:
                shutil.rmtree(self.paths.staged_dir / plugin_id, ignore_errors=True)
                self.say(f"{plugin_id}: {exc}; skipped")
                continue
            self.say(f"{plugin_id}: {row['commit'][:12]} -> {insp.commit[:12]}")
            self.diff(self.paths.plugins_dir / plugin_id, staged)
            if not yes and not self.confirm(f"Update {plugin_id}?"):
                shutil.rmtree(staged, ignore_errors=True)
                continue
            self._activate(insp, staged, InstallOptions(render=row.get("route"), scale=row.get("scale")))
