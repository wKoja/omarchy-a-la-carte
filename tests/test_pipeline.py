import json
import subprocess
from pathlib import Path

import pytest

from oalc.catalog import Entry
from oalc.manifest import ManifestError
from oalc.paths import Paths
from oalc.pipeline import PROVENANCE_FILE, CommitChoice, PipelineError, choose_commit, inspect, prepare

FILE = ("file",)


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit_all(repo, message):
    git("-c", "user.email=t@t", "-c", "user.name=t", "add", ".", cwd=repo)
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", message, cwd=repo)
    return git("rev-parse", "HEAD", cwd=repo)


@pytest.fixture
def plugin_repo(tmp_path):
    repo = tmp_path / "upstream"
    repo.mkdir()
    (repo / "manifest.json").write_text(json.dumps({
        "schemaVersion": 1, "id": "acme.weather", "name": "Weather", "version": "1.0.0",
        "kinds": ["bar-widget"], "entryPoints": {"barWidget": "BarWidget.qml"},
        "omarchy": {"clonedFrom": "omarchy.weather"},
    }))
    (repo / "BarWidget.qml").write_text(
        'import qs.Ui\nBarWidget { property string d: home + "/.config/omarchy/plugins"\n'
        '  Process { command: ["omarchy-notification-send", "hi"] }\n'
        '  BarIconButton { text: "W" } }\n'
    )
    git("init", "-q", "-b", "main", cwd=repo)
    return repo, commit_all(repo, "init")


@pytest.fixture
def shim_dir(tmp_path):
    d = tmp_path / "shims"
    d.mkdir()
    (d / "omarchy-notification-send").write_text("#!/bin/bash\n")
    return d


def entry(repo, commit, **over):
    fields = dict(id="acme.weather", name="Weather", description="", kind="Bar widget",
                  status="Available", repo=repo.as_uri(), version="1.0.0", listing_commit=commit,
                  upstream_commit=None, upstream_check="", verified=True, install_available=True,
                  install_note="", tags=(), stars=0, builtin=False)
    fields.update(over)
    return Entry(**fields)


@pytest.fixture
def paths(tmp_path):
    return Paths.from_env({"HOME": str(tmp_path / "home")})


def test_choose_commit():
    e = entry(Path("/r"), "a" * 40, upstream_commit="b" * 40, upstream_check="passed")
    assert choose_commit(e) == CommitChoice("a" * 40, "listing")
    assert choose_commit(e, newer=True) == CommitChoice("b" * 40, "upstream")
    assert choose_commit(e, commit="c" * 40) == CommitChoice("c" * 40, "manual")


def test_choose_newer_without_one_fails():
    with pytest.raises(PipelineError, match="no newer"):
        choose_commit(entry(Path("/r"), "a" * 40), newer=True)


def test_inspect_reports_without_modifying_source(plugin_repo, paths, shim_dir):
    repo, sha = plugin_repo
    insp = inspect(entry(repo, sha), paths, shim_dir=shim_dir, schemes=FILE)
    assert insp.commit == sha
    assert insp.choice == CommitChoice(sha, "listing")
    assert insp.manifest.id == "acme.weather"
    assert insp.report.commands == {"omarchy-notification-send": True}
    assert insp.report.grade == "green"
    assert insp.report.route == "text"
    assert ".config/omarchy" in (insp.source / "BarWidget.qml").read_text()


def test_inspect_without_shims_is_red(plugin_repo, paths):
    repo, sha = plugin_repo
    assert inspect(entry(repo, sha), paths, schemes=FILE).report.grade == "red"


def test_inspect_refuses_uninstallable(plugin_repo, paths):
    repo, sha = plugin_repo
    with pytest.raises(PipelineError, match="shell suite"):
        inspect(entry(repo, sha, install_available=False, install_note="a shell suite"), paths, schemes=FILE)


def test_inspect_rejects_id_mismatch(plugin_repo, paths):
    repo, sha = plugin_repo
    with pytest.raises(ManifestError, match="does not match"):
        inspect(entry(repo, sha, id="evil.weather"), paths, schemes=FILE)


def test_prepare_stages_stripped_copy(plugin_repo, paths, shim_dir):
    repo, sha = plugin_repo
    insp, staged, result = prepare(entry(repo, sha), paths, shim_dir=shim_dir, schemes=FILE)
    assert staged == paths.staged_dir / "acme.weather"
    assert not (staged / ".git").exists()
    assert ".config/oalc/plugins" in (staged / "BarWidget.qml").read_text()
    assert "omarchy" not in json.loads((staged / "manifest.json").read_text())
    assert result.rewrites == {"BarWidget.qml": 1}
    prov = json.loads((staged / PROVENANCE_FILE).read_text())
    assert prov.pop("installedAt")
    assert prov == {"id": "acme.weather", "repo": repo.as_uri(), "commit": sha, "commitSource": "listing",
                    "verified": True, "grade": "green", "route": "text", "scale": 1, "unsupportedCommands": []}


def test_prepare_pins_the_chosen_commit(plugin_repo, paths, shim_dir):
    repo, first = plugin_repo
    (repo / "BarWidget.qml").write_text("import qs.Ui\nBarWidget { Canvas { } }\n")
    second = commit_all(repo, "v2")
    insp, staged, _ = prepare(entry(repo, second), paths, CommitChoice(first, "manual"), shim_dir, FILE)
    prov = json.loads((staged / PROVENANCE_FILE).read_text())
    assert (prov["commit"], prov["commitSource"], prov["route"]) == (first, "manual", "text")


def test_inspect_grades_for_the_desktop(plugin_repo, paths, shim_dir):
    repo, sha = plugin_repo
    assert inspect(entry(repo, sha), paths, shim_dir=shim_dir, schemes=FILE).report.desktop == "hyprland"
    assert inspect(entry(repo, sha), paths, shim_dir=shim_dir, schemes=FILE, desktop="plasma").report.desktop == "plasma"
