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


def is_plugin_id(value: object) -> bool:
    """A plain plugin id: safe to use as a single path component."""
    return isinstance(value, str) and bool(ID_RE.match(value)) and ".." not in value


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
    if not is_plugin_id(pid):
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
