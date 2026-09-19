import html
import json
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

# What Waybar shows while the host is down: nothing (an empty text hides the
# module), with a class the user's CSS can target.
DOWN = {"text": "", "tooltip": "oalc host is not running", "class": "oalc oalc-down"}
BACKOFF_START = 0.5
BACKOFF_MAX = 5.0
WHEEL_STEP = 120  # one wheel notch in Qt angleDelta units


class BridgeError(Exception):
    pass


class OutputClosed(Exception):
    """Waybar closed our stdout; stop relaying. Deliberately not an OSError."""


def request(sock_path: Path, payload: dict, timeout: float = 2.0) -> dict:
    """Send one request line to the host and return its one-line JSON reply."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect(str(sock_path))
            sock.sendall((json.dumps(payload) + "\n").encode())
            with sock.makefile("r", encoding="utf-8") as reader:
                line = reader.readline()
    except OSError as exc:
        raise BridgeError(f"oalc host is not reachable at {sock_path}: {exc}") from exc
    if not line:
        raise BridgeError("oalc host closed the connection")
    try:
        return json.loads(line)
    except ValueError as exc:
        raise BridgeError(f"unreadable reply from the oalc host: {line!r}") from exc


def waybar_line(state: dict) -> str:
    """A host state line as Waybar custom-module JSON (text and tooltip are Pango markup)."""
    return json.dumps(
        {
            "text": html.escape(str(state.get("text", "")), quote=False),
            "tooltip": html.escape(str(state.get("tooltip", "")), quote=False),
            # A constant `oalc` class alongside the widget's own state class, so a
            # user's style.css and oalc.css can style every oalc module with `.oalc`.
            "class": ("oalc " + str(state.get("class", ""))).strip(),
        },
        ensure_ascii=False,
    )


def _emit(out: TextIO, line: str) -> None:
    try:
        print(line, file=out, flush=True)
    except OSError as exc:
        raise OutputClosed from exc


def watch(
    sock_path: Path,
    plugin_id: str,
    out: TextIO = sys.stdout,
    sleep: Callable[[float], None] = time.sleep,
    keep_going: Callable[[], bool] = lambda: True,
) -> None:
    """Relay the widget's state to Waybar, reconnecting with backoff when the host goes away."""
    delay = BACKOFF_START
    shown_down = False
    while keep_going():
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.connect(str(sock_path))
                sock.sendall((json.dumps({"op": "watch", "id": plugin_id}) + "\n").encode())
                with sock.makefile("r", encoding="utf-8") as reader:
                    for line in reader:
                        _emit(out, waybar_line(json.loads(line)))
                        shown_down = False
                        delay = BACKOFF_START
        except (OSError, ValueError):
            pass
        if not shown_down:
            _emit(out, json.dumps(DOWN))
            shown_down = True
        sleep(delay)
        delay = min(delay * 2, BACKOFF_MAX)


def cursor_position(run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> tuple[int, str] | None:
    """The cursor's x relative to the monitor it's on, and that monitor's name."""
    try:
        pos = json.loads(run(["hyprctl", "-j", "cursorpos"], capture_output=True, text=True, timeout=2).stdout)
        monitors = json.loads(run(["hyprctl", "-j", "monitors"], capture_output=True, text=True, timeout=2).stdout)
        for mon in monitors:
            scale = mon.get("scale") or 1
            width, height = mon["width"] / scale, mon["height"] / scale
            if mon["x"] <= pos["x"] < mon["x"] + width and mon["y"] <= pos["y"] < mon["y"] + height:
                return int(pos["x"] - mon["x"]), str(mon["name"])
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None
    return None


def click(
    sock_path: Path,
    plugin_id: str,
    button: str,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> dict:
    payload: dict = {"op": "click", "id": plugin_id, "button": button}
    if (where := cursor_position(run)) is not None:
        payload["x"], payload["monitor"] = where
    return request(sock_path, payload)


def scroll(sock_path: Path, plugin_id: str, direction: str) -> dict:
    delta = WHEEL_STEP if direction == "up" else -WHEEL_STEP
    return request(sock_path, {"op": "scroll", "id": plugin_id, "delta": delta})


def tooltip(sock_path: Path, plugin_id: str) -> str:
    return str(request(sock_path, {"op": "tooltip", "id": plugin_id}).get("tooltip", ""))
