"""Parse JSON while keeping each value's position in the text, so oalc can edit
a user's hand-formatted file with small splices instead of re-serializing it.

It reads what Waybar reads (jsoncpp's defaults): `//` and `/* */` comments, trailing
commas in arrays and objects, and a leading byte-order mark. Comments sit between
values, so splices next to a value leave them alone."""

import json
import re
from dataclasses import dataclass, field

NUMBER_RE = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?")
WHITESPACE = " \t\r\n"
LITERALS = (("true", True), ("false", False), ("null", None))


class JsonSpanError(ValueError):
    pass


@dataclass
class Span:
    start: int
    end: int
    value: object
    members: dict[str, "Span"] = field(default_factory=dict)  # objects: key -> value span
    key_starts: dict[str, int] = field(default_factory=dict)  # objects: key -> offset of its quote
    items: list["Span"] = field(default_factory=list)  # arrays


def parse(text: str) -> Span:
    parser = _Parser(text)
    if text.startswith("\ufeff"):
        parser.pos = 1
    span = parser.value()
    parser.skip_ws()
    if parser.pos != len(text):
        raise JsonSpanError(f"unexpected data at offset {parser.pos}")
    return span


class _Parser:
    def __init__(self, text: str):
        self.text = text
        self.pos = 0

    def skip_ws(self) -> None:
        """Skip whitespace and comments."""
        text = self.text
        while self.pos < len(text):
            if text[self.pos] in WHITESPACE:
                self.pos += 1
            elif text.startswith("//", self.pos):
                end = text.find("\n", self.pos)
                self.pos = len(text) if end < 0 else end + 1
            elif text.startswith("/*", self.pos):
                end = text.find("*/", self.pos + 2)
                if end < 0:
                    raise JsonSpanError(f"unterminated comment at offset {self.pos}")
                self.pos = end + 2
            else:
                return

    def expect(self, char: str) -> None:
        self.skip_ws()
        if not self.text.startswith(char, self.pos):
            raise JsonSpanError(f"expected {char!r} at offset {self.pos}")
        self.pos += 1

    def value(self) -> Span:
        self.skip_ws()
        if self.pos >= len(self.text):
            raise JsonSpanError("unexpected end of input")
        char = self.text[self.pos]
        if char == "{":
            return self.object()
        if char == "[":
            return self.array()
        if char == '"':
            return self.string()
        for word, literal in LITERALS:
            if self.text.startswith(word, self.pos):
                start = self.pos
                self.pos += len(word)
                return Span(start, self.pos, literal)
        match = NUMBER_RE.match(self.text, self.pos)
        if not match:
            raise JsonSpanError(f"unexpected {char!r} at offset {self.pos}")
        self.pos = match.end()
        return Span(match.start(), match.end(), json.loads(match.group()))

    def string(self) -> Span:
        start = self.pos
        try:
            value, self.pos = json.decoder.scanstring(self.text, start + 1)
        except json.JSONDecodeError as exc:
            raise JsonSpanError(str(exc)) from exc
        return Span(start, self.pos, value)

    def object(self) -> Span:
        span = Span(self.pos, self.pos, {})
        self.pos += 1
        self.skip_ws()
        if self.text.startswith("}", self.pos):
            self.pos += 1
            span.end = self.pos
            return span
        while True:
            self.skip_ws()
            if not self.text.startswith('"', self.pos):
                raise JsonSpanError(f"expected a key at offset {self.pos}")
            key = self.string()
            self.expect(":")
            member = self.value()
            span.members[key.value] = member
            span.key_starts[key.value] = key.start
            span.value[key.value] = member.value
            self.skip_ws()
            if self.text.startswith(",", self.pos):
                self.pos += 1
                self.skip_ws()
                if not self.text.startswith("}", self.pos):  # a trailing comma ends the object
                    continue
            self.expect("}")
            span.end = self.pos
            return span

    def array(self) -> Span:
        span = Span(self.pos, self.pos, [])
        self.pos += 1
        self.skip_ws()
        if self.text.startswith("]", self.pos):
            self.pos += 1
            span.end = self.pos
            return span
        while True:
            item = self.value()
            span.items.append(item)
            span.value.append(item.value)
            self.skip_ws()
            if self.text.startswith(",", self.pos):
                self.pos += 1
                self.skip_ws()
                if not self.text.startswith("]", self.pos):  # a trailing comma ends the array
                    continue
            self.expect("]")
            span.end = self.pos
            return span
