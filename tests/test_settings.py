import pytest

from oalc.settings import Settings, SettingsError


def test_missing_file_gives_defaults(tmp_path):
    s = Settings.load(tmp_path / "oalc.toml")
    assert (s.waybar_height, s.frame_ms, s.terminal) == (None, 33, "")


def test_round_trip(tmp_path):
    path = tmp_path / "oalc.toml"
    Settings(waybar_height=40, frame_ms=50, terminal='ghostty --class="x"').save(path)
    assert Settings.load(path) == Settings(waybar_height=40, frame_ms=50, terminal='ghostty --class="x"')


def test_reads_hand_written_file(tmp_path):
    path = tmp_path / "oalc.toml"
    path.write_text('[waybar]\nheight = 32\n\n[terminal]\ncommand = "foot"\n')
    assert Settings.load(path) == Settings(waybar_height=32, frame_ms=33, terminal="foot")


def test_bad_toml_is_a_clean_error(tmp_path):
    path = tmp_path / "oalc.toml"
    path.write_text("[waybar\n")
    with pytest.raises(SettingsError, match="oalc.toml"):
        Settings.load(path)


def test_terminal_command_falls_back():
    assert Settings(terminal="foot").terminal_command({"TERMINAL": "kitty"}) == "foot"
    assert Settings().terminal_command({"TERMINAL": "kitty"}) == "kitty"
    assert Settings().terminal_command({}) == "xdg-terminal-exec"


def test_terminal_fallback():
    assert Settings().terminal_command(env={}, fallback="konsole") == "konsole"
    assert Settings().terminal_command(env={"TERMINAL": "foot"}, fallback="konsole") == "foot"
    assert Settings(terminal="ghostty").terminal_command(env={}, fallback="konsole") == "ghostty"
    assert Settings().terminal_command(env={}) == "xdg-terminal-exec"
