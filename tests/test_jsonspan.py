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


@pytest.mark.parametrize("bad", ['{"a": 1,}', "[1 2]", '{"a" 1}', "// c\n{}", '{"a": tru}', "", "{} x"])
def test_rejects_what_json_rejects(bad):
    with pytest.raises(JsonSpanError):
        parse(bad)
