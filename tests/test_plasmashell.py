import json
import subprocess

import pytest

from oalc.plasmashell import APPLET, TRAY, Applet, Panel, PlasmaError, PlasmaShell


class FakeRun:
    """Records commands; answers from a list of (returncode, stdout, stderr) or an exception."""

    def __init__(self, answers=None):
        self.calls = []
        self.answers = list(answers or [])

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        answer = self.answers.pop(0) if self.answers else (0, "", "")
        if isinstance(answer, Exception):
            raise answer
        code, out, err = answer
        return subprocess.CompletedProcess(cmd, code, out, err)


def reply(text):
    """busctl --json=short's reply to evaluateScript: everything the script print()ed."""
    return (0, json.dumps({"type": "s", "data": [text]}) + "\n", "")


# The test laptop's panel (spec "Test machine"), plus one oalc applet.
LAPTOP_PANELS = [
    {"id": 2, "screen": 0, "location": "bottom", "height": 44, "floating": True, "applets": [
        {"id": 3, "type": "org.kde.plasma.kickoff", "index": 0, "pluginId": ""},
        {"id": 4, "type": "org.kde.plasma.pager", "index": 1, "pluginId": ""},
        {"id": 5, "type": "org.kde.plasma.icontasks", "index": 3, "pluginId": ""},
        {"id": 6, "type": "org.kde.plasma.marginsseparator", "index": 4, "pluginId": ""},
        {"id": 7, "type": TRAY, "index": 5, "pluginId": ""},
        {"id": 18, "type": "org.kde.plasma.digitalclock", "index": 6, "pluginId": ""},
        {"id": 19, "type": "org.kde.plasma.showdesktop", "index": 7, "pluginId": ""},
        {"id": 25, "type": "org.kde.plasma.icon", "index": 2, "pluginId": ""},
        {"id": 29, "type": "org.kde.plasma.panelspacer", "index": 8, "pluginId": ""},
        {"id": 40, "type": APPLET, "index": 9, "pluginId": "acme.weather"},
    ]},
]


def script_of(run, n=0):
    return run.calls[n][-1]


def test_evaluate_calls_busctl():
    run = FakeRun([reply("ok")])
    assert PlasmaShell(run).evaluate("print('ok')") == "ok"
    assert run.calls[0] == ["busctl", "--user", "--json=short", "call", "org.kde.plasmashell", "/PlasmaShell",
                            "org.kde.PlasmaShell", "evaluateScript", "s", "print('ok')"]


def test_evaluate_unreachable_is_plasma_error():
    with pytest.raises(PlasmaError, match="Plasma's desktop shell"):
        PlasmaShell(FakeRun([(1, "", "Call failed: The name org.kde.plasmashell was not provided by any .service files")])).evaluate("x")
    with pytest.raises(PlasmaError, match="busctl"):
        PlasmaShell(FakeRun([FileNotFoundError()])).evaluate("x")
    with pytest.raises(PlasmaError, match="Plasma's desktop shell"):
        PlasmaShell(FakeRun([subprocess.TimeoutExpired("busctl", 10)])).evaluate("x")


def test_script_error_is_reported_as_such():
    err = "Call failed: Error: ReferenceError: nonexistent is not defined at line 1\nBacktrace:\n%entry@:1\n"
    with pytest.raises(PlasmaError, match="plasmashell rejected oalc's script: ReferenceError: nonexistent is not defined"):
        PlasmaShell(FakeRun([(1, "", err)])).evaluate("x")


def test_garbage_reply_is_plasma_error():
    with pytest.raises(PlasmaError, match="unexpected reply"):
        PlasmaShell(FakeRun([(0, "not json", "")])).evaluate("x")
    with pytest.raises(PlasmaError, match="unexpected reply"):
        PlasmaShell(FakeRun([reply("not json")])).panels()


def test_panels_parses_laptop_layout():
    panels = PlasmaShell(FakeRun([reply(json.dumps(LAPTOP_PANELS))])).panels()
    assert panels[0] == Panel(2, 0, "bottom", 44, True, panels[0].applets)
    assert [a.type for a in panels[0].applets][4] == TRAY
    assert [a.plugin_id for a in panels[0].applets if a.type == APPLET] == ["acme.weather"]
    assert panels[0].applets[-1] == Applet(40, APPLET, 9, "acme.weather")


def test_panels_script_reads_plugin_id_of_oalc_applets_only():
    run = FakeRun([reply("[]")])
    assert PlasmaShell(run).panels() == []
    script = script_of(run)
    assert json.dumps(APPLET) in script and 'readConfig("pluginId")' in script


def test_add_applet_writes_config_and_quotes_values():
    run = FakeRun([reply("31")])
    pid = 'evil"id'
    assert PlasmaShell(run).add_applet(2, pid, "text", 1) == 31
    script = script_of(run)
    assert "panelById(2)" in script and f"addWidget({json.dumps(APPLET)})" in script
    assert f'writeConfig("pluginId", {json.dumps(pid)})' in script
    assert 'writeConfig("route", "text")' in script and 'writeConfig("scale", 1)' in script


def test_configure_finds_applet_anywhere():
    run = FakeRun([reply("true")])
    PlasmaShell(run).configure(40, "pixel", 2)
    script = script_of(run)
    assert "panels()" in script and "40" in script
    assert 'writeConfig("route", "pixel")' in script and 'writeConfig("scale", 2)' in script


def test_configure_missing_applet_is_plasma_error():
    with pytest.raises(PlasmaError, match="no Plasma widget 40"):
        PlasmaShell(FakeRun([reply("false")])).configure(40, "pixel", 2)


def test_move_before_is_live():
    run = FakeRun([reply("true")])
    assert PlasmaShell(run).move_before(2, 31, 7) is True
    script = script_of(run)
    assert "panelById(2)" in script and ".index = " in script and "31" in script and "7" in script


def test_move_before_that_did_not_take_needs_restart():
    assert PlasmaShell(FakeRun([reply("false")])).move_before(2, 31, 7) is False


def test_remove_applets_is_live():
    run = FakeRun([reply("true")])
    assert PlasmaShell(run).remove_applets([40, 50]) is True
    script = script_of(run)
    assert "[40, 50]" in script and ".remove()" in script


def test_restart():
    run = FakeRun()
    PlasmaShell(run).restart()
    assert run.calls == [["systemctl", "--user", "restart", "plasma-plasmashell"]]


def test_scans_cover_desktop_containments():
    data = LAPTOP_PANELS + [{"id": 1, "screen": 0, "location": "desktop", "height": 0, "floating": False,
                             "isDesktop": True, "applets": [{"id": 50, "type": APPLET, "index": -1, "pluginId": "acme.weather"}]}]
    run = FakeRun([reply(json.dumps(data))])
    panels = PlasmaShell(run).panels()
    assert "desktops()" in script_of(run)
    assert [p.is_desktop for p in panels] == [False, True]
    assert panels[1].applets[0].plugin_id == "acme.weather"


def test_configure_and_remove_reach_desktop_containments():
    run = FakeRun([reply("true"), reply("true")])
    PlasmaShell(run).configure(50, "text", 1)
    PlasmaShell(run).remove_applets([50])
    assert "desktops()" in script_of(run, 0) and "desktops()" in script_of(run, 1)
