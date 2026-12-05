import json
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from oalc.analyze import Report, analyze, shimmed_commands
from oalc.catalog import Entry
from oalc.fetch import fetch
from oalc.manifest import Manifest, ManifestError, validate
from oalc.paths import Paths
from oalc.strip import StripResult, strip

PROVENANCE_FILE = ".oalc.json"


class PipelineError(Exception):
    pass


@dataclass(frozen=True)
class CommitChoice:
    sha: str | None  # None: the repo's default branch HEAD
    source: str  # "listing" | "upstream" | "manual"


def choose_commit(entry: Entry, newer: bool = False, commit: str | None = None) -> CommitChoice:
    if commit:
        return CommitChoice(commit, "manual")
    if newer:
        if not entry.newer_commit:
            raise PipelineError(f"{entry.id} has no newer marketplace-checked commit")
        return CommitChoice(entry.newer_commit, "upstream")
    return CommitChoice(entry.listing_commit, "listing")


@dataclass
class Inspection:
    entry: Entry
    choice: CommitChoice
    source: Path
    commit: str
    manifest: Manifest
    report: Report


def inspect(
    entry: Entry,
    paths: Paths,
    choice: CommitChoice | None = None,
    shim_dir: Path | None = None,
    schemes: tuple[str, ...] = ("https",),
    desktop: str = "hyprland",
) -> Inspection:
    """Fetch the chosen commit and analyze it. Never runs plugin code."""
    if not entry.install_available:
        raise PipelineError(f"{entry.id} is not installable: {entry.install_note or entry.status}")
    choice = choice or choose_commit(entry)
    source = paths.sources_dir / entry.id
    commit = fetch(entry.repo, choice.sha, source, schemes=schemes)
    manifest = validate(source)
    if manifest.id != entry.id:
        raise ManifestError(f"manifest id '{manifest.id}' does not match catalog id '{entry.id}'")
    report = analyze(
        source,
        manifest.id,
        manifest.kinds,
        bar_entry=manifest.entry_points.get("barWidget"),
        shimmed=shimmed_commands(shim_dir) if shim_dir else frozenset(),
        desktop=desktop,
    )
    return Inspection(entry=entry, choice=choice, source=source, commit=commit, manifest=manifest, report=report)


def provenance(insp: Inspection) -> dict:
    return {
        "id": insp.entry.id,
        "repo": insp.entry.repo,
        "commit": insp.commit,
        "commitSource": insp.choice.source,
        "verified": insp.entry.verified,
        "grade": insp.report.grade,
        "route": insp.report.route,
        "scale": insp.report.scale,
        "unsupportedCommands": insp.report.unsupported_commands,
        "installedAt": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def prepare(
    entry: Entry,
    paths: Paths,
    choice: CommitChoice | None = None,
    shim_dir: Path | None = None,
    schemes: tuple[str, ...] = ("https",),
    desktop: str = "hyprland",
) -> tuple[Inspection, Path, StripResult]:
    """Inspect, then copy the plugin (minus .git) to the staging dir and strip it."""
    insp = inspect(entry, paths, choice, shim_dir, schemes, desktop)
    staged = paths.staged_dir / entry.id
    if staged.exists():
        shutil.rmtree(staged)
    shutil.copytree(insp.source, staged, ignore=shutil.ignore_patterns(".git"))
    result = strip(staged)
    (staged / PROVENANCE_FILE).write_text(json.dumps(provenance(insp), indent=2) + "\n")
    return insp, staged, result
