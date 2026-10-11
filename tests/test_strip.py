import json

import pytest

from oalc.strip import qualify_color, rewrite_text, strip


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ('home + "/.config/omarchy/plugins/x"', 'home + "/.config/oalc/plugins/x"'),
        ("~/.config/omarchy", "~/.config/oalc"),
        ("$HOME/.local/state/omarchy/current/theme/colors.toml", "$HOME/.local/state/oalc/current/theme/colors.toml"),
        ("${XDG_DATA_HOME:-$HOME/.local/share/omarchy}", "${XDG_DATA_HOME:-$HOME/.local/share/oalc}"),
        (".config/omarchy-extras", ".config/omarchy-extras"),
        ("OMARCHY_PATH", "OMARCHY_PATH"),
    ],
)
def test_rewrite_text(before, after):
    assert rewrite_text(before)[0] == after


def write_plugin(tmp_path, manifest_extra=None, files=None):
    manifest = {"schemaVersion": 1, "id": "acme.x", "name": "X", "version": "1",
                "kinds": ["service"], "entryPoints": {"service": "Service.qml"}}
    manifest.update(manifest_extra or {})
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    for rel, text in (files or {"Service.qml": "Item {}\n"}).items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return tmp_path


def test_strip_rewrites_code_files_only(tmp_path):
    plugin = write_plugin(
        tmp_path,
        files={
            "Service.qml": 'property string d: home + "/.config/omarchy/plugins"\n',
            "README.md": "Lives in ~/.config/omarchy/plugins\n",
            ".git/config": "path = .config/omarchy\n",
        },
    )
    result = strip(plugin)
    assert result.rewrites == {"Service.qml": 1}
    assert "oalc" in (plugin / "Service.qml").read_text()
    assert "omarchy" in (plugin / "README.md").read_text()
    assert "omarchy" in (plugin / ".git/config").read_text()


def test_strip_removes_omarchy_manifest_keys(tmp_path):
    plugin = write_plugin(tmp_path, {"omarchy": {"clonedFrom": "omarchy.clock"}})
    result = strip(plugin)
    assert result.removed_manifest_keys == ["omarchy"]
    assert "omarchy" not in json.loads((plugin / "manifest.json").read_text())


def test_strip_is_idempotent(tmp_path):
    plugin = write_plugin(tmp_path, {"omarchy": {}}, {"Service.qml": "~/.config/omarchy\n"})
    strip(plugin)
    again = strip(plugin)
    assert again.rewrites == {}
    assert again.removed_manifest_keys == []


def test_strip_skips_binary_files(tmp_path):
    plugin = write_plugin(tmp_path)
    (plugin / "blob.json").write_bytes(b"\xff\xfe.config/omarchy")
    assert strip(plugin).rewrites == {}


QML = "import QtQuick\nimport qs.Commons\n\nItem {\n  color: Color.accent\n  border.color: Color.bar.text\n}\n"


def test_qualify_color_aliases_commons_and_qualifies_bare_uses():
    text, n = qualify_color(QML)
    assert n == 2
    assert text == ("import QtQuick\nimport qs.Commons\nimport qs.Commons as Commons\n\nItem {\n"
                    "  color: Commons.Color.accent\n  border.color: Commons.Color.bar.text\n}\n")


@pytest.mark.parametrize(
    "text",
    [
        # Already qualified, as upstream's own shell is (omacom/omarchy#14553).
        "import qs.Commons\nimport qs.Commons as Commons\nItem { color: Commons.Color.accent }\n",
        # No qs.Commons import: a bare Color here may be Qt's own singleton.
        "import QtQuick\nItem { color: Color.accent }\n",
        # Only look-alikes.
        "import qs.Commons\nItem { color: root.Color.x; c: myColor.r; ColorAnimation {} ; s: \"Color.qml\" }\n",
    ],
)
def test_qualify_color_leaves_safe_files_alone(text):
    assert qualify_color(text) == (text, 0)


def test_qualify_color_reuses_an_existing_alias():
    text, n = qualify_color("import qs.Commons\nimport qs.Commons as Commons\nItem { color: Color.accent }\n")
    assert n == 1
    assert text.count("import qs.Commons as Commons") == 1
    assert "Commons.Color.accent" in text


def test_strip_qualifies_color_in_qml_only_and_is_idempotent(tmp_path):
    plugin = write_plugin(tmp_path, files={"Service.qml": QML, "lib/x.js": "var c = Color.accent\n"})
    assert strip(plugin).rewrites == {"Service.qml": 2}
    assert "Commons.Color.accent" in (plugin / "Service.qml").read_text()
    assert (plugin / "lib/x.js").read_text() == "var c = Color.accent\n"
    assert strip(plugin).rewrites == {}
