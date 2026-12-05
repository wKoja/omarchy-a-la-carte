import json
import os
import subprocess
from types import SimpleNamespace

import pytest

from oalc.host import Host, HostError, env_file_text
from oalc.paths import Install, Paths
from oalc.settings import Settings


class FakeRun:
    """Records commands; answers from a list of (returncode, stdout) or a callable."""

    def __init__(self, answers=None):
        self.calls = []
        self.answers = list(answers or [])

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        code, out = self.answers.pop(0) if self.answers else (0, "")
        if isinstance(out, Exception):
            raise out
        return subprocess.CompletedProcess(cmd, code, out, "boom" if code else "")


@pytest.fixture
def paths(tmp_path):
    return Paths.from_env({"HOME": str(tmp_path), "OALC_RUNTIME_DIR": str(tmp_path / "rt")})


def make_host(paths, run, clock=None):
    ticks = iter(range(1000))
    return Host(paths, Install(paths.config.parent / "prefix"), Settings(frame_ms=50, terminal="foot"),
                run=run, sleep=lambda s: None, clock=clock or (lambda: next(ticks)))


def test_env_file_quotes_values():
    assert env_file_text({"A": 'x "y" \\z'}) == 'A="x \\"y\\" \\\\z"\n'


def test_restart_writes_env_and_restarts(paths):
    run = FakeRun()
    make_host(paths, run).restart()
    env = paths.host_env.read_text()
    assert f'OALC_CONFIG_DIR="{paths.config}"' in env
    assert 'OALC_FRAME_MS="50"' in env
    assert 'OALC_TERMINAL="foot"' in env
    assert run.calls == [["systemctl", "--user", "daemon-reload"],
                         ["systemctl", "--user", "restart", "oalc-host.service"]]


def test_enable_and_disable(paths):
    run = FakeRun()
    make_host(paths, run).enable()
    make_host(paths, run).disable()
    assert run.calls == [["systemctl", "--user", "enable", "oalc-host.service"],
                         ["systemctl", "--user", "disable", "oalc-host.service"]]


def test_systemctl_failure_points_at_journal(paths):
    with pytest.raises(HostError, match="journalctl --user -u oalc-host"):
        make_host(paths, FakeRun([(0, ""), (1, "")])).start()


def test_ipc_runs_qs_against_the_host_shell(paths):
    run = FakeRun([(0, "pong\n")])
    host = make_host(paths, run)
    assert host.ipc("shell", "ping") == "pong"
    assert run.calls[0] == ["qs", "ipc", "-n", "-p", str(host.install.shell_dir), "call", "--", "shell", "ping"]


@pytest.mark.parametrize("out", ["Target not found.", "Function not found.", "Not ready to accept queries yet"])
def test_ipc_errors(paths, out):
    with pytest.raises(HostError):
        make_host(paths, FakeRun([(0, out)])).ipc("shell", "ping")


def test_ipc_timeout(paths):
    with pytest.raises(HostError, match="not responding"):
        make_host(paths, FakeRun([(0, subprocess.TimeoutExpired("qs", 3))])).ipc("shell", "ping")


def test_systemctl_missing_binary(paths):
    with pytest.raises(HostError, match="systemctl not found"):
        make_host(paths, FakeRun([(0, FileNotFoundError())])).start()


def test_ipc_missing_binary(paths):
    with pytest.raises(HostError, match="quickshell"):
        make_host(paths, FakeRun([(0, FileNotFoundError())])).ipc("shell", "ping")


def test_wait_for_plugin_polls_until_enabled(paths):
    listing = lambda enabled: json.dumps([{"id": "acme.x", "enabled": enabled}])
    run = FakeRun([(1, ""), (0, listing(False)), (0, listing(True))])
    make_host(paths, run).wait_for_plugin("acme.x")
    assert len(run.calls) == 3


def test_wait_for_plugin_times_out(paths):
    run = FakeRun([(0, "[]")] * 100)
    with pytest.raises(HostError, match="did not load"):
        make_host(paths, run).wait_for_plugin("acme.x", timeout=3)


def test_active(paths):
    assert make_host(paths, FakeRun([(0, "active\n")])).active() is True
    assert make_host(paths, FakeRun([(3, "inactive\n")])).active() is False


def test_env_carries_desktop(paths):
    host = make_host(paths, FakeRun())
    host.settings.terminal = ""
    host.desktop = lambda: SimpleNamespace(name="plasma", default_terminal="konsole")
    host.write_env()
    env = paths.host_env.read_text()
    assert 'OALC_DESKTOP="plasma"' in env
    assert 'OALC_TERMINAL="konsole"' in env or "TERMINAL" in os.environ


def test_env_without_desktop_is_unchanged(paths):
    make_host(paths, FakeRun()).write_env()
    assert "OALC_DESKTOP" not in paths.host_env.read_text()
