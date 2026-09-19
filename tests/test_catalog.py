import io
import json

import pytest

from oalc.catalog import Catalog, CatalogError, download


def test_load_parses_entries(catalog_file):
    cat = Catalog.load(catalog_file)
    assert len(cat) == 4
    e = cat.get("acme.weather")
    assert e.name == "Weather"
    assert e.commit == "a" * 40
    assert e.verified is True
    assert e.tags == ("bar", "quickshell")


def test_load_missing_file_raises(tmp_path):
    with pytest.raises(CatalogError, match="oalc catalog update"):
        Catalog.load(tmp_path / "nope.json")


def test_from_json_rejects_bad_shape():
    with pytest.raises(CatalogError):
        Catalog.from_json({"items": []})


def test_search_matches_text_and_sorts_by_stars(catalog_file):
    cat = Catalog.load(catalog_file)
    assert [e.id for e in cat.search("clock")] == ["bob.clock"]
    assert [e.id for e in cat.search("")] == ["bob.clock", "bob.overview", "acme.weather"]


def test_search_excludes_builtins(catalog_file):
    ids = [e.id for e in Catalog.load(catalog_file).search("clock")]
    assert "omarchy.clock" not in ids


def test_search_by_tag_and_kind(catalog_file):
    cat = Catalog.load(catalog_file)
    assert [e.id for e in cat.search("hyprland")] == ["bob.overview"]
    assert [e.id for e in cat.search("", kind="overlay")] == ["bob.overview"]


def test_download_writes_file(tmp_path, catalog_data):
    raw = json.dumps(catalog_data).encode()
    dest = tmp_path / "cache" / "catalog.json"
    cat = download(dest, url="x", opener=lambda url: io.BytesIO(raw))
    assert len(cat) == 4
    assert json.loads(dest.read_text()) == catalog_data


def test_download_keeps_old_file_on_bad_payload(tmp_path):
    dest = tmp_path / "catalog.json"
    dest.write_text('{"plugins": []}')
    with pytest.raises(CatalogError):
        download(dest, url="x", opener=lambda url: io.BytesIO(b'{"oops": 1}'))
    assert dest.read_text() == '{"plugins": []}'
