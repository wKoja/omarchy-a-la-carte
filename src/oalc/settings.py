import json
import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class SettingsError(Exception):
    pass


@dataclass
class Settings:
    waybar_height: int | None = None  # None: detect from the running Waybar
    frame_ms: int = 33  # pixel-route frame interval
    terminal: str = ""  # "": $TERMINAL, then xdg-terminal-exec

    @classmethod
    def load(cls, path: Path) -> "Settings":
        if not path.exists():
            return cls()
        try:
            data = tomllib.loads(path.read_text())
        except tomllib.TOMLDecodeError as exc:
            raise SettingsError(f"{path}: {exc}") from exc
        waybar = data.get("waybar", {})
        bridge = data.get("bridge", {})
        terminal = data.get("terminal", {})
        return cls(
            waybar_height=waybar.get("height"),
            frame_ms=int(bridge.get("frame-ms", 33)),
            terminal=str(terminal.get("command", "")),
        )

    def save(self, path: Path) -> None:
        # Only flat tables of ints and plain strings, so a JSON string is a
        # valid TOML basic string.
        lines = ["# oalc settings", ""]
        if self.waybar_height is not None:
            lines += ["[waybar]", f"height = {self.waybar_height}", ""]
        lines += ["[bridge]", f"frame-ms = {self.frame_ms}", ""]
        if self.terminal:
            lines += ["[terminal]", f"command = {json.dumps(self.terminal)}", ""]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines))

    def terminal_command(self, env: Mapping[str, str] | None = None, fallback: str = "xdg-terminal-exec") -> str:
        env = os.environ if env is None else env
        return self.terminal or env.get("TERMINAL") or fallback
