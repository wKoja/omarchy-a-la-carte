import json
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass

from oalc.paths import Install, Paths
from oalc.settings import Settings

SERVICE = "oalc-host.service"
JOURNAL_HINT = "see 'journalctl --user -u oalc-host'"
IPC_FAILURES = ("Target not found.", "Function not found.", "Too few arguments", "Too many arguments")


class HostError(Exception):
    pass


def env_file_text(values: dict[str, str]) -> str:
    """systemd EnvironmentFile= lines with double-quoted values."""
    lines = []
    for key, value in values.items():
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'{key}="{escaped}"')
    return "\n".join(lines) + "\n"


@dataclass
class Host:
    paths: Paths
    install: Install
    settings: Settings
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    # The session's desktop, looked up only when the env file is written, so
    # `oalc list` and `oalc host status` work on any desktop.
    desktop: Callable[[], object] | None = None

    def write_env(self) -> None:
        desktop = self.desktop() if self.desktop else None
        values = {
            "OALC_CONFIG_DIR": str(self.paths.config),
            "OALC_STATE_DIR": str(self.paths.state),
            "OALC_RUNTIME_DIR": str(self.paths.runtime),
            "OALC_FRAME_MS": str(self.settings.frame_ms),
            "OALC_TERMINAL": self.settings.terminal_command(fallback=desktop.default_terminal)
            if desktop else self.settings.terminal_command(),
        }
        if desktop:
            values["OALC_DESKTOP"] = desktop.name
        self.paths.runtime.mkdir(parents=True, exist_ok=True)
        self.paths.host_env.write_text(env_file_text(values))

    def _systemctl(self, *args: str, unit: bool = True, check: bool = True) -> subprocess.CompletedProcess:
        cmd = ["systemctl", "--user", *args] + ([SERVICE] if unit else [])
        try:
            proc = self.run(cmd, capture_output=True, text=True)
        except FileNotFoundError as exc:
            raise HostError("systemctl not found") from exc
        if check and proc.returncode != 0:
            raise HostError(f"{' '.join(cmd)} failed: {proc.stderr.strip()} ({JOURNAL_HINT})")
        return proc

    def start(self) -> None:
        self.write_env()
        self._systemctl("daemon-reload", unit=False)
        self._systemctl("start")

    def restart(self) -> None:
        self.write_env()
        self._systemctl("daemon-reload", unit=False)
        self._systemctl("restart")

    def stop(self) -> None:
        self._systemctl("stop")

    def enable(self) -> None:
        """Pull the host into graphical-session.target so it returns after a
        session-wide service sweep (e.g. the daily wallpaper/hyprsunset
        restart), which a clean stop would otherwise leave down for good."""
        self._systemctl("enable")

    def disable(self) -> None:
        self._systemctl("disable")

    def active(self) -> bool:
        return self._systemctl("is-active", check=False).stdout.strip() == "active"

    def ipc(self, target: str, method: str, *args: str) -> str:
        cmd = ["qs", "ipc", "-n", "-p", str(self.install.shell_dir), "call", "--", target, method, *args]
        try:
            proc = self.run(cmd, capture_output=True, text=True, timeout=3)
        except subprocess.TimeoutExpired as exc:
            raise HostError("the oalc host is not responding") from exc
        except FileNotFoundError as exc:
            raise HostError("qs (quickshell) not found; is quickshell installed?") from exc
        out = proc.stdout.strip()
        if proc.returncode != 0 or out.startswith(IPC_FAILURES) or out.startswith("Not ready"):
            raise HostError(f"host IPC {target} {method} failed: {out or proc.stderr.strip() or 'host not running'}")
        return out

    def plugins(self) -> dict[str, bool]:
        """Installed plugin ids -> enabled, as the running host sees them."""
        try:
            data = json.loads(self.ipc("shell", "listPlugins"))
        except ValueError as exc:
            raise HostError("the host returned an unreadable plugin list") from exc
        return {p["id"]: bool(p.get("enabled")) for p in data if isinstance(p, dict) and "id" in p}

    def wait_for_plugin(self, plugin_id: str, timeout: float = 10.0) -> None:
        # rescanPlugins/startup are async; poll like omarchy-plugin-add does.
        deadline = self.clock() + timeout
        while True:
            try:
                if self.plugins().get(plugin_id):
                    return
            except HostError:
                pass
            if self.clock() >= deadline:
                raise HostError(f"{plugin_id} did not load within {timeout:.0f}s ({JOURNAL_HINT})")
            self.sleep(0.5)
