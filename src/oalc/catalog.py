import json
import os
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from oalc.manifest import is_plugin_id

CATALOG_URL = (
    "https://raw.githubusercontent.com/omacom/omarchy-plugin-marketplace/main/site/catalog.json"
)
DOWNLOAD_TIMEOUT = 30  # seconds; a stalled connection must not hang `oalc update`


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
    version: str
    listing_commit: str | None
    upstream_commit: str | None
    upstream_check: str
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
            version=str(d.get("version") or ""),
            listing_commit=d.get("listingValidatedCommit"),
            upstream_commit=d.get("upstreamValidatedCommit"),
            upstream_check=d.get("upstreamCheckStatus") or "",
            verified=d.get("verificationStatus") == "verified",
            install_available=bool(d.get("installAvailable")),
            install_note=d.get("installNote") or "",
            tags=tuple(d.get("tags") or ()),
            stars=int(d.get("stars") or 0),
            builtin=d.get("sourceType") == "builtin",
        )

    @property
    def newer_commit(self) -> str | None:
        """A newer upstream commit the marketplace compatibility-checked, if any."""
        if (
            self.upstream_commit
            and self.upstream_commit != self.listing_commit
            and self.upstream_check == "passed"
        ):
            return self.upstream_commit
        return None


class Catalog:
    def __init__(self, entries: list[Entry]):
        self._entries = {e.id: e for e in entries}

    @classmethod
    def from_json(cls, data: dict) -> "Catalog":
        if not isinstance(data.get("plugins"), list):
            raise CatalogError("catalog has no 'plugins' list")
        entries = []
        for d in data["plugins"]:
            try:
                entry = Entry.from_json(d)
            except (KeyError, TypeError, ValueError):
                continue
            # entry.id becomes a path component (staged_dir / entry.id, then
            # rmtree), so reject anything that isn't a plain manifest-style id.
            if not is_plugin_id(entry.id):
                continue
            entries.append(entry)
        return cls(entries)

    @classmethod
    def load(cls, path: Path) -> "Catalog":
        if not path.exists():
            raise CatalogError(f"no catalog at {path}; run 'oalc catalog update' first")
        try:
            data = json.loads(path.read_text())
        except ValueError as exc:
            raise CatalogError(f"{path} is not valid JSON ({exc}); run 'oalc catalog update'") from exc
        return cls.from_json(data)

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
    try:
        with opener(url, timeout=DOWNLOAD_TIMEOUT) as resp:
            raw = resp.read()
    except OSError as exc:  # URLError, timeouts and resets are all OSErrors
        raise CatalogError(f"cannot download the catalog from {url}: {exc}") from exc
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise CatalogError(f"the catalog at {url} is not valid JSON: {exc}") from exc
    catalog = Catalog.from_json(data)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    tmp.write_bytes(raw)
    os.replace(tmp, dest)
    return catalog
