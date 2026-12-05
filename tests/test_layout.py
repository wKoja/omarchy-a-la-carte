import json

import pytest

from oalc import layout
from oalc.desktop import Geometry
from oalc.layout import LayoutError

DEFAULTS = {"version": 1, "bar": {"position": "top", "layout": {"left": [], "center": [], "right": []}},
            "plugins": [], "disabledPlugins": ["omarchy.lock"]}


@pytest.fixture
def defaults(tmp_path):
    path = tmp_path / "defaults.json"
    path.write_text(json.dumps(DEFAULTS))
    return path


@pytest.fixture
def config(tmp_path, defaults):
    return layout.load(tmp_path / "shell.json", defaults)


def test_load_seeds_from_defaults(config):
    assert config == DEFAULTS


def test_load_prefers_user_file(tmp_path, defaults):
    user = tmp_path / "shell.json"
    user.write_text('{"version": 1, "plugins": [{"id": "x"}]}')
    assert layout.load(user, defaults)["plugins"] == [{"id": "x"}]


def test_load_bad_json_is_a_clean_error(tmp_path, defaults):
    user = tmp_path / "shell.json"
    user.write_text("{")
    with pytest.raises(LayoutError, match="shell.json"):
        layout.load(user, defaults)


def test_add_bar_widget_records_route(config):
    layout.add_bar_widget(config, "acme.cat", "left", "pixel", 2)
    assert config["bar"]["layout"]["left"] == [{"id": "acme.cat", "oalcRender": "pixel", "oalcScale": 2}]


def test_add_bar_widget_replaces_previous_entry(config):
    layout.add_bar_widget(config, "acme.cat", "left", "pixel", 2)
    layout.add_bar_widget(config, "acme.cat", "right", "text", 1)
    assert config["bar"]["layout"]["left"] == []
    assert config["bar"]["layout"]["right"] == [{"id": "acme.cat", "oalcRender": "text", "oalcScale": 1}]


def test_unknown_section_goes_right(config):
    layout.add_bar_widget(config, "acme.cat", "top", "text", 1)
    assert config["bar"]["layout"]["right"][0]["id"] == "acme.cat"


def test_add_and_remove_plugin(config):
    layout.add_plugin(config, "acme.svc")
    assert config["plugins"] == [{"id": "acme.svc"}]
    assert layout.remove(config, "acme.svc") is True
    assert config["plugins"] == []
    assert layout.remove(config, "acme.svc") is False


def test_save_round_trips(tmp_path, config, defaults):
    layout.add_plugin(config, "acme.svc")
    layout.save(tmp_path / "cfg" / "shell.json", config)
    assert layout.load(tmp_path / "cfg" / "shell.json", defaults) == config


def test_shell_toml_sets_bar_height(tmp_path):
    path = tmp_path / "shell.toml"
    layout.write_shell_toml(path, 40)
    assert "[bar]\nsize-horizontal = 40\n" in path.read_text()


def test_set_position():
    config = {"bar": {"position": "top"}}
    layout.set_position(config, "bottom")
    assert config["bar"]["position"] == "bottom"


def test_set_position_creates_bar():
    config = {}
    layout.set_position(config, "top")
    assert config == {"bar": {"position": "top"}}


def test_apply_geometry(tmp_path, defaults):
    layout.apply_geometry(tmp_path / "shell.json", defaults, tmp_path / "shell.toml", Geometry("bottom", 52))
    saved = json.loads((tmp_path / "shell.json").read_text())
    assert saved["bar"]["position"] == "bottom"
    assert saved["disabledPlugins"] == ["omarchy.lock"]
    assert "size-horizontal = 52" in (tmp_path / "shell.toml").read_text()
