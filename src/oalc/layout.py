import json
import os
from pathlib import Path

from oalc.desktop import Geometry

SECTIONS = ("left", "center", "right")


class LayoutError(Exception):
    pass


def load(shell_json: Path, defaults: Path) -> dict:
    """The host config: the user's shell.json, or a copy of the host defaults.

    The shell doesn't merge the two (a valid user file replaces the defaults
    entirely), so oalc always writes a complete config.
    """
    source = shell_json if shell_json.exists() else defaults
    try:
        config = json.loads(source.read_text())
    except (OSError, ValueError) as exc:
        raise LayoutError(f"cannot read {source}: {exc}") from exc
    if not isinstance(config, dict):
        raise LayoutError(f"{source} is not a JSON object")
    config["version"] = 1
    return config


def save(shell_json: Path, config: dict) -> None:
    shell_json.parent.mkdir(parents=True, exist_ok=True)
    tmp = shell_json.with_suffix(".tmp")
    tmp.write_text(json.dumps(config, indent=2) + "\n")
    os.replace(tmp, shell_json)


def _entry_id(entry) -> str | None:
    return entry.get("id") if isinstance(entry, dict) else entry


def remove(config: dict, plugin_id: str) -> bool:
    found = False
    sections = (config.get("bar") or {}).get("layout") or {}
    for section in SECTIONS:
        entries = sections.get(section) or []
        kept = [e for e in entries if _entry_id(e) != plugin_id]
        if len(kept) != len(entries):
            sections[section] = kept
            found = True
    plugins = config.get("plugins") or []
    kept = [p for p in plugins if _entry_id(p) != plugin_id]
    if len(kept) != len(plugins):
        config["plugins"] = kept
        found = True
    return found


def set_position(config: dict, position: str) -> None:
    """Which screen edge the host's hidden bar sits on ("top" | "bottom")."""
    config.setdefault("bar", {})["position"] = position


def add_bar_widget(config: dict, plugin_id: str, section: str, render: str, scale: int) -> None:
    remove(config, plugin_id)
    sections = config.setdefault("bar", {}).setdefault("layout", {})
    sections.setdefault(section if section in SECTIONS else "right", []).append(
        {"id": plugin_id, "oalcRender": render, "oalcScale": scale}
    )


def add_plugin(config: dict, plugin_id: str) -> None:
    remove(config, plugin_id)
    config.setdefault("plugins", []).append({"id": plugin_id})


def write_shell_toml(path: Path, bar_height: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "# Managed by oalc: the ghost bar matches Waybar's height, so panels open flush under it.\n"
        f"[bar]\nsize-horizontal = {bar_height}\n"
    )


def apply_geometry(shell_json: Path, defaults: Path, shell_toml: Path, geometry: Geometry) -> None:
    """Put the host's hidden bar on `geometry`'s edge, at its thickness."""
    config = load(shell_json, defaults)
    set_position(config, geometry.position)
    save(shell_json, config)
    write_shell_toml(shell_toml, geometry.size)
