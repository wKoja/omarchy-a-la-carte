import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from oalc.analyze import Report, analyze
from oalc.catalog import Entry
from oalc.fetch import fetch
from oalc.manifest import Manifest, ManifestError, validate
from oalc.paths import Paths
from oalc.strip import StripResult, strip

PROVENANCE_FILE = ".oalc.json"


class PipelineError(Exception):
    pass


@dataclass
class Inspection:
    entry: Entry
    source: Path
    commit: str
    manifest: Manifest
    report: Report


def inspect(entry: Entry, paths: Paths, schemes: tuple[str, ...] = ("https",)) -> Inspection:
    """Fetch the marketplace-verified commit and analyze it. Never runs plugin code."""
    if not entry.install_available:
        raise PipelineError(f"{entry.id} is not installable: {entry.install_note or entry.status}")
    source = paths.sources_dir / entry.id
    commit = fetch(entry.repo, entry.listing_commit, source, schemes=schemes)
    manifest = validate(source)
    if manifest.id != entry.id:
        raise ManifestError(f"manifest id '{manifest.id}' does not match catalog id '{entry.id}'")
    report = analyze(source, manifest.id, manifest.kinds)
    return Inspection(entry=entry, source=source, commit=commit, manifest=manifest, report=report)


def prepare(entry: Entry, paths: Paths, schemes: tuple[str, ...] = ("https",)) -> tuple[Inspection, Path, StripResult]:
    """Inspect, then copy the plugin (minus .git) to the staging dir and strip it."""
    insp = inspect(entry, paths, schemes)
    staged = paths.staged_dir / entry.id
    if staged.exists():
        shutil.rmtree(staged)
    shutil.copytree(insp.source, staged, ignore=shutil.ignore_patterns(".git"))
    result = strip(staged)
    (staged / PROVENANCE_FILE).write_text(
        json.dumps(
            {
                "id": entry.id,
                "repo": entry.repo,
                "commit": insp.commit,
                "verified": entry.verified,
                "grade": insp.report.grade,
                "unsupportedCommands": insp.report.unsupported_commands,
            },
            indent=2,
        )
        + "\n"
    )
    return insp, staged, result
