import io
import json
import socket
import subprocess
import threading

import pytest

from oalc.bridge import DOWN, BridgeError, OutputClosed, click, request, scroll, tooltip, watch, waybar_line


class FakeHost(threading.Thread):
    """Accepts connections one at a time; replies with handler(request) lines, then closes."""

    def __init__(self, path, handler):
        super().__init__(daemon=True)
        self.requests = []
        self.handler = handler
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(path))
        self.server.listen()
        self.start()

    def run(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            with conn:
                req = json.loads(conn.makefile("r").readline())
                self.requests.append(req)
                for reply in self.handler(req):
                    conn.sendall((json.dumps(reply) + "\n").encode())


def fake_run(answers):
    def run(cmd, **kwargs):
        out = answers[cmd[-1]]
        if isinstance(out, Exception):
            raise out
        return subprocess.CompletedProcess(cmd, 0, json.dumps(out), "")
    return run


def test_waybar_line_escapes_markup():
    line = waybar_line({"id": "a", "text": "<b>&</b>", "tooltip": "1 < 2", "class": "active"})
    assert json.loads(line) == {"text": "&lt;b&gt;&amp;&lt;/b&gt;", "tooltip": "1 &lt; 2", "class": "oalc active"}


def test_waybar_line_class_is_oalc_when_state_has_none():
    assert json.loads(waybar_line({"text": "x"}))["class"] == "oalc"


def test_watch_relays_states_then_reports_down(tmp_path):
    host = FakeHost(tmp_path / "s", lambda req: [{"id": "a", "text": "1", "tooltip": "t", "class": ""},
                                                 {"id": "a", "text": "2", "tooltip": "", "class": "active"}])
    out, sleeps = io.StringIO(), []
    watch(tmp_path / "s", "a", out=out, sleep=sleeps.append, keep_going=lambda: not sleeps)
    assert host.requests == [{"op": "watch", "id": "a"}]
    assert [json.loads(line) for line in out.getvalue().splitlines()] == [
        {"text": "1", "tooltip": "t", "class": "oalc"},
        {"text": "2", "tooltip": "", "class": "oalc active"},
        DOWN,
    ]
    assert sleeps == [0.5]


def test_watch_backs_off_and_reports_down_once(tmp_path):
    out, sleeps = io.StringIO(), []
    watch(tmp_path / "none", "a", out=out, sleep=sleeps.append, keep_going=lambda: len(sleeps) < 6)
    assert out.getvalue().splitlines() == [json.dumps(DOWN)]
    assert sleeps == [0.5, 1.0, 2.0, 4.0, 5.0, 5.0]


def test_watch_stops_when_waybar_goes_away(tmp_path):
    class Closed(io.StringIO):
        def write(self, s):
            raise BrokenPipeError

    with pytest.raises(OutputClosed):
        watch(tmp_path / "none", "a", out=Closed(), sleep=lambda s: None)


def test_click_sends_cursor_position(tmp_path):
    host = FakeHost(tmp_path / "s", lambda req: [{"ok": True}])
    run = fake_run({
        "cursorpos": {"x": 2300, "y": 10},
        "monitors": [{"name": "DP-1", "x": 0, "y": 0, "width": 1920, "height": 1080, "scale": 1},
                     {"name": "DP-2", "x": 1920, "y": 0, "width": 3840, "height": 2160, "scale": 2}],
    })
    assert click(tmp_path / "s", "a", "left", run=run) == {"ok": True}
    assert host.requests == [{"op": "click", "id": "a", "button": "left", "x": 380, "monitor": "DP-2"}]


def test_click_without_hyprland_sends_no_position(tmp_path):
    host = FakeHost(tmp_path / "s", lambda req: [{"ok": True}])
    click(tmp_path / "s", "a", "right", run=fake_run({"cursorpos": FileNotFoundError(), "monitors": []}))
    assert host.requests == [{"op": "click", "id": "a", "button": "right"}]


def test_scroll_and_tooltip(tmp_path):
    host = FakeHost(tmp_path / "s", lambda req: [{"ok": True, "tooltip": "CPU 5%"}])
    scroll(tmp_path / "s", "a", "up")
    scroll(tmp_path / "s", "a", "down")
    assert tooltip(tmp_path / "s", "a") == "CPU 5%"
    assert host.requests[:2] == [{"op": "scroll", "id": "a", "delta": 120}, {"op": "scroll", "id": "a", "delta": -120}]


def test_request_when_host_is_down(tmp_path):
    with pytest.raises(BridgeError, match="not reachable"):
        request(tmp_path / "none", {"op": "tooltip", "id": "a"})
