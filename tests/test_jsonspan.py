import json

import pytest

from oalc.jsonspan import JsonSpanError, parse


def test_values_match_the_json_module():
    text = '{"a": [1, -2.5e3, "x\\u00e9", true, false, null], "b": {"c": {}}, "d": []}'
    assert parse(text).value == json.loads(text)


def test_spans_point_into_the_source():
    text = '{\n  "mods": ["a", "b"]\n}'
    root = parse(text)
    mods = root.members["mods"]
    assert text[mods.start:mods.end] == '["a", "b"]'
    assert [text[i.start:i.end] for i in mods.items] == ['"a"', '"b"']
    assert text[root.key_starts["mods"]:].startswith('"mods"')
    assert (root.start, root.end) == (0, len(text))


def test_array_of_bars():
    text = '[\n  {"output": "DP-2", "modules-left": ["x"]},\n  {"output": "HDMI"}\n]\n'
    root = parse(text)
    assert [bar.value["output"] for bar in root.items] == ["DP-2", "HDMI"]


# Waybar reads its config with jsoncpp's defaults: comments and trailing commas are fine.
JSONC = """\ufeff// -*- mode: jsonc -*-
{
    // "layer": "top", // a commented-out key
    "height": 30, /* block
    comment */ "modules-right": [
        "network", // trailing comment
        // "battery",
        "clock",
    ],
    "url": "http://x//y /* not a comment */",
}
"""


def test_accepts_what_waybar_accepts():
    root = parse(JSONC)
    assert root.value == {"height": 30, "modules-right": ["network", "clock"], "url": "http://x//y /* not a comment */"}
    mods = root.members["modules-right"]
    assert [JSONC[i.start:i.end] for i in mods.items] == ['"network"', '"clock"']
    assert JSONC[root.key_starts["height"]:].startswith('"height"')


@pytest.mark.parametrize("bad", ["[1 2]", '{"a" 1}', '{"a": tru}', "", "{} x", "[1,,2]", "[,]", "{,}",
                                 "{'a': 1}", "/* open\n{}", "{} /", '{"a": 1 / 2}'])
def test_rejects_what_waybar_rejects(bad):
    with pytest.raises(JsonSpanError):
        parse(bad)
