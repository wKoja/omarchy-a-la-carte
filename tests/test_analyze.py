import struct

from oalc.analyze import analyze, omarchy_commands, pixel_scale, render_route, shimmed_commands

KNOWN = frozenset({"omarchy-notification-send", "omarchy-theme-set", "omarchy-menu", "omarchy-launch-editor"})
SHIMMED = frozenset({"omarchy-notification-send", "omarchy-launch-editor"})


def make(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return tmp_path


def run(tmp_path, files, **kw):
    return analyze(make(tmp_path, files), "acme.x", ("bar-widget",), known_commands=KNOWN, shimmed=SHIMMED, **kw)


def test_bundled_command_list_loads():
    cmds = omarchy_commands()
    assert "omarchy-shell" in cmds
    assert len(cmds) > 100
    assert not any(c.startswith("#") for c in cmds)


def test_clean_plugin_is_green(tmp_path):
    r = run(tmp_path, {"BarWidget.qml": "import QtQuick\nItem {}\n"})
    assert r.grade == "green"
    assert r.commands == {}


def test_finds_shimmed_and_unsupported_commands(tmp_path):
    r = run(
        tmp_path,
        {
            "BarWidget.qml": 'Process { command: ["omarchy-notification-send", "hi"] }\n'
            'Process { command: ["bash", "-c", "omarchy-theme-set foo"] }\n'
        },
    )
    assert r.commands == {"omarchy-notification-send": True, "omarchy-theme-set": False}
    assert r.unsupported_commands == ["omarchy-theme-set"]
    assert r.grade == "red"


def test_ignores_names_that_are_not_omarchy_commands(tmp_path):
    r = run(
        tmp_path,
        {
            "BarWidget.qml": '// see https://github.com/acme/omarchy-overview\n'
            'property string bin: dir + "/omarchy-tesla"\n'
            'property string s: "omarchy-menu.script"\n',
        },
    )
    assert r.commands == {}


def test_bin_prefixed_command_counts(tmp_path):
    r = run(tmp_path, {"Service.qml": 'command: [omarchyPath + "/bin/omarchy-menu"]\n'})
    assert r.commands == {"omarchy-menu": False}


def test_extensionless_script_is_scanned(tmp_path):
    r = run(tmp_path, {"helper": "#!/bin/bash\nomarchy-launch-editor x\n"})
    assert r.commands == {"omarchy-launch-editor": True}


def test_paths_and_hyprland(tmp_path):
    r = run(
        tmp_path,
        {
            "BarWidget.qml": "import Quickshell.Hyprland\n"
            'property string t: home + "/.local/state/omarchy/current/theme"\n'
            'property string p: Quickshell.env("OMARCHY_PATH")\n'
        },
    )
    assert r.uses_hyprland
    assert r.omarchy_paths == {".local/state/omarchy", "OMARCHY_PATH"}


def test_native_and_install_scripts_are_yellow(tmp_path):
    r = run(
        tmp_path,
        {
            "BarWidget.qml": "Item {}\n",
            "backend/src/main.rs": "fn main() {}\n",
            "install.sh": "#!/bin/sh\n",
            "node_modules/x/index.ts": "",
        },
    )
    assert r.native_files == ["backend/src/main.rs"]
    assert r.install_scripts == ["install.sh"]
    assert r.grade == "yellow"


TEXT_WIDGET = """import QtQuick
import qs.Ui
// Mentions Image { and Canvas { in a comment
BarWidget {
  id: root
  property string url: "https://example.com/Image {"
  Loader { id: panelLoader; source: Qt.resolvedUrl("Panel.qml") }
  Timer { interval: 1000; running: true }
  Process { id: proc; stdout: StdioCollector { } }
  BarIconButton { id: button; text: "X"; onPressed: function(b) { root.toggle() } }
}
"""

PIXEL_WIDGET = """BarWidget {
  BarIconButton {
    iconComponent: Component {
      Item {
        Image { source: Qt.resolvedUrl("assets/cat_" + root.frame + ".png"); smooth: false }
      }
    }
  }
}
"""


def png(path, width):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", width, width) + b"\x08\x06\x00\x00\x00")


def test_single_button_widget_is_text():
    assert render_route(TEXT_WIDGET) == "text"


def test_button_with_pill_is_text():
    assert render_route("BarWidget { Rectangle { } WidgetButton { } }") == "text"


def test_image_widget_is_pixel():
    assert render_route(PIXEL_WIDGET) == "pixel"


def test_two_buttons_are_pixel():
    assert render_route("BarWidget { Row { WidgetButton { } WidgetButton { } } }") == "pixel"


def test_canvas_is_pixel():
    assert render_route("BarWidget { Canvas { } }") == "pixel"


def test_hidpi_assets_render_at_2x(tmp_path):
    png(tmp_path / "assets/cat_0.png", 32)
    assert pixel_scale(tmp_path, PIXEL_WIDGET) == 2


def test_small_assets_render_at_1x(tmp_path):
    png(tmp_path / "assets/cat_0.png", 16)
    assert pixel_scale(tmp_path, PIXEL_WIDGET) == 1


def test_analyze_sets_route_for_bar_widgets(tmp_path):
    png(tmp_path / "assets/cat_0.png", 32)
    r = run(tmp_path, {"BarWidget.qml": PIXEL_WIDGET}, bar_entry="BarWidget.qml")
    assert (r.route, r.scale) == ("pixel", 2)


def test_analyze_without_bar_entry_has_no_route(tmp_path):
    r = run(tmp_path, {"BarWidget.qml": TEXT_WIDGET})
    assert (r.route, r.scale) == (None, 1)


def test_shimmed_commands_reads_real_files_only(tmp_path):
    (tmp_path / "omarchy-shell").write_text("#!/bin/bash\n")
    (tmp_path / "_fallback").write_text("#!/bin/bash\n")
    (tmp_path / "omarchy-menu").symlink_to("_fallback")
    assert shimmed_commands(tmp_path) == frozenset({"omarchy-shell"})
    assert shimmed_commands(tmp_path / "missing") == frozenset()


def test_plasma_grades_hyprland_use_yellow(tmp_path):
    files = {"BarWidget.qml": "import Quickshell.Hyprland\nItem {}\n"}
    assert run(tmp_path, files, desktop="plasma").grade == "yellow"
    assert run(tmp_path, files).grade == "green"  # Hyprland unchanged


def test_red_still_wins_on_plasma(tmp_path):
    files = {"BarWidget.qml": 'import Quickshell.Hyprland\nItem { property string c: "omarchy-theme-set" }\n'}
    assert run(tmp_path, files, desktop="plasma").grade == "red"
