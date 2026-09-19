from oalc.analyze import analyze, omarchy_commands

KNOWN = frozenset({"omarchy-notification-send", "omarchy-theme-set", "omarchy-menu", "omarchy-launch-editor"})


def make(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return tmp_path


def run(tmp_path, files):
    return analyze(make(tmp_path, files), "acme.x", ("bar-widget",), known_commands=KNOWN)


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
