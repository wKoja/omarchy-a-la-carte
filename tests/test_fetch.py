import subprocess

import pytest

from oalc.fetch import FetchError, check_url, fetch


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


def test_fetch_rejects_option_injection_commit(tmp_path, upstream):
    repo, _, _ = upstream
    dest = tmp_path / "out"
    payload = tmp_path / "pwned"
    with pytest.raises(FetchError):
        fetch(repo.as_uri(), f"--upload-pack=touch {payload}", dest, schemes=FILE)
    assert not payload.exists()
    assert not dest.exists()


def test_fetch_rejects_non_hex_commit(tmp_path, upstream):
    repo, _, _ = upstream
    dest = tmp_path / "out"
    with pytest.raises(FetchError):
        fetch(repo.as_uri(), "not-a-sha!", dest, schemes=FILE)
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
