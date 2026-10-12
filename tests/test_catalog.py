import io
import json
import urllib.error

import pytest

from conftest import catalog_entry
from oalc.catalog import Catalog, CatalogError, Entry, download


def test_load_parses_entries(catalog_file):
    cat = Catalog.load(catalog_file)
    assert len(cat) == 4
    e = cat.get("acme.weather")
    assert e.name == "Weather"
    assert e.version == "1.0.0"
    assert e.listing_commit == "a" * 40
    assert e.newer_commit is None
    assert e.verified is True
    assert e.tags == ("bar", "quickshell")


def test_newer_commit_needs_a_passed_check():
    base = catalog_entry(listingValidatedCommit="a" * 40, upstreamValidatedCommit="b" * 40)
    assert Entry.from_json(base).newer_commit == "b" * 40
    assert Entry.from_json({**base, "upstreamCheckStatus": "failed"}).newer_commit is None
    assert Entry.from_json({**base, "upstreamValidatedCommit": None}).newer_commit is None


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
    cat = download(dest, url="x", opener=lambda url, **kw: io.BytesIO(raw))
    assert len(cat) == 4
    assert json.loads(dest.read_text()) == catalog_data


def test_download_keeps_old_file_on_bad_payload(tmp_path):
    dest = tmp_path / "catalog.json"
    dest.write_text('{"plugins": []}')
    with pytest.raises(CatalogError):
        download(dest, url="x", opener=lambda url, **kw: io.BytesIO(b'{"oops": 1}'))
    assert dest.read_text() == '{"plugins": []}'


def test_download_network_failure_is_a_catalog_error(tmp_path):
    def offline(url, **kw):
        raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))

    with pytest.raises(CatalogError, match="cannot download the catalog"):
        download(tmp_path / "catalog.json", url="x", opener=offline)
    assert not (tmp_path / "catalog.json").exists()


def test_download_passes_a_timeout(tmp_path, catalog_data):
    seen = {}

    def opener(url, **kw):
        seen.update(kw)
        return io.BytesIO(json.dumps(catalog_data).encode())

    download(tmp_path / "catalog.json", url="x", opener=opener)
    assert seen.get("timeout")


def test_download_non_json_is_a_catalog_error(tmp_path):
    with pytest.raises(CatalogError, match="not valid JSON"):
        download(tmp_path / "catalog.json", url="x", opener=lambda url, **kw: io.BytesIO(b"<html>"))


def test_load_corrupt_file_is_a_catalog_error(tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text("{trunc")
    with pytest.raises(CatalogError, match="oalc catalog update"):
        Catalog.load(path)


def test_load_skips_entries_with_unsafe_ids(catalog_data):
    catalog_data["plugins"] += [
        catalog_entry(id="../../x"),
        catalog_entry(id="/tmp/x"),
        catalog_entry(id="a/b"),
    ]
    cat = Catalog.from_json(catalog_data)
    assert cat.get("../../x") is None
    assert cat.get("/tmp/x") is None
    assert cat.get("a/b") is None
    assert cat.get("acme.weather") is not None


def test_load_skips_malformed_entries(catalog_data):
    catalog_data["plugins"] += [
        {"name": "No id"},
        catalog_entry(id="bad.stars", stars="not-a-number"),
    ]
    cat = Catalog.from_json(catalog_data)
    assert cat.get("bad.stars") is None
    assert cat.get("acme.weather") is not None
    assert len(cat) == 4
