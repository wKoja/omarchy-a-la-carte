import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from oalc.scan import is_code, read_text, walk

# Omarchy locations -> oalc locations. OMARCHY_PATH is left alone: the oalc host
# sets it to its own install dir for the shell process.
PATH_RULES = [
    (re.compile(r"\.config/omarchy(?![\w.-])"), ".config/oalc"),
    (re.compile(r"\.local/state/omarchy(?![\w.-])"), ".local/state/oalc"),
    (re.compile(r"\.local/share/omarchy(?![\w.-])"), ".local/share/oalc"),
]
OMARCHY_ONLY_MANIFEST_KEYS = ("omarchy",)

# Qt 6.12's QtQuick exports its own `Color` singleton, which shadows the host's
# qs.Commons `Color` wherever QtQuick is also imported: theme colors read back
# undefined (black text, white panels). Upstream qualified its shell as
# `Commons.Color` (omacom/omarchy#14553) and left plugins to follow; do it for
# them. A file without `import qs.Commons` is left alone, since a bare `Color`
# there can only mean Qt's.
COMMONS_IMPORT = re.compile(r"^([ \t]*)import qs\.Commons[ \t]*;?[ \t]*$", re.M)
COMMONS_ALIAS = re.compile(r"^[ \t]*import qs\.Commons[ \t]+as[ \t]+Commons\b", re.M)
BARE_COLOR = re.compile(r"(?<![\w.])Color\.(?!qml\b)")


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


def qualify_color(text: str) -> tuple[str, int]:
    """Qualify bare `Color.` as `Commons.Color.` in QML that imports qs.Commons."""
    found = COMMONS_IMPORT.search(text)
    if not found or not BARE_COLOR.search(text):
        return text, 0
    if not COMMONS_ALIAS.search(text):
        alias = f"\n{found.group(1)}import qs.Commons as Commons"
        text = text[: found.end()] + alias + text[found.end():]
    return BARE_COLOR.subn("Commons.Color.", text)


def strip(plugin_dir: Path) -> StripResult:
    """Rewrite Omarchy-specific paths and manifest keys in place. Idempotent."""
    result = StripResult()
    for path in walk(plugin_dir):
        if path.name == "manifest.json" and path.parent == plugin_dir:
            continue
        if not is_code(path) or (text := read_text(path)) is None:
            continue
        new, n = rewrite_text(text)
        if path.suffix == ".qml":
            new, qualified = qualify_color(new)
            n += qualified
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
