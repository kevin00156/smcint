"""Codec for the text of the inline Structured Text boxes of a ladder body
in its JSON form (SPEC 5.1, 9.1 F60, F107).

A box holds its text in its own cell, under `TXT`, and nowhere else the
IDE reads it from: the entity it names beside the body holds no payload
of its text (SPEC 9.1 F107). So a box's text is changed by changing that
one string value, and nothing else of the body: not the line's other
keys, not their order, not the byte order mark, not the other lines. The
value is spliced in where it stood, as `body.splice` does for a body of
Structured Text.

The IDE's serialiser writes a string as follows, read off every box of
the projects seen (SPEC 9.1 F107): a tab, a carriage return and a line
feed as `\\u0009`, `\\u000d` and `\\u000a`, with small hex digits; a
solidus as `\\/`; a backslash as `\\\\`; every other character as itself,
in UTF-8. A quote is written `\\"`, as JSON has it; no box seen held one.
A text with a character the IDE was not seen to write (another control
character, one outside the Basic Multilingual Plane, a line end other
than those) is refused rather than written in a way nobody has seen the
IDE read.
"""
import json
import re

from smcint.project.errors import CodecError

_INLINE = "IST"
# A string value under `TXT`. A quote inside a JSON string is always
# escaped, so this cannot start inside another string.
_VALUE = re.compile(rb'"TXT":"((?:[^"\\]|\\.)*)"')
# A control character and the three a reader of lines takes for a line
# end: a box's text with one would not read back as one rung a line.
_BREAKS = "\x7f\x85\u2028\u2029"
_ESCAPES = {"\\": "\\\\", '"': '\\"', "/": "\\/", "\t": "\\u0009",
            "\r": "\\u000d", "\n": "\\u000a"}


def texts(data):
    """The text of every inline box of a body, rung by rung: a list of
    lists, a box's text in the order its rung lists its cells."""
    return [[text for _span, text in _boxes(line)]
            for line in rows(data)]


def splice(data, changed):
    """The body with the texts of some boxes replaced and nothing else
    touched. `changed` is `{(rung, box): text}`, both numbered from 0 as
    `texts` lists them."""
    lines = rows(data)
    wanted = dict(changed)
    out = []
    for number, line in enumerate(lines):
        pieces, at = [], 0
        for box, ((start, end), _old) in enumerate(_boxes(line)):
            if (number, box) not in wanted:
                continue
            pieces.extend([line[at:start], encode(wanted.pop((number, box)))])
            at = end
        out.append(b"".join(pieces) + line[at:])
    if wanted:
        raise CodecError("the body has no inline box %s"
                         % ", ".join("%d of rung %d" % (box, rung)
                                     for rung, box in sorted(wanted)))
    return _joined(data, out)


def encode(text):
    """A box's text as the IDE writes it inside the quotes."""
    for character in text:
        if character in _ESCAPES:
            continue
        if ord(character) < 0x20 or character in _BREAKS \
                or ord(character) > 0xFFFF:
            raise CodecError(
                "an inline box cannot be given the character U+%04X: the "
                "IDE has not been seen to write it" % ord(character))
    return "".join(_ESCAPES.get(character, character)
                   for character in text).encode("utf-8")


def _boxes(line):
    """The spans of the `TXT` values of a line's inline boxes, inside the
    quotes, and their text. A line whose values cannot be told apart for
    certain is refused."""
    try:
        row = json.loads(line.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CodecError("a rung of the ladder body is not a JSON object: %s"
                         % exc) from exc
    cells = row.get("CLs", []) if isinstance(row, dict) else []
    held = [cell["TXT"] for cell in cells if isinstance(cell, dict)
            and cell.get("__type") == _INLINE and "TXT" in cell]
    found = [(match.span(1), json.loads(b'"' + match.group(1) + b'"'))
             for match in _VALUE.finditer(line)]
    if [text for _span, text in found] != held:
        raise CodecError("the texts of a rung's inline boxes are not where "
                         "they were looked for")
    return found


def rows(data):
    """The body's rungs, a line each, as the bytes they are, with the byte
    order mark the first carries."""
    return [line for line in data.split(b"\n") if line.strip()]


def _joined(data, lines):
    """The rungs put back between the same separators they came from."""
    parts = data.split(b"\n")
    filled = iter(lines)
    return b"\n".join(next(filled) if part.strip() else part
                      for part in parts)
