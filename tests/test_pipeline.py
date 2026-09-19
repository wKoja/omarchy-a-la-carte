import json
import subprocess

import pytest

from oalc.catalog import Entry
from oalc.manifest import ManifestError
from oalc.paths import Paths
from oalc.pipeline import PROVENANCE_FILE, PipelineError, inspect, prepare

FILE = ("file",)


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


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
        '  Process { command: ["omarchy-notification-send", "hi"] } }\n'
    )
    git("init", "-q", "-b", "main", cwd=repo)
    git("-c", "user.email=t@t", "-c", "user.name=t", "add", ".", cwd=repo)
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init", cwd=repo)
    return repo, git("rev-parse", "HEAD", cwd=repo)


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


def test_inspect_reports_without_modifying_source(plugin_repo, paths):
    repo, sha = plugin_repo
    insp = inspect(entry(repo, sha), paths, schemes=FILE)
    assert insp.commit == sha
    assert insp.manifest.id == "acme.weather"
    assert insp.report.commands == {"omarchy-notification-send": True}
    assert insp.report.grade == "green"
    assert ".config/omarchy" in (insp.source / "BarWidget.qml").read_text()


def test_inspect_refuses_uninstallable(plugin_repo, paths):
    repo, sha = plugin_repo
    with pytest.raises(PipelineError, match="shell suite"):
        inspect(entry(repo, sha, install_available=False, install_note="a shell suite"), paths, schemes=FILE)


def test_inspect_rejects_id_mismatch(plugin_repo, paths):
    repo, sha = plugin_repo
    with pytest.raises(ManifestError, match="does not match"):
        inspect(entry(repo, sha, id="evil.weather"), paths, schemes=FILE)


def test_prepare_stages_stripped_copy(plugin_repo, paths):
    repo, sha = plugin_repo
    insp, staged, result = prepare(entry(repo, sha), paths, schemes=FILE)
    assert staged == paths.staged_dir / "acme.weather"
    assert not (staged / ".git").exists()
    assert ".config/oalc/plugins" in (staged / "BarWidget.qml").read_text()
    assert "omarchy" not in json.loads((staged / "manifest.json").read_text())
    assert result.rewrites == {"BarWidget.qml": 1}
    prov = json.loads((staged / PROVENANCE_FILE).read_text())
    assert prov == {"id": "acme.weather", "repo": repo.as_uri(), "commit": sha,
                    "verified": True, "grade": "green", "unsupportedCommands": []}
