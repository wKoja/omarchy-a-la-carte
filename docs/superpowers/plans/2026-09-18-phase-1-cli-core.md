# Phase 1: alc CLI core Implementation Plan

> **Superseded** by the oalc v0.1 design (`docs/superpowers/specs/2026-09-18-oalc-v0.1-design.md`) and its plan. Kept for history; its code is reused there under the `oalc` name.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship an `alc` CLI that downloads the Omarchy plugin marketplace catalog, fetches a plugin at its marketplace-verified commit, validates it with Omarchy's manifest rules, grades how well it'll run outside Omarchy, and stages a copy with Omarchy paths stripped.

**Architecture:** A small stdlib-only Python package (`src/alacarte/`) with one module per job: `paths` (XDG dirs), `catalog` (download/search), `manifest` (validation ported from `omarchy-plugin-validate`), `fetch` (pinned git checkout), `scan` (file walking), `analyze` (compat report), `strip` (path rewrites), `pipeline` (inspect/prepare orchestration), and `cli` (argparse). Nothing in this phase runs plugin code or needs Quickshell. The host that runs plugins comes in Phase 2 (see `docs/ROADMAP.md`).

**Tech Stack:** Python ≥ 3.12 (stdlib only at runtime), git, pytest, uv, hatchling.

**Background reading:** `docs/analysis/omarchy-plugin-system.md` (why alc needs a host and shims, the manifest rules, the catalog fields).

**Every code block below has been run:** the full suite (69 tests) passed, and `alc prepare` was smoke-tested against the live marketplace.

---

## File map

| File | Responsibility |
|---|---|
| `pyproject.toml` | package metadata, `alc` entry point, pytest config |
| `src/alacarte/paths.py` | resolve `~/.config|.cache|.local/share|.local/state/alacarte` honoring XDG vars |
| `src/alacarte/catalog.py` | `Entry`, `Catalog` (load/search), `download()` |
| `src/alacarte/manifest.py` | `validate()` mirroring Omarchy's `omarchy-plugin-validate` |
| `src/alacarte/fetch.py` | `check_url()`, `fetch()` a single commit with git |
| `src/alacarte/scan.py` | shared file walking / code-file detection |
| `src/alacarte/data/omarchy-commands.txt` | snapshot of Omarchy's `bin/omarchy-*` names |
| `scripts/update-omarchy-commands` | regenerates that snapshot |
| `src/alacarte/analyze.py` | `Report` + `analyze()`: commands, paths, Hyprland, native code, grade |
| `src/alacarte/strip.py` | rewrite Omarchy paths, drop Omarchy-only manifest keys |
| `src/alacarte/pipeline.py` | `inspect()` and `prepare()` |
| `src/alacarte/cli.py`, `__main__.py` | the `alc` command |
| `tests/…` | one test module per source module, plus `conftest.py` |

> ⚠️ **Testing on a real machine:** `Paths` honors `XDG_*_HOME`. If your shell exports
> those (many Arch dotfiles do), overriding `HOME` alone still writes to your real dirs.
> For manual runs, export all four XDG vars (Task 11 shows how).

---

### Task 1: Project scaffold

**Files:**
- Create: `pyproject.toml`, `README.md` (stub), `.gitignore`, `src/alacarte/__init__.py`

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[project]
name = "omarchy-a-la-carte"
version = "0.1.0"
description = "Install Omarchy shell plugins on a regular Arch Linux system"
readme = "README.md"
requires-python = ">=3.12"
license = "MIT"
dependencies = []

[project.scripts]
alc = "alacarte.cli:main"

[dependency-groups]
dev = ["pytest>=8"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/alacarte"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 2: Write `.gitignore`**

```
.venv/
__pycache__/
*.pyc
.pytest_cache/
dist/
build/
*.egg-info/
```

- [ ] **Step 3: Write `src/alacarte/__init__.py`**

```python
"""Omarchy a la Carte: Omarchy shell plugins for regular Arch Linux."""
```

- [ ] **Step 4: Stub the README** (hatchling fails without the file `pyproject.toml` names; Task 11 fills it in)

Run: `echo "# Omarchy a la Carte" > README.md`

- [ ] **Step 5: Sync the environment**

Run: `uv sync`
Expected: creates `.venv/`, installs pytest, and builds `omarchy-a-la-carte` in editable mode with no errors.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml .gitignore README.md src/alacarte/__init__.py uv.lock
git commit -m "chore: scaffold alacarte package"
```

---

### Task 2: XDG paths

**Files:**
- Create: `src/alacarte/paths.py`
- Test: `tests/test_paths.py`

- [ ] **Step 1: Write the failing test**

```python
from pathlib import Path

from alacarte.paths import Paths


def test_defaults_under_home():
    p = Paths.from_env({"HOME": "/home/u"})
    assert p.config == Path("/home/u/.config/alacarte")
    assert p.state == Path("/home/u/.local/state/alacarte")
    assert p.cache == Path("/home/u/.cache/alacarte")
    assert p.data == Path("/home/u/.local/share/alacarte")


def test_xdg_overrides():
    p = Paths.from_env({"HOME": "/home/u", "XDG_CONFIG_HOME": "/cfg", "XDG_CACHE_HOME": "/c"})
    assert p.config == Path("/cfg/alacarte")
    assert p.cache == Path("/c/alacarte")


def test_derived_paths():
    p = Paths.from_env({"HOME": "/home/u"})
    assert p.catalog_file == Path("/home/u/.cache/alacarte/catalog.json")
    assert p.sources_dir == Path("/home/u/.cache/alacarte/sources")
    assert p.staged_dir == Path("/home/u/.local/share/alacarte/staged")
    assert p.plugins_dir == Path("/home/u/.config/alacarte/plugins")
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `uv run pytest tests/test_paths.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alacarte.paths'`

- [ ] **Step 3: Implement**

```python
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

APP = "alacarte"


@dataclass(frozen=True)
class Paths:
    config: Path
    state: Path
    cache: Path
    data: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Paths":
        env = os.environ if env is None else env
        home = Path(env.get("HOME") or Path.home())

        def xdg(var: str, fallback: str) -> Path:
            base = env.get(var)
            return (Path(base) if base else home / fallback) / APP

        return cls(
            config=xdg("XDG_CONFIG_HOME", ".config"),
            state=xdg("XDG_STATE_HOME", ".local/state"),
            cache=xdg("XDG_CACHE_HOME", ".cache"),
            data=xdg("XDG_DATA_HOME", ".local/share"),
        )

    @property
    def catalog_file(self) -> Path:
        return self.cache / "catalog.json"

    @property
    def sources_dir(self) -> Path:
        return self.cache / "sources"

    @property
    def staged_dir(self) -> Path:
        return self.data / "staged"

    @property
    def plugins_dir(self) -> Path:
        return self.config / "plugins"
```

- [ ] **Step 4: Run it and confirm it passes**

Run: `uv run pytest tests/test_paths.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/alacarte/paths.py tests/test_paths.py
git commit -m "feat: resolve alacarte XDG directories"
```

---

### Task 3: Marketplace catalog

The catalog is `site/catalog.json` in `omacom/omarchy-plugin-marketplace` (~3.5k entries).
Built-in entries (`sourceType: builtin`) are part of the host, so search hides them.
`listingValidatedCommit` is the commit the marketplace scanned, and we pin to it.

**Files:**
- Create: `src/alacarte/catalog.py`, `tests/conftest.py`
- Test: `tests/test_catalog.py`

- [ ] **Step 1: Write shared fixtures**

```python
import json

import pytest


def catalog_entry(**over):
    entry = {
        "id": "acme.weather",
        "name": "Weather",
        "description": "Forecast in the bar",
        "kind": "Bar widget",
        "status": "Available",
        "repo": "https://github.com/acme/weather",
        "listingValidatedCommit": "a" * 40,
        "verificationStatus": "verified",
        "installAvailable": True,
        "installNote": "",
        "tags": ["bar", "quickshell"],
        "stars": 5,
        "sourceType": "community",
    }
    entry.update(over)
    return entry


@pytest.fixture
def catalog_data():
    return {
        "generatedAt": "2026-09-18T00:00:00Z",
        "plugins": [
            catalog_entry(),
            catalog_entry(id="bob.clock", name="Clock", description="Big clock", stars=50),
            catalog_entry(id="bob.overview", name="Overview", kind="Overlay", tags=["hyprland"], stars=9),
            catalog_entry(id="omarchy.clock", name="Clock", sourceType="builtin", stars=0),
        ],
    }


@pytest.fixture
def catalog_file(tmp_path, catalog_data):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(catalog_data))
    return path
```

- [ ] **Step 2: Write the failing tests**

```python
import io
import json

import pytest

from alacarte.catalog import Catalog, CatalogError, download


def test_load_parses_entries(catalog_file):
    cat = Catalog.load(catalog_file)
    assert len(cat) == 4
    e = cat.get("acme.weather")
    assert e.name == "Weather"
    assert e.commit == "a" * 40
    assert e.verified is True
    assert e.tags == ("bar", "quickshell")


def test_load_missing_file_raises(tmp_path):
    with pytest.raises(CatalogError, match="alc catalog update"):
        Catalog.load(tmp_path / "nope.json")


def test_from_json_rejects_bad_shape():
    with pytest.raises(CatalogError):
        Catalog.from_json({"items": []})


def test_search_matches_text_and_sorts_by_stars(catalog_file):
    cat = Catalog.load(catalog_file)
    assert [e.id for e in cat.search("clock")] == ["bob.clock"]
    assert [e.id for e in cat.search("")] == ["bob.clock", "bob.overview", "acme.weather"]


def test_search_excludes_builtins(catalog_file):
    ids = [e.id for e in Catalog.load(catalog_file).search("clock")]
    assert "omarchy.clock" not in ids


def test_search_by_tag_and_kind(catalog_file):
    cat = Catalog.load(catalog_file)
    assert [e.id for e in cat.search("hyprland")] == ["bob.overview"]
    assert [e.id for e in cat.search("", kind="overlay")] == ["bob.overview"]


def test_download_writes_file(tmp_path, catalog_data):
    raw = json.dumps(catalog_data).encode()
    dest = tmp_path / "cache" / "catalog.json"
    cat = download(dest, url="x", opener=lambda url: io.BytesIO(raw))
    assert len(cat) == 4
    assert json.loads(dest.read_text()) == catalog_data


def test_download_keeps_old_file_on_bad_payload(tmp_path):
    dest = tmp_path / "catalog.json"
    dest.write_text('{"plugins": []}')
    with pytest.raises(CatalogError):
        download(dest, url="x", opener=lambda url: io.BytesIO(b'{"oops": 1}'))
    assert dest.read_text() == '{"plugins": []}'
```

- [ ] **Step 3: Run them and confirm they fail**

Run: `uv run pytest tests/test_catalog.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alacarte.catalog'`

- [ ] **Step 4: Implement**

```python
import json
import os
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

CATALOG_URL = (
    "https://raw.githubusercontent.com/omacom/omarchy-plugin-marketplace/main/site/catalog.json"
)


class CatalogError(Exception):
    pass


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    description: str
    kind: str
    status: str
    repo: str
    commit: str | None
    verified: bool
    install_available: bool
    install_note: str
    tags: tuple[str, ...]
    stars: int
    builtin: bool

    @classmethod
    def from_json(cls, d: dict) -> "Entry":
        return cls(
            id=d["id"],
            name=d.get("name") or d["id"],
            description=d.get("description") or "",
            kind=d.get("kind") or "",
            status=d.get("status") or "",
            repo=d.get("repo") or "",
            commit=d.get("listingValidatedCommit"),
            verified=d.get("verificationStatus") == "verified",
            install_available=bool(d.get("installAvailable")),
            install_note=d.get("installNote") or "",
            tags=tuple(d.get("tags") or ()),
            stars=int(d.get("stars") or 0),
            builtin=d.get("sourceType") == "builtin",
        )


class Catalog:
    def __init__(self, entries: list[Entry]):
        self._entries = {e.id: e for e in entries}

    @classmethod
    def from_json(cls, data: dict) -> "Catalog":
        if not isinstance(data.get("plugins"), list):
            raise CatalogError("catalog has no 'plugins' list")
        return cls([Entry.from_json(d) for d in data["plugins"]])

    @classmethod
    def load(cls, path: Path) -> "Catalog":
        if not path.exists():
            raise CatalogError(f"no catalog at {path}; run 'alc catalog update' first")
        return cls.from_json(json.loads(path.read_text()))

    def __len__(self) -> int:
        return len(self._entries)

    def get(self, plugin_id: str) -> Entry | None:
        return self._entries.get(plugin_id)

    def search(self, query: str = "", kind: str | None = None) -> list[Entry]:
        q = query.lower()
        hits = [
            e
            for e in self._entries.values()
            if not e.builtin
            and (kind is None or e.kind.lower() == kind.lower())
            and (
                q in e.id.lower()
                or q in e.name.lower()
                or q in e.description.lower()
                or any(q == t.lower() for t in e.tags)
            )
        ]
        return sorted(hits, key=lambda e: (-e.stars, e.id))


def download(dest: Path, url: str = CATALOG_URL, opener: Callable = urllib.request.urlopen) -> Catalog:
    with opener(url) as resp:
        raw = resp.read()
    catalog = Catalog.from_json(json.loads(raw))
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    tmp.write_bytes(raw)
    os.replace(tmp, dest)
    return catalog
```

- [ ] **Step 5: Run them and confirm they pass**

Run: `uv run pytest tests/test_catalog.py -v`
Expected: 8 passed

- [ ] **Step 6: Commit**

```bash
git add src/alacarte/catalog.py tests/conftest.py tests/test_catalog.py
git commit -m "feat: load, search and download the marketplace catalog"
```

---

### Task 4: Manifest validation

A direct port of `bin/omarchy-plugin-validate` from `omacom/omarchy@quattro`. Keep the
error messages close to the originals so users can match them with Omarchy's docs.
One subtle rule: `schemaVersion` must be the JSON **number** 1. `True == 1` in Python,
which is why the check uses `type(...) is not int`.

**Files:**
- Create: `src/alacarte/manifest.py`
- Test: `tests/test_manifest.py`

- [ ] **Step 1: Write the failing tests**

```python
import json

import pytest

from alacarte.manifest import ManifestError, validate


def write_plugin(tmp_path, **over):
    manifest = {
        "schemaVersion": 1,
        "id": "acme.weather",
        "name": "Weather",
        "version": "1.0.0",
        "kinds": ["bar-widget"],
        "entryPoints": {"barWidget": "BarWidget.qml"},
    }
    manifest.update(over)
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "BarWidget.qml").write_text("import QtQuick\nItem {}\n")
    return tmp_path


def test_valid_manifest(tmp_path):
    m = validate(write_plugin(tmp_path))
    assert m.id == "acme.weather"
    assert m.kinds == ("bar-widget",)
    assert m.entry_points == {"barWidget": "BarWidget.qml"}


def test_missing_manifest(tmp_path):
    with pytest.raises(ManifestError, match="missing manifest.json"):
        validate(tmp_path)


def test_invalid_json(tmp_path):
    (tmp_path / "manifest.json").write_text("{nope")
    with pytest.raises(ManifestError, match="not valid JSON"):
        validate(tmp_path)


@pytest.mark.parametrize("version", ["1", 2, None, True])
def test_schema_version_must_be_int_1(tmp_path, version):
    with pytest.raises(ManifestError, match="schemaVersion"):
        validate(write_plugin(tmp_path, schemaVersion=version))


def test_missing_required_field(tmp_path):
    plugin = write_plugin(tmp_path)
    data = json.loads((plugin / "manifest.json").read_text())
    del data["version"]
    (plugin / "manifest.json").write_text(json.dumps(data))
    with pytest.raises(ManifestError, match="'version'"):
        validate(plugin)


@pytest.mark.parametrize("bad_id", ["-x", "a..b", "a/b", "", "omarchy.clock"])
def test_bad_ids(tmp_path, bad_id):
    with pytest.raises(ManifestError):
        validate(write_plugin(tmp_path, id=bad_id))


def test_empty_kinds(tmp_path):
    with pytest.raises(ManifestError, match="kinds"):
        validate(write_plugin(tmp_path, kinds=[]))


@pytest.mark.parametrize("ep", ["/etc/passwd", "../x.qml", "Missing.qml"])
def test_bad_entry_points(tmp_path, ep):
    with pytest.raises(ManifestError, match="entry point"):
        validate(write_plugin(tmp_path, entryPoints={"barWidget": ep}))


def test_kind_requires_entry_point(tmp_path):
    with pytest.raises(ManifestError, match="entryPoints.overlay"):
        validate(write_plugin(tmp_path, kinds=["bar-widget", "overlay"]))


def test_bad_default_section(tmp_path):
    with pytest.raises(ManifestError, match="defaultSection"):
        validate(write_plugin(tmp_path, barWidget={"defaultSection": "top"}))


def test_symlink_rejected(tmp_path):
    plugin = write_plugin(tmp_path)
    (plugin / "link").symlink_to("/etc/passwd")
    with pytest.raises(ManifestError, match="symlinks"):
        validate(plugin)


def test_symlink_inside_git_is_ignored(tmp_path):
    plugin = write_plugin(tmp_path)
    (plugin / ".git").mkdir()
    (plugin / ".git" / "link").symlink_to("/etc/passwd")
    assert validate(plugin).id == "acme.weather"
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_manifest.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alacarte.manifest'`

- [ ] **Step 3: Implement**

```python
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

# Mirrors omarchy/bin/omarchy-plugin-validate (quattro branch).
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
REQUIRED = ("id", "name", "version", "kinds", "entryPoints")
KIND_ENTRY_POINTS = {
    "bar": "bar",
    "bar-widget": "barWidget",
    "menu": "menu",
    "overlay": "overlay",
    "panel": "panel",
    "service": "service",
}


class ManifestError(Exception):
    pass


@dataclass(frozen=True)
class Manifest:
    id: str
    name: str
    version: str
    kinds: tuple[str, ...]
    entry_points: dict[str, str]
    raw: dict


def validate(plugin_dir: Path) -> Manifest:
    path = plugin_dir / "manifest.json"
    if not path.is_file():
        raise ManifestError(f"missing manifest.json in {plugin_dir}")
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise ManifestError(f"manifest.json is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ManifestError("manifest.json must be an object")

    if type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 1:
        raise ManifestError("unsupported or missing schemaVersion (expected 1)")
    for field in REQUIRED:
        if field not in data:
            raise ManifestError(f"manifest missing required field '{field}'")

    pid = data["id"]
    if not isinstance(pid, str) or not ID_RE.match(pid) or ".." in pid:
        raise ManifestError(f"invalid plugin id '{pid}'")
    if pid.startswith("omarchy."):
        raise ManifestError(f"plugin id '{pid}' uses the reserved omarchy.* namespace")

    kinds = data["kinds"]
    if not isinstance(kinds, list) or not kinds:
        raise ManifestError("'kinds' must be a non-empty array")
    eps = data["entryPoints"]
    if not isinstance(eps, dict):
        raise ManifestError("'entryPoints' must be an object")

    bar_widget = data.get("barWidget")
    if isinstance(bar_widget, dict) and "defaultSection" in bar_widget:
        if bar_widget["defaultSection"] not in ("left", "center", "right"):
            raise ManifestError("'barWidget.defaultSection' must be left, center, or right")

    for ep in eps.values():
        if not isinstance(ep, str) or not ep:
            raise ManifestError("entry point path is empty")
        if "\n" in ep:
            raise ManifestError("entry point may not contain a newline")
        if ep.startswith("/"):
            raise ManifestError(f"entry point must be a relative path: '{ep}'")
        if ".." in ep:
            raise ManifestError(f"entry point may not contain '..': '{ep}'")
        if not (plugin_dir / ep).is_file():
            raise ManifestError(f"entry point file not found: '{ep}'")

    for kind, key in KIND_ENTRY_POINTS.items():
        if kind in kinds and key not in eps:
            raise ManifestError(f"kind '{kind}' requires an 'entryPoints.{key}' to load")

    for root, dirs, files in os.walk(plugin_dir):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in dirs + files:
            if os.path.islink(os.path.join(root, name)):
                raise ManifestError(f"symlinks are not allowed inside a plugin folder: {name}")

    return Manifest(
        id=pid,
        name=data["name"],
        version=str(data["version"]),
        kinds=tuple(kinds),
        entry_points=dict(eps),
        raw=data,
    )
```

- [ ] **Step 4: Run them and confirm they pass**

Run: `uv run pytest tests/test_manifest.py -v`
Expected: 21 passed

- [ ] **Step 5: Commit**

```bash
git add src/alacarte/manifest.py tests/test_manifest.py
git commit -m "feat: validate plugin manifests with Omarchy's rules"
```

---

### Task 5: Pinned fetch

`git init` + `fetch --depth 1 origin <sha>` + `checkout FETCH_HEAD` gets exactly one
commit, even when it isn't a branch tip (GitHub allows fetching reachable SHAs). The URL
check blocks option injection (`--upload-pack=...`) and command-running transports
(`ext::`). Tests use `file://` repos, so `schemes` can be widened only by callers that pass it explicitly.

**Files:**
- Create: `src/alacarte/fetch.py`
- Test: `tests/test_fetch.py`

- [ ] **Step 1: Write the failing tests**

```python
import subprocess

import pytest

from alacarte.fetch import FetchError, check_url, fetch


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def upstream(tmp_path):
    repo = tmp_path / "upstream"
    repo.mkdir()
    git("init", "-q", "-b", "main", cwd=repo)
    git("config", "user.email", "t@t", cwd=repo)
    git("config", "user.name", "t", cwd=repo)
    (repo / "file.txt").write_text("v1\n")
    git("add", ".", cwd=repo)
    git("commit", "-qm", "v1", cwd=repo)
    first = git("rev-parse", "HEAD", cwd=repo)
    (repo / "file.txt").write_text("v2\n")
    git("commit", "-qam", "v2", cwd=repo)
    second = git("rev-parse", "HEAD", cwd=repo)
    return repo, first, second


FILE = ("file",)


def test_fetch_head(tmp_path, upstream):
    repo, _, second = upstream
    dest = tmp_path / "out"
    assert fetch(repo.as_uri(), None, dest, schemes=FILE) == second
    assert (dest / "file.txt").read_text() == "v2\n"


def test_fetch_pinned_older_commit(tmp_path, upstream):
    repo, first, _ = upstream
    dest = tmp_path / "out"
    assert fetch(repo.as_uri(), first, dest, schemes=FILE) == first
    assert (dest / "file.txt").read_text() == "v1\n"


def test_fetch_replaces_existing_dest(tmp_path, upstream):
    repo, _, _ = upstream
    dest = tmp_path / "out"
    dest.mkdir()
    (dest / "stale").write_text("x")
    fetch(repo.as_uri(), None, dest, schemes=FILE)
    assert not (dest / "stale").exists()


def test_fetch_unknown_commit_cleans_up(tmp_path, upstream):
    repo, _, _ = upstream
    dest = tmp_path / "out"
    with pytest.raises(FetchError):
        fetch(repo.as_uri(), "f" * 40, dest, schemes=FILE)
    assert not dest.exists()


@pytest.mark.parametrize(
    "url",
    ["--upload-pack=touch /tmp/x", "ext::sh -c touch", "file:///tmp/repo", "git@github.com:a/b", "http://x/y"],
)
def test_check_url_rejects(url):
    with pytest.raises(FetchError):
        check_url(url)


def test_check_url_accepts_https():
    check_url("https://github.com/acme/weather")
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_fetch.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alacarte.fetch'`

- [ ] **Step 3: Implement**

```python
import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse


class FetchError(Exception):
    pass


def check_url(url: str, schemes: tuple[str, ...] = ("https",)) -> None:
    # Same idea as omarchy-git-url-check: never let a URL become a git option
    # or pick a transport helper (ext::, fd::) that runs commands.
    if url.startswith("-") or "::" in url:
        raise FetchError(f"refusing unsafe git URL: {url}")
    if urlparse(url).scheme not in schemes:
        raise FetchError(f"unsupported URL scheme (allowed: {', '.join(schemes)}): {url}")


def _git(*args: str, cwd: Path | None = None) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    if proc.returncode != 0:
        raise FetchError(f"git {args[0]} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def fetch(url: str, commit: str | None, dest: Path, schemes: tuple[str, ...] = ("https",)) -> str:
    """Check out `commit` (or the default branch HEAD) of `url` into `dest`.

    Returns the checked-out commit SHA. `dest` is replaced if it exists.
    """
    check_url(url, schemes)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    try:
        _git("init", "-q", cwd=dest)
        _git("remote", "add", "origin", "--", url, cwd=dest)
        _git("fetch", "-q", "--depth", "1", "origin", commit or "HEAD", cwd=dest)
        _git("checkout", "-q", "--detach", "FETCH_HEAD", cwd=dest)
        sha = _git("rev-parse", "HEAD", cwd=dest)
    except FetchError:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    if commit and sha != commit:
        shutil.rmtree(dest, ignore_errors=True)
        raise FetchError(f"expected commit {commit}, got {sha}")
    return sha
```

- [ ] **Step 4: Run them and confirm they pass**

Run: `uv run pytest tests/test_fetch.py -v`
Expected: 10 passed

- [ ] **Step 5: Commit**

```bash
git add src/alacarte/fetch.py tests/test_fetch.py
git commit -m "feat: fetch a plugin pinned to a single commit"
```

---

### Task 6: File scanning helpers and the Omarchy command list

`scan.py` is shared by `analyze` and `strip`. It has no tests of its own because
both consumers' tests cover it. The command list stops the analyzer from flagging
non-commands such as the plugin name `omarchy-tesla` or the file `omarchy-boot.script`.

**Files:**
- Create: `src/alacarte/scan.py`, `scripts/update-omarchy-commands`, `src/alacarte/data/omarchy-commands.txt`

- [ ] **Step 1: Write `src/alacarte/scan.py`**

```python
import os
from collections.abc import Iterator
from pathlib import Path

CODE_SUFFIXES = {".qml", ".js", ".mjs", ".sh", ".bash", ".py", ".json", ".toml", ".conf"}
NATIVE_SUFFIXES = {".rs", ".c", ".cpp", ".cc", ".h", ".hpp", ".go", ".ts", ".zig"}
SKIP_DIRS = {".git", "node_modules", "target", "__pycache__"}


def walk(plugin_dir: Path) -> Iterator[Path]:
    """Every regular file in the plugin, minus VCS and build output dirs."""
    for root, dirs, files in os.walk(plugin_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            yield Path(root, name)


def is_code(path: Path) -> bool:
    if path.suffix in CODE_SUFFIXES:
        return True
    # Extensionless scripts such as bin/my-helper.
    if path.suffix == "":
        try:
            with path.open("rb") as fh:
                return fh.read(2) == b"#!"
        except OSError:
            return False
    return False


def read_text(path: Path) -> str | None:
    try:
        return path.read_text()
    except (UnicodeDecodeError, OSError):
        return None
```

- [ ] **Step 2: Write `scripts/update-omarchy-commands`**

```bash
#!/bin/bash
# Regenerate src/alacarte/data/omarchy-commands.txt from Omarchy's bin/ dir.
# Usage: scripts/update-omarchy-commands [branch]
set -euo pipefail

branch=${1:-quattro}
out="$(dirname "$0")/../src/alacarte/data/omarchy-commands.txt"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

git clone -q --depth 1 --filter=blob:none --no-checkout -b "$branch" https://github.com/omacom/omarchy "$tmp/omarchy"
sha=$(git -C "$tmp/omarchy" rev-parse HEAD)
{
  echo "# omacom/omarchy@$branch $sha"
  git -C "$tmp/omarchy" ls-tree --name-only HEAD bin/ | sed 's#^bin/##' | grep '^omarchy-' | sort
} >"$out"
echo "wrote $(grep -vc '^#' "$out") commands to $out"
```

- [ ] **Step 3: Generate the list**

Run: `chmod +x scripts/update-omarchy-commands && scripts/update-omarchy-commands`
Expected: `wrote 458 commands to .../src/alacarte/data/omarchy-commands.txt` (the count will drift as Omarchy changes). The first line is a `# omacom/omarchy@quattro <sha>` header.

- [ ] **Step 4: Commit**

```bash
git add src/alacarte/scan.py scripts/update-omarchy-commands src/alacarte/data/omarchy-commands.txt
git commit -m "feat: file scanning helpers and Omarchy command snapshot"
```

---

### Task 7: Compatibility analysis

Grades: **red** means the plugin calls an Omarchy command that alc won't shim.
**yellow** means native code or install scripts, so manual setup is likely.
**green** means neither. `SHIMMED_COMMANDS` lists the shims Phase 3 will build. Until
then it's a promise, and Phase 3 replaces it with a read of `shims/bin/`.

**Files:**
- Create: `src/alacarte/analyze.py`
- Test: `tests/test_analyze.py`

- [ ] **Step 1: Write the failing tests**

```python
from alacarte.analyze import analyze, omarchy_commands

KNOWN = frozenset({"omarchy-notification-send", "omarchy-theme-set", "omarchy-menu", "omarchy-launch-editor"})


def make(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return tmp_path


def run(tmp_path, files):
    return analyze(make(tmp_path, files), "acme.x", ("bar-widget",), known_commands=KNOWN)


def test_bundled_command_list_loads():
    cmds = omarchy_commands()
    assert "omarchy-shell" in cmds
    assert len(cmds) > 100
    assert not any(c.startswith("#") for c in cmds)


def test_clean_plugin_is_green(tmp_path):
    r = run(tmp_path, {"BarWidget.qml": "import QtQuick\nItem {}\n"})
    assert r.grade == "green"
    assert r.commands == {}


def test_finds_shimmed_and_unsupported_commands(tmp_path):
    r = run(
        tmp_path,
        {
            "BarWidget.qml": 'Process { command: ["omarchy-notification-send", "hi"] }\n'
            'Process { command: ["bash", "-c", "omarchy-theme-set foo"] }\n'
        },
    )
    assert r.commands == {"omarchy-notification-send": True, "omarchy-theme-set": False}
    assert r.unsupported_commands == ["omarchy-theme-set"]
    assert r.grade == "red"


def test_ignores_names_that_are_not_omarchy_commands(tmp_path):
    r = run(
        tmp_path,
        {
            "BarWidget.qml": '// see https://github.com/acme/omarchy-overview\n'
            'property string bin: dir + "/omarchy-tesla"\n'
            'property string s: "omarchy-menu.script"\n',
        },
    )
    assert r.commands == {}


def test_bin_prefixed_command_counts(tmp_path):
    r = run(tmp_path, {"Service.qml": 'command: [omarchyPath + "/bin/omarchy-menu"]\n'})
    assert r.commands == {"omarchy-menu": False}


def test_extensionless_script_is_scanned(tmp_path):
    r = run(tmp_path, {"helper": "#!/bin/bash\nomarchy-launch-editor x\n"})
    assert r.commands == {"omarchy-launch-editor": True}


def test_paths_and_hyprland(tmp_path):
    r = run(
        tmp_path,
        {
            "BarWidget.qml": "import Quickshell.Hyprland\n"
            'property string t: home + "/.local/state/omarchy/current/theme"\n'
            'property string p: Quickshell.env("OMARCHY_PATH")\n'
        },
    )
    assert r.uses_hyprland
    assert r.omarchy_paths == {".local/state/omarchy", "OMARCHY_PATH"}


def test_native_and_install_scripts_are_yellow(tmp_path):
    r = run(
        tmp_path,
        {
            "BarWidget.qml": "Item {}\n",
            "backend/src/main.rs": "fn main() {}\n",
            "install.sh": "#!/bin/sh\n",
            "node_modules/x/index.ts": "",
        },
    )
    assert r.native_files == ["backend/src/main.rs"]
    assert r.install_scripts == ["install.sh"]
    assert r.grade == "yellow"
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_analyze.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alacarte.analyze'`

- [ ] **Step 3: Implement**

```python
import re
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files
from pathlib import Path

from alacarte.scan import NATIVE_SUFFIXES, is_code, read_text, walk

# Commands the alc host provides shims for (implemented in Phase 3). Keep in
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
    text = files("alacarte").joinpath("data/omarchy-commands.txt").read_text()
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
```

- [ ] **Step 4: Run them and confirm they pass**

Run: `uv run pytest tests/test_analyze.py -v`
Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add src/alacarte/analyze.py tests/test_analyze.py
git commit -m "feat: grade plugin compatibility outside Omarchy"
```

---

### Task 8: Strip Omarchy paths

Only code/config files are rewritten (never README, `.git`, or binaries). `OMARCHY_PATH`
is left alone on purpose, because the Phase 2 host sets it to alc's install dir.
The lookahead `(?![\w.-])` keeps `.config/omarchy-extras` untouched.

**Files:**
- Create: `src/alacarte/strip.py`
- Test: `tests/test_strip.py`

- [ ] **Step 1: Write the failing tests**

```python
import json

import pytest

from alacarte.strip import rewrite_text, strip


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ('home + "/.config/omarchy/plugins/x"', 'home + "/.config/alacarte/plugins/x"'),
        ("~/.config/omarchy", "~/.config/alacarte"),
        ("$HOME/.local/state/omarchy/current/theme/colors.toml", "$HOME/.local/state/alacarte/current/theme/colors.toml"),
        ("${XDG_DATA_HOME:-$HOME/.local/share/omarchy}", "${XDG_DATA_HOME:-$HOME/.local/share/alacarte}"),
        (".config/omarchy-extras", ".config/omarchy-extras"),
        ("OMARCHY_PATH", "OMARCHY_PATH"),
    ],
)
def test_rewrite_text(before, after):
    assert rewrite_text(before)[0] == after


def write_plugin(tmp_path, manifest_extra=None, files=None):
    manifest = {"schemaVersion": 1, "id": "acme.x", "name": "X", "version": "1",
                "kinds": ["service"], "entryPoints": {"service": "Service.qml"}}
    manifest.update(manifest_extra or {})
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    for rel, text in (files or {"Service.qml": "Item {}\n"}).items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return tmp_path


def test_strip_rewrites_code_files_only(tmp_path):
    plugin = write_plugin(
        tmp_path,
        files={
            "Service.qml": 'property string d: home + "/.config/omarchy/plugins"\n',
            "README.md": "Lives in ~/.config/omarchy/plugins\n",
            ".git/config": "path = .config/omarchy\n",
        },
    )
    result = strip(plugin)
    assert result.rewrites == {"Service.qml": 1}
    assert "alacarte" in (plugin / "Service.qml").read_text()
    assert "omarchy" in (plugin / "README.md").read_text()
    assert "omarchy" in (plugin / ".git/config").read_text()


def test_strip_removes_omarchy_manifest_keys(tmp_path):
    plugin = write_plugin(tmp_path, {"omarchy": {"clonedFrom": "omarchy.clock"}})
    result = strip(plugin)
    assert result.removed_manifest_keys == ["omarchy"]
    assert "omarchy" not in json.loads((plugin / "manifest.json").read_text())


def test_strip_is_idempotent(tmp_path):
    plugin = write_plugin(tmp_path, {"omarchy": {}}, {"Service.qml": "~/.config/omarchy\n"})
    strip(plugin)
    again = strip(plugin)
    assert again.rewrites == {}
    assert again.removed_manifest_keys == []


def test_strip_skips_binary_files(tmp_path):
    plugin = write_plugin(tmp_path)
    (plugin / "blob.json").write_bytes(b"\xff\xfe.config/omarchy")
    assert strip(plugin).rewrites == {}
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_strip.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alacarte.strip'`

- [ ] **Step 3: Implement**

```python
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from alacarte.scan import is_code, read_text, walk

# Omarchy locations -> alc locations. OMARCHY_PATH is left alone: the alc host
# sets it to its own install dir for the shell process.
PATH_RULES = [
    (re.compile(r"\.config/omarchy(?![\w.-])"), ".config/alacarte"),
    (re.compile(r"\.local/state/omarchy(?![\w.-])"), ".local/state/alacarte"),
    (re.compile(r"\.local/share/omarchy(?![\w.-])"), ".local/share/alacarte"),
]
OMARCHY_ONLY_MANIFEST_KEYS = ("omarchy",)


@dataclass
class StripResult:
    rewrites: dict[str, int] = field(default_factory=dict)
    removed_manifest_keys: list[str] = field(default_factory=list)


def rewrite_text(text: str) -> tuple[str, int]:
    total = 0
    for pattern, repl in PATH_RULES:
        text, n = pattern.subn(repl, text)
        total += n
    return text, total


def strip(plugin_dir: Path) -> StripResult:
    """Rewrite Omarchy-specific paths and manifest keys in place. Idempotent."""
    result = StripResult()
    for path in walk(plugin_dir):
        if path.name == "manifest.json" and path.parent == plugin_dir:
            continue
        if not is_code(path) or (text := read_text(path)) is None:
            continue
        new, n = rewrite_text(text)
        if n:
            path.write_text(new)
            result.rewrites[str(path.relative_to(plugin_dir))] = n

    manifest_path = plugin_dir / "manifest.json"
    data = json.loads(manifest_path.read_text())
    for key in OMARCHY_ONLY_MANIFEST_KEYS:
        if key in data:
            del data[key]
            result.removed_manifest_keys.append(key)
    if result.removed_manifest_keys:
        manifest_path.write_text(json.dumps(data, indent=2) + "\n")
    return result
```

- [ ] **Step 4: Run them and confirm they pass**

Run: `uv run pytest tests/test_strip.py -v`
Expected: 10 passed

- [ ] **Step 5: Commit**

```bash
git add src/alacarte/strip.py tests/test_strip.py
git commit -m "feat: strip Omarchy paths and manifest keys from plugins"
```

---

### Task 9: inspect / prepare pipeline

`inspect` fetches into `~/.cache/alacarte/sources/<id>` and never modifies it.
`prepare` copies that into `~/.local/share/alacarte/staged/<id>` without `.git`,
strips it, and writes `.alacarte.json` provenance, which Phase 4 uses for update diffs.
The manifest id must match the catalog id, so a repo can't install itself under a different name.

**Files:**
- Create: `src/alacarte/pipeline.py`
- Test: `tests/test_pipeline.py`

- [ ] **Step 1: Write the failing tests**

```python
import json
import subprocess

import pytest

from alacarte.catalog import Entry
from alacarte.manifest import ManifestError
from alacarte.paths import Paths
from alacarte.pipeline import PROVENANCE_FILE, PipelineError, inspect, prepare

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
                  status="Available", repo=repo.as_uri(), commit=commit, verified=True,
                  install_available=True, install_note="", tags=(), stars=0, builtin=False)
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
    assert ".config/alacarte/plugins" in (staged / "BarWidget.qml").read_text()
    assert "omarchy" not in json.loads((staged / "manifest.json").read_text())
    assert result.rewrites == {"BarWidget.qml": 1}
    prov = json.loads((staged / PROVENANCE_FILE).read_text())
    assert prov == {"id": "acme.weather", "repo": repo.as_uri(), "commit": sha,
                    "verified": True, "grade": "green", "unsupportedCommands": []}
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_pipeline.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alacarte.pipeline'`

- [ ] **Step 3: Implement**

```python
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from alacarte.analyze import Report, analyze
from alacarte.catalog import Entry
from alacarte.fetch import fetch
from alacarte.manifest import Manifest, ManifestError, validate
from alacarte.paths import Paths
from alacarte.strip import StripResult, strip

PROVENANCE_FILE = ".alacarte.json"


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
    commit = fetch(entry.repo, entry.commit, source, schemes=schemes)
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
```

- [ ] **Step 4: Run them and confirm they pass**

Run: `uv run pytest tests/test_pipeline.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/alacarte/pipeline.py tests/test_pipeline.py
git commit -m "feat: inspect and prepare plugins from the catalog"
```

---

### Task 10: The `alc` CLI

**Files:**
- Create: `src/alacarte/cli.py`, `src/alacarte/__main__.py`
- Test: `tests/test_cli.py`

- [ ] **Step 1: Write the failing tests**

```python
import pytest

from alacarte.cli import main
from alacarte.paths import Paths


@pytest.fixture
def paths(tmp_path, catalog_file):
    p = Paths.from_env({"HOME": str(tmp_path / "home")})
    p.cache.mkdir(parents=True)
    p.catalog_file.write_text(catalog_file.read_text())
    return p


def test_search_prints_hits(paths, capsys):
    assert main(["search", "clock"], paths=paths) == 0
    out = capsys.readouterr().out
    assert "bob.clock" in out
    assert "omarchy.clock" not in out


def test_search_no_hits_exits_1(paths):
    assert main(["search", "zzz"], paths=paths) == 1


def test_info(paths, capsys):
    assert main(["info", "acme.weather"], paths=paths) == 0
    assert "https://github.com/acme/weather" in capsys.readouterr().out


def test_unknown_id_is_a_clean_error(paths, capsys):
    assert main(["info", "nope"], paths=paths) == 1
    assert "unknown plugin id 'nope'" in capsys.readouterr().err


def test_missing_catalog_is_a_clean_error(tmp_path, capsys):
    p = Paths.from_env({"HOME": str(tmp_path)})
    assert main(["search", "x"], paths=p) == 1
    assert "alc catalog update" in capsys.readouterr().err
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_cli.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alacarte.cli'`

- [ ] **Step 3: Implement `src/alacarte/cli.py`**

```python
import argparse
import sys

from alacarte import catalog as catalog_mod
from alacarte.analyze import Report
from alacarte.catalog import Catalog, CatalogError, Entry
from alacarte.fetch import FetchError
from alacarte.manifest import ManifestError
from alacarte.paths import Paths
from alacarte.pipeline import PipelineError, inspect, prepare

GRADE_TEXT = {
    "green": "green: should work under the alc host",
    "yellow": "yellow: has native code or install scripts; manual setup likely",
    "red": "red: calls Omarchy commands alc cannot provide",
}


def print_entry(e: Entry) -> None:
    print(f"{e.name} ({e.id})")
    print(f"  kind:     {e.kind}")
    print(f"  status:   {e.status}")
    print(f"  repo:     {e.repo}")
    print(f"  commit:   {e.commit or 'unknown'} ({'verified' if e.verified else 'unverified'})")
    print(f"  tags:     {', '.join(e.tags)}")
    print(f"  stars:    {e.stars}")
    if e.install_note:
        print(f"  note:     {e.install_note}")
    print(f"  {e.description}")


def print_report(r: Report) -> None:
    print(f"compatibility: {GRADE_TEXT[r.grade]}")
    print(f"  kinds:    {', '.join(r.kinds)}")
    print(f"  hyprland: {'yes' if r.uses_hyprland else 'no'}")
    for cmd, ok in sorted(r.commands.items()):
        print(f"  command:  {cmd} ({'shimmed' if ok else 'UNSUPPORTED'})")
    for p in sorted(r.omarchy_paths):
        print(f"  path:     {p}")
    for f in r.native_files[:10]:
        print(f"  native:   {f}")
    if len(r.native_files) > 10:
        print(f"  native:   ... {len(r.native_files) - 10} more")
    for f in r.install_scripts:
        print(f"  script:   {f} (not run by alc; see the plugin README)")


def lookup(paths: Paths, plugin_id: str) -> Entry:
    entry = Catalog.load(paths.catalog_file).get(plugin_id)
    if entry is None:
        raise CatalogError(f"unknown plugin id '{plugin_id}' (try 'alc search')")
    return entry


def cmd_catalog_update(args, paths: Paths) -> int:
    cat = catalog_mod.download(paths.catalog_file)
    print(f"catalog updated: {len(cat)} entries -> {paths.catalog_file}")
    return 0


def cmd_search(args, paths: Paths) -> int:
    hits = Catalog.load(paths.catalog_file).search(args.query, kind=args.kind)
    for e in hits[: args.limit]:
        mark = "✓" if e.verified else " "
        print(f"{mark} {e.id:45} {e.kind:12} ★{e.stars:<5} {e.description[:60]}")
    if len(hits) > args.limit:
        print(f"... {len(hits) - args.limit} more (use --limit)")
    return 0 if hits else 1


def cmd_info(args, paths: Paths) -> int:
    print_entry(lookup(paths, args.id))
    return 0


def cmd_inspect(args, paths: Paths) -> int:
    insp = inspect(lookup(paths, args.id), paths)
    print(f"{insp.manifest.name} {insp.manifest.version} @ {insp.commit[:12]}  ({insp.source})")
    print_report(insp.report)
    return 0


def cmd_prepare(args, paths: Paths) -> int:
    insp, staged, result = prepare(lookup(paths, args.id), paths)
    print(f"{insp.manifest.name} {insp.manifest.version} @ {insp.commit[:12]} staged at {staged}")
    print_report(insp.report)
    for rel, n in sorted(result.rewrites.items()):
        print(f"  stripped: {rel} ({n} path{'s' if n > 1 else ''})")
    for key in result.removed_manifest_keys:
        print(f"  stripped: manifest key '{key}'")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="alc", description="Omarchy plugins, a la carte.")
    sub = parser.add_subparsers(dest="command", required=True)

    cat = sub.add_parser("catalog", help="manage the local marketplace catalog")
    cat_sub = cat.add_subparsers(dest="catalog_command", required=True)
    cat_sub.add_parser("update", help="download the latest catalog").set_defaults(func=cmd_catalog_update)

    search = sub.add_parser("search", help="search the catalog")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--kind", help="e.g. 'Bar widget', 'Overlay', 'Service', 'Panel'")
    search.add_argument("--limit", type=int, default=25)
    search.set_defaults(func=cmd_search)

    for name, func, help_text in [
        ("info", cmd_info, "show catalog details for a plugin"),
        ("inspect", cmd_inspect, "fetch the verified commit and report compatibility"),
        ("prepare", cmd_prepare, "fetch, strip Omarchy specifics, and stage for install"),
    ]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("id")
        p.set_defaults(func=func)
    return parser


def main(argv: list[str] | None = None, paths: Paths | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args, paths or Paths.from_env())
    except (CatalogError, FetchError, ManifestError, PipelineError) as exc:
        print(f"alc: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Implement `src/alacarte/__main__.py`**

```python
import sys

from alacarte.cli import main

sys.exit(main())
```

- [ ] **Step 5: Run the whole suite**

Run: `uv sync && uv run pytest -q`
Expected: `69 passed`

- [ ] **Step 6: Commit**

```bash
git add src/alacarte/cli.py src/alacarte/__main__.py tests/test_cli.py
git commit -m "feat: alc command line"
```

---

### Task 11: Live smoke test and README

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Run against the real marketplace in a throwaway home**

```bash
T=$(mktemp -d)
export HOME=$T XDG_CONFIG_HOME=$T/.config XDG_CACHE_HOME=$T/.cache \
       XDG_DATA_HOME=$T/.local/share XDG_STATE_HOME=$T/.local/state \
       UV_CACHE_DIR=${UV_CACHE_DIR:-/home/$USER/.cache/uv}
uv run alc catalog update
uv run alc search weather --limit 5
uv run alc prepare io.github.dpulpeiro.collie
uv run alc inspect io.github.sirjul1337.lock-explorer
uv run alc inspect lacuna.shell-suite; echo "exit=$?"
```

Expected, as observed on 2026-09-18 (ids and counts drift):
- `catalog updated: 3541 entries -> $T/.cache/alacarte/catalog.json`
- search lists `mryll.meteobar` first, with a ✓
- collie: `compatibility: green`, staged under `$T/.local/share/alacarte/staged/`
- lock-explorer: `compatibility: red`, with `omarchy-menu`, `omarchy-brightness-display`, ... marked `UNSUPPORTED`
- lacuna: `alc: lacuna.shell-suite is not installable: This repository is a shell suite ...` and `exit=1`

Then confirm nothing leaked into the real home: `ls ~/.cache/alacarte` should say "No such file or directory" (run it in a fresh shell).

- [ ] **Step 2: Write `README.md`**

````markdown
# Omarchy a la Carte

Run [Omarchy](https://omarchy.org) shell plugins from
[plugins.omarchy.org](https://plugins.omarchy.org/) on a regular Arch Linux install.

Status: Phase 1. `alc` can search, inspect and stage plugins. The host that runs them
is Phase 2 (see [docs/ROADMAP.md](docs/ROADMAP.md)).

```sh
uv sync
uv run alc catalog update
uv run alc search clock
uv run alc inspect <plugin-id>   # fetch the verified commit, grade compatibility
uv run alc prepare <plugin-id>   # stage a copy with Omarchy paths stripped
```

Plugins are unsandboxed third-party code. alc pins each one to the commit the
marketplace verified, and never runs plugin code or install scripts itself.
````

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: README for phase 1"
```
