import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

APP = "oalc"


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
