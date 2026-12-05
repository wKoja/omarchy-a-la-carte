import pytest

from oalc.desktop import DESKTOPS, LABELS, DesktopError, Geometry, detect, remember, remembered
from oalc.paths import Paths


def test_names_and_labels():
    assert DESKTOPS == ("hyprland", "plasma")
    assert LABELS == {"hyprland": "Hyprland", "plasma": "KDE Plasma"}


def test_override_wins():
    assert detect({"OALC_DESKTOP": "plasma", "HYPRLAND_INSTANCE_SIGNATURE": "x"}) == "plasma"


def test_bad_override_is_an_error():
    with pytest.raises(DesktopError, match="OALC_DESKTOP"):
        detect({"OALC_DESKTOP": "gnome"})


def test_hyprland():
    assert detect({"HYPRLAND_INSTANCE_SIGNATURE": "abc", "XDG_CURRENT_DESKTOP": "Hyprland"}) == "hyprland"


@pytest.mark.parametrize("env", [
    {"XDG_CURRENT_DESKTOP": "KDE", "WAYLAND_DISPLAY": "wayland-1"},
    {"XDG_CURRENT_DESKTOP": "KDE", "XDG_SESSION_TYPE": "wayland"},
    {"XDG_CURRENT_DESKTOP": "foo:KDE", "WAYLAND_DISPLAY": "wayland-0"},
])
def test_plasma_wayland(env):
    assert detect(env) == "plasma"


def test_plasma_x11_is_unsupported():
    with pytest.raises(DesktopError, match="Wayland"):
        detect({"XDG_CURRENT_DESKTOP": "KDE", "XDG_SESSION_TYPE": "x11"})


def test_unknown_names_what_it_saw():
    with pytest.raises(DesktopError, match="this session is GNOME"):
        detect({"XDG_CURRENT_DESKTOP": "GNOME", "WAYLAND_DISPLAY": "wayland-0"})


def test_nothing_set_is_unknown():
    with pytest.raises(DesktopError, match="this session is unknown"):
        detect({})


def test_remember_roundtrip(tmp_path):
    paths = Paths.from_env({"HOME": str(tmp_path)})
    assert remembered(paths) is None
    remember(paths, "plasma")
    assert remembered(paths) == "plasma"
    paths.desktop_file.write_text("bogus\n")
    assert remembered(paths) is None


def test_geometry_is_a_value():
    assert Geometry("bottom", 52) == Geometry("bottom", 52)
