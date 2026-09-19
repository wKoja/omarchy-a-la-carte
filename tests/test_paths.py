from pathlib import Path

from oalc.paths import Paths


def test_defaults_under_home():
    p = Paths.from_env({"HOME": "/home/u"})
    assert p.config == Path("/home/u/.config/oalc")
    assert p.state == Path("/home/u/.local/state/oalc")
    assert p.cache == Path("/home/u/.cache/oalc")
    assert p.data == Path("/home/u/.local/share/oalc")


def test_xdg_overrides():
    p = Paths.from_env({"HOME": "/home/u", "XDG_CONFIG_HOME": "/cfg", "XDG_CACHE_HOME": "/c"})
    assert p.config == Path("/cfg/oalc")
    assert p.cache == Path("/c/oalc")


def test_derived_paths():
    p = Paths.from_env({"HOME": "/home/u"})
    assert p.catalog_file == Path("/home/u/.cache/oalc/catalog.json")
    assert p.sources_dir == Path("/home/u/.cache/oalc/sources")
    assert p.staged_dir == Path("/home/u/.local/share/oalc/staged")
    assert p.plugins_dir == Path("/home/u/.config/oalc/plugins")
