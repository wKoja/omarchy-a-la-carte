from io import StringIO
from types import SimpleNamespace

from oalc.style import Style


class Tty(StringIO):
    def isatty(self):
        return True


# --- gating ---------------------------------------------------------------

def test_of_plain_for_non_tty():
    assert Style.of(StringIO()).emoji is False


def test_of_emoji_for_tty_without_no_color(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert Style.of(Tty()).emoji is True


def test_of_plain_for_tty_with_no_color(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert Style.of(Tty()).emoji is False


def test_of_plain_when_isatty_raises():
    class Broken:
        def isatty(self):
            raise ValueError("no fd")
    assert Style.of(Broken()).emoji is False


# --- vocabulary (emoji vs plain) ------------------------------------------

def test_grade_line():
    assert Style(emoji=True).grade_line("green", "should work") == "🟢 compatibility: should work"
    assert Style(emoji=True).grade_line("yellow", "manual") == "🟡 compatibility: manual"
    assert Style(emoji=True).grade_line("red", "nope") == "🔴 compatibility: nope"
    assert Style(emoji=False).grade_line("green", "should work") == "compatibility: green: should work"


def test_command():
    assert Style(emoji=True).command("omarchy-x", True) == "  command:  omarchy-x  ✔ shimmed"
    assert Style(emoji=True).command("omarchy-x", False) == "  command:  omarchy-x  ✖ UNSUPPORTED"
    assert Style(emoji=False).command("omarchy-x", True) == "  command:  omarchy-x (shimmed)"
    assert Style(emoji=False).command("omarchy-x", False) == "  command:  omarchy-x (UNSUPPORTED)"


def test_verified():
    assert Style(emoji=True).verified(True) == "✅ verified"
    assert Style(emoji=True).verified(False) == "unverified"
    assert Style(emoji=False).verified(True) == "verified"
    assert Style(emoji=False).verified(False) == "unverified"


def test_warn_and_caution():
    assert Style(emoji=True).warn("x") == "⚠️  x"
    assert Style(emoji=False).warn("x") == "x"
    assert Style(emoji=True).caution("x") == "⚠️  x"
    assert Style(emoji=False).caution("x") == "warning: x"


def test_pkg_installed_removed():
    assert Style(emoji=True).pkg("W 1.0") == "📦 W 1.0"
    assert Style(emoji=False).pkg("W 1.0") == "W 1.0"
    assert Style(emoji=True).installed("a.b") == "✅ installed a.b"
    assert Style(emoji=False).installed("a.b") == "installed a.b"
    assert Style(emoji=True).removed("a.b") == "🗑️  removed a.b"
    assert Style(emoji=False).removed("a.b") == "removed a.b"


def test_host_state():
    assert Style(emoji=True).host_state(True) == "🟢 running"
    assert Style(emoji=True).host_state(False) == "⚫ stopped"
    assert Style(emoji=False).host_state(True) == "running"
    assert Style(emoji=False).host_state(False) == "stopped"


def test_grade_dot():
    assert Style(emoji=True).grade_dot("green") == "🟢 "
    assert Style(emoji=True).grade_dot("weird") == "⚪ "
    assert Style(emoji=False).grade_dot("green") == ""


def test_fail():
    assert Style(emoji=True).fail("oalc: boom") == "❌ oalc: boom"
    assert Style(emoji=False).fail("oalc: boom") == "oalc: boom"
