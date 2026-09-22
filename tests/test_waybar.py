import io
import json
import shutil
import signal
import subprocess
from datetime import datetime
from types import SimpleNamespace

import pytest

from oalc.paths import Paths
from oalc.waybar import (
    ManualEdit,
    Placement,
    Waybar,
    WaybarError,
    add_include,
    append_to_section,
    module_name,
    pixel_module,
    place,
    remove_everywhere,
    text_module,
    unplace,
)

CONFIG = """[
    {
        "output": "DP-2",
        "height": 26,
        "modules-left": ["custom/ws1", "custom/layout"],
        "modules-right": ["custom/weather", "clock", "tray"]
    },
    {
        "output": "HDMI-A-1",
        "modules-left": ["custom/layout"]
    }
]
"""
STYLE = '@import "colors.css";\n* { font-size: 14px; }\n'


def fake_waybar(proc, pid, argv=("waybar",), environ=("GTK_TOOLTIP_TIMEOUT=0",), maps=""):
    d = proc / str(pid)
    d.mkdir()
    (d / "comm").write_text("waybar\n")
    (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    (d / "environ").write_bytes(b"\0".join(e.encode() for e in environ) + b"\0")
    (d / "maps").write_text(maps)
    (d / "cwd").symlink_to(proc)
    return d


@pytest.fixture
def env(tmp_path):
    paths = Paths.from_env({"HOME": str(tmp_path / "home"), "OALC_RUNTIME_DIR": str(tmp_path / "rt")})
    paths.waybar.mkdir(parents=True)
    (paths.waybar / "config").write_text(CONFIG)
    (paths.waybar / "style.css").write_text(STYLE)
    proc = tmp_path / "proc"
    proc.mkdir()
    ns = SimpleNamespace(paths=paths, proc=proc, kills=[], spawned=[], out=io.StringIO(), layers=None)

    def kill(pid, sig):
        ns.kills.append((pid, sig))
        if sig == signal.SIGTERM:
            shutil.rmtree(proc / str(pid))

    def run(cmd, **kwargs):
        if ns.layers is None:
            raise FileNotFoundError("hyprctl")
        return subprocess.CompletedProcess(cmd, 0, json.dumps(ns.layers), "")

    ns.wb = Waybar(paths, ns.out, run=run, spawn=lambda argv, **kw: ns.spawned.append((argv, kw)), kill=kill,
                   proc=proc, now=lambda: datetime(2026, 9, 18, 20, 0, 0), sleep=lambda s: None)
    return ns


def test_module_names():
    assert module_name("eduardodallecort.weather-radar", "text", set()) == "custom/oalc-weather-radar"
    assert module_name("a.cat", "pixel", {"cffi/oalc-cat"}) == "cffi/oalc-cat-2"


def test_text_module_commands():
    m = text_module("/opt/my apps/oalc", "a.cat")
    assert m["exec"] == "'/opt/my apps/oalc' bridge watch a.cat"
    assert m["return-type"] == "json"
    assert m["on-click-right"] == "'/opt/my apps/oalc' bridge click a.cat right"
    assert m["on-scroll-down"] == "'/opt/my apps/oalc' bridge scroll a.cat down"


def test_pixel_module_crop():
    assert pixel_module("/l/oalc_waybar.so", "a.cat", 40, 1) == {
        "module_path": "/l/oalc_waybar.so", "id": "a.cat", "crop-height": 36}
    assert pixel_module("/l/oalc_waybar.so", "a.cat", 40, 2)["crop-width"] == 36


def test_add_include_to_each_bar_once():
    text = add_include(CONFIG, "/w/oalc.json")
    assert [bar["include"] for bar in json.loads(text)] == [["/w/oalc.json"], ["/w/oalc.json"]]
    assert '    {\n        "include": ["/w/oalc.json"],\n        "output": "DP-2"' in text
    assert add_include(text, "/w/oalc.json") == text


def test_add_include_to_other_shapes():
    assert json.loads(add_include("{}", "/w/o.json")) == {"include": ["/w/o.json"]}
    assert json.loads(add_include('{"include": "a.json"}', "/w/o.json"))["include"] == ["a.json", "/w/o.json"]
    assert json.loads(add_include('{"include": ["a.json"]}', "/w/o.json"))["include"] == ["a.json", "/w/o.json"]


@pytest.mark.parametrize("mode", ["after", "before", "replace"])
def test_place_then_unplace_restores_bytes(mode):
    placement = Placement(mode, "custom/weather" if mode != "replace" else "custom/layout")
    placed = place(CONFIG, "custom/oalc-x", placement)
    assert "custom/oalc-x" in json.loads(placed)[0]["modules-left" if mode == "replace" else "modules-right"]
    assert unplace(placed, "custom/oalc-x", placement) == CONFIG


MULTILINE = '{\n  "modules-left": [\n    "a",\n    "b",\n    "c"\n  ]\n}\n'


@pytest.mark.parametrize("mode,anchor", [("after", "b"), ("before", "b"), ("replace", "b")])
def test_round_trip_multiline(mode, anchor):
    p = Placement(mode, anchor)
    placed = place(MULTILINE, "custom/oalc-x", p)
    assert "custom/oalc-x" in json.loads(placed)["modules-left"]
    assert unplace(placed, "custom/oalc-x", p) == MULTILINE


def test_place_picks_first_bar_or_given_output():
    first = json.loads(place(CONFIG, "cffi/oalc-cat", Placement("replace", "custom/layout")))
    assert first[0]["modules-left"] == ["custom/ws1", "cffi/oalc-cat"]
    assert first[1]["modules-left"] == ["custom/layout"]
    hdmi = json.loads(place(CONFIG, "cffi/oalc-cat", Placement("replace", "custom/layout", "HDMI-A-1")))
    assert hdmi[1]["modules-left"] == ["cffi/oalc-cat"]


def test_place_unknown_anchor():
    with pytest.raises(WaybarError, match="custom/nope"):
        place(CONFIG, "custom/oalc-x", Placement("after", "custom/nope"))


def test_add_edits_config_and_css_with_backups(env):
    placed = env.wb.add("custom/oalc-radar", {"exec": "x"}, Placement("after", "custom/weather"))
    assert placed is True
    config = env.paths.waybar / "config"
    bars = json.loads(config.read_text())
    assert bars[0]["modules-right"] == ["custom/weather", "custom/oalc-radar", "clock", "tray"]
    assert bars[0]["include"] == [str(env.paths.waybar / "oalc.json")]
    assert (env.paths.waybar / "config.oalc-20260918-200000").read_text() == CONFIG
    assert (env.paths.waybar / "style.css").read_text() == '@import "oalc.css";\n' + STYLE
    assert json.loads((env.paths.waybar / "oalc.json").read_text()) == {"custom/oalc-radar": {"exec": "x"}}
    css = (env.paths.waybar / "oalc.css").read_text()
    assert ".oalc-down" in css
    assert ".oalc {" in css and "padding" in css
    assert '+        "include"' in env.out.getvalue()


def test_second_edit_in_the_same_second_keeps_the_first_backup(env):
    env.wb.add("custom/oalc-a", {}, Placement("after", "clock"))
    env.wb.add("custom/oalc-b", {}, Placement("after", "tray"))
    assert (env.paths.waybar / "config.oalc-20260918-200000").read_text() == CONFIG
    assert (env.paths.waybar / "config.oalc-20260918-200000-2").exists()


def test_unparseable_config_needs_a_manual_edit(env):
    (env.paths.waybar / "config").write_text("// comment\n" + CONFIG)
    with pytest.raises(ManualEdit, match="custom/oalc-radar"):
        env.wb.add("custom/oalc-radar", {"exec": "x"}, None)
    assert "custom/oalc-radar" in json.loads((env.paths.waybar / "oalc.json").read_text())


def test_missing_anchor_still_adds_the_include(env):
    assert env.wb.add("custom/oalc-radar", {}, Placement("after", "custom/nope")) is False
    assert "include" in json.loads((env.paths.waybar / "config").read_text())[0]
    assert "custom/nope" in env.out.getvalue()


def test_remove_restores_the_config(env):
    placement = Placement("replace", "custom/layout")
    env.wb.add("cffi/oalc-cat", {}, placement)
    env.wb.remove("cffi/oalc-cat", placement)
    assert (env.paths.waybar / "config").read_text() == add_include(CONFIG, str(env.paths.waybar / "oalc.json"))
    assert json.loads((env.paths.waybar / "oalc.json").read_text()) == {}


def test_add_append_places_on_all_bars(env):
    placed = env.wb.add("cffi/oalc-cat", {"id": "x"}, Placement("append", section="left"))
    assert placed is True
    bars = json.loads((env.paths.waybar / "config").read_text())
    assert bars[0]["modules-left"] == ["custom/ws1", "cffi/oalc-cat", "custom/layout"]
    assert bars[1]["modules-left"] == ["cffi/oalc-cat", "custom/layout"]


def test_remove_append_strips_from_all_bars(env):
    p = Placement("append", section="left")
    env.wb.add("cffi/oalc-cat", {"id": "x"}, p)
    env.wb.remove("cffi/oalc-cat", p)
    bars = json.loads((env.paths.waybar / "config").read_text())
    assert all("cffi/oalc-cat" not in b.get("modules-left", []) for b in bars)


def test_config_file_from_running_waybar(env):
    fake_waybar(env.proc, 42, argv=("waybar", "-c", "/x/cfg.jsonc", "--style=/x/s.css"))
    assert str(env.wb.config_file()) == "/x/cfg.jsonc"
    assert str(env.wb.style_file()) == "/x/s.css"


def test_reload_signals_every_waybar(env):
    fake_waybar(env.proc, 42)
    fake_waybar(env.proc, 43)
    env.wb.reload()
    assert env.kills == [(42, signal.SIGUSR2), (43, signal.SIGUSR2)]


def test_restart_relaunches_with_the_same_argv_env_and_cwd(env):
    fake_waybar(env.proc, 42, argv=("waybar", "-l", "info"))
    env.wb.reload(restart=True)
    assert env.kills == [(42, signal.SIGTERM)]
    argv, kw = env.spawned[0]
    assert argv == ["waybar", "-l", "info"]
    assert kw["env"] == {"GTK_TOOLTIP_TIMEOUT": "0"}
    assert kw["cwd"] == str(env.proc)
    assert kw["start_new_session"] is True


def test_no_waybar_running(env):
    env.wb.reload()
    assert env.kills == [] and "isn't running" in env.out.getvalue()


def test_module_is_stale(env, tmp_path):
    so = tmp_path / "oalc_waybar.so"
    fake_waybar(env.proc, 42, maps=f"7f00-7f10 r-xp 0 00:1 5 {so} (deleted)\n")
    assert env.wb.module_is_stale(so) is True
    (env.proc / "42" / "maps").write_text(f"7f00-7f10 r-xp 0 00:1 5 {so}\n")
    assert env.wb.module_is_stale(so) is False


def test_detect_height_prefers_the_rendered_waybar(env):
    env.layers = {"DP-2": {"levels": {"0": [], "2": [{"namespace": "waybar", "w": 1920, "h": 40}]}}}
    assert env.wb.detect_height() == 40


def test_detect_height_falls_back_to_the_config(env):
    assert env.wb.detect_height() == 26


OBJ = '{\n  "output": "DP-2",\n  "modules-left": ["ws"],\n  "modules-right": ["clock", "tray"]\n}\n'
ARR = ('[\n  {"output": "A", "modules-right": ["clock"]},\n'
       '  {"output": "B", "modules-left": ["ws"], "modules-right": ["net"]}\n]\n')


def test_append_to_section_object():
    out = append_to_section(OBJ, "cffi/oalc-cat", "right")
    assert json.loads(out)["modules-right"] == ["clock", "cffi/oalc-cat", "tray"]


def test_append_to_section_all_bars():
    out = append_to_section(ARR, "custom/oalc-x", "right")
    bars = json.loads(out)
    assert bars[0]["modules-right"] == ["custom/oalc-x", "clock"]
    assert bars[1]["modules-right"] == ["custom/oalc-x", "net"]


def test_append_to_section_one_bar_only():
    out = append_to_section(ARR, "custom/oalc-x", "right", bar="B")
    bars = json.loads(out)
    assert "custom/oalc-x" not in bars[0]["modules-right"]
    assert bars[1]["modules-right"] == ["custom/oalc-x", "net"]


def test_append_to_section_falls_back_to_right():
    # no modules-center exists, so a center widget lands in modules-right
    out = append_to_section(OBJ, "custom/oalc-x", "center")
    assert json.loads(out)["modules-right"] == ["clock", "custom/oalc-x", "tray"]


def test_append_to_section_left():
    out = append_to_section(OBJ, "custom/oalc-x", "left")
    assert json.loads(out)["modules-left"] == ["custom/oalc-x", "ws"]


def test_append_is_idempotent():
    out = append_to_section(OBJ, "custom/oalc-x", "right")
    assert append_to_section(out, "custom/oalc-x", "right") == out


def test_append_to_empty_list():
    cfg = '{\n  "modules-right": []\n}\n'
    out = append_to_section(cfg, "custom/oalc-x", "right")
    assert json.loads(out)["modules-right"] == ["custom/oalc-x"]


def test_bar_with_no_modules_lists_is_skipped():
    cfg = '{\n  "output": "DP-2"\n}\n'
    assert append_to_section(cfg, "custom/oalc-x", "right") == cfg


@pytest.mark.parametrize("cfg,section", [(OBJ, "right"), (OBJ, "left"), (ARR, "right")])
def test_append_then_remove_everywhere_is_byte_exact(cfg, section):
    placed = append_to_section(cfg, "custom/oalc-x", section)
    assert "custom/oalc-x" in placed
    assert remove_everywhere(placed, "custom/oalc-x") == cfg


def test_append_then_remove_multiline_byte_exact():
    cfg = '{\n  "modules-right": [\n    "clock",\n    "tray"\n  ]\n}\n'
    placed = append_to_section(cfg, "custom/oalc-x", "right")
    assert remove_everywhere(placed, "custom/oalc-x") == cfg


def test_remove_everywhere_strips_from_all_bars():
    placed = append_to_section(ARR, "custom/oalc-x", "right")
    assert "custom/oalc-x" not in remove_everywhere(placed, "custom/oalc-x")


def test_remove_everywhere_duplicate_in_one_list_stays_valid_json():
    import json as _json
    cfg = '{\n  "modules-right": ["m", "m", "clock"]\n}\n'
    out = remove_everywhere(cfg, "m")
    _json.loads(out)  # must stay valid JSON (no overlapping-cut corruption)
    assert out.count('"m"') <= 1


def test_append_lands_before_last_not_at_edge():
    cfg = '{\n  "modules-right": ["a", "b", "clock", "tray"]\n}\n'
    out = append_to_section(cfg, "custom/oalc-x", "right")
    right = __import__("json").loads(out)["modules-right"]
    assert right == ["a", "b", "clock", "custom/oalc-x", "tray"]
    assert right[-1] != "custom/oalc-x"  # never the edge
    assert remove_everywhere(out, "custom/oalc-x") == cfg  # still byte-exact
