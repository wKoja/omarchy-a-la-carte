import json

import pytest

from oalc.manifest import ManifestError, validate


def write_plugin(tmp_path, **over):
    manifest = {
        "schemaVersion": 1,
        "id": "acme.weather",
        "name": "Weather",
        "version": "1.0.0",
        "kinds": ["bar-widget"],
        "entryPoints": {"barWidget": "BarWidget.qml"},
    }
    manifest.update(over)
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "BarWidget.qml").write_text("import QtQuick\nItem {}\n")
    return tmp_path


def test_valid_manifest(tmp_path):
    m = validate(write_plugin(tmp_path))
    assert m.id == "acme.weather"
    assert m.kinds == ("bar-widget",)
    assert m.entry_points == {"barWidget": "BarWidget.qml"}


def test_missing_manifest(tmp_path):
    with pytest.raises(ManifestError, match="missing manifest.json"):
        validate(tmp_path)


def test_invalid_json(tmp_path):
    (tmp_path / "manifest.json").write_text("{nope")
    with pytest.raises(ManifestError, match="not valid JSON"):
        validate(tmp_path)


@pytest.mark.parametrize("version", ["1", 2, None, True])
def test_schema_version_must_be_int_1(tmp_path, version):
    with pytest.raises(ManifestError, match="schemaVersion"):
        validate(write_plugin(tmp_path, schemaVersion=version))


def test_missing_required_field(tmp_path):
    plugin = write_plugin(tmp_path)
    data = json.loads((plugin / "manifest.json").read_text())
    del data["version"]
    (plugin / "manifest.json").write_text(json.dumps(data))
    with pytest.raises(ManifestError, match="'version'"):
        validate(plugin)


@pytest.mark.parametrize("bad_id", ["-x", "a..b", "a/b", "", "omarchy.clock"])
def test_bad_ids(tmp_path, bad_id):
    with pytest.raises(ManifestError):
        validate(write_plugin(tmp_path, id=bad_id))


def test_empty_kinds(tmp_path):
    with pytest.raises(ManifestError, match="kinds"):
        validate(write_plugin(tmp_path, kinds=[]))


@pytest.mark.parametrize("ep", ["/etc/passwd", "../x.qml", "Missing.qml"])
def test_bad_entry_points(tmp_path, ep):
    with pytest.raises(ManifestError, match="entry point"):
        validate(write_plugin(tmp_path, entryPoints={"barWidget": ep}))


def test_kind_requires_entry_point(tmp_path):
    with pytest.raises(ManifestError, match="entryPoints.overlay"):
        validate(write_plugin(tmp_path, kinds=["bar-widget", "overlay"]))


def test_bad_default_section(tmp_path):
    with pytest.raises(ManifestError, match="defaultSection"):
        validate(write_plugin(tmp_path, barWidget={"defaultSection": "top"}))


def test_symlink_rejected(tmp_path):
    plugin = write_plugin(tmp_path)
    (plugin / "link").symlink_to("/etc/passwd")
    with pytest.raises(ManifestError, match="symlinks"):
        validate(plugin)


def test_symlink_inside_git_is_ignored(tmp_path):
    plugin = write_plugin(tmp_path)
    (plugin / ".git").mkdir()
    (plugin / ".git" / "link").symlink_to("/etc/passwd")
    assert validate(plugin).id == "acme.weather"
