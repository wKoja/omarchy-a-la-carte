import json

import pytest


def catalog_entry(**over):
    entry = {
        "id": "acme.weather",
        "name": "Weather",
        "description": "Forecast in the bar",
        "kind": "Bar widget",
        "status": "Available",
        "repo": "https://github.com/acme/weather",
        "version": "1.0.0",
        "listingValidatedCommit": "a" * 40,
        "upstreamValidatedCommit": "a" * 40,
        "upstreamCheckStatus": "passed",
        "verificationStatus": "verified",
        "installAvailable": True,
        "installNote": "",
        "tags": ["bar", "quickshell"],
        "stars": 5,
        "sourceType": "community",
    }
    entry.update(over)
    return entry


@pytest.fixture
def catalog_data():
    return {
        "generatedAt": "2026-09-18T00:00:00Z",
        "plugins": [
            catalog_entry(),
            catalog_entry(id="bob.clock", name="Clock", description="Big clock", stars=50),
            catalog_entry(id="bob.overview", name="Overview", kind="Overlay", tags=["hyprland"], stars=9),
            catalog_entry(id="omarchy.clock", name="Clock", sourceType="builtin", stars=0),
        ],
    }


@pytest.fixture
def catalog_file(tmp_path, catalog_data):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(catalog_data))
    return path
