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
