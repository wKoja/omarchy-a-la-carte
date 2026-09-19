import pytest

from oalc.cli import main
from oalc.paths import Paths


@pytest.fixture
def paths(tmp_path, catalog_file):
    p = Paths.from_env({"HOME": str(tmp_path / "home")})
    p.cache.mkdir(parents=True)
    p.catalog_file.write_text(catalog_file.read_text())
    return p


def test_search_prints_hits(paths, capsys):
    assert main(["search", "clock"], paths=paths) == 0
    out = capsys.readouterr().out
    assert "bob.clock" in out
    assert "omarchy.clock" not in out


def test_search_no_hits_exits_1(paths):
    assert main(["search", "zzz"], paths=paths) == 1


def test_info(paths, capsys):
    assert main(["info", "acme.weather"], paths=paths) == 0
    assert "https://github.com/acme/weather" in capsys.readouterr().out


def test_unknown_id_is_a_clean_error(paths, capsys):
    assert main(["info", "nope"], paths=paths) == 1
    assert "unknown plugin id 'nope'" in capsys.readouterr().err


def test_missing_catalog_is_a_clean_error(tmp_path, capsys):
    p = Paths.from_env({"HOME": str(tmp_path)})
    assert main(["search", "x"], paths=p) == 1
    assert "oalc catalog update" in capsys.readouterr().err
