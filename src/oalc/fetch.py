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
