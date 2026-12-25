"""Codec for a variable table (SPEC 5.1).

The line format is a header, then one line per group (`+`) and per variable
(`++`), each a run of TAB-separated `key=value` cells. A variable line says
only what is not the default, so the keys on it vary from line to line.

The model is those lines and nothing derived from them: every line, whatever
it starts with, is a mark and its cells in file order. That is what lets a key
smcint has never seen, and a line it has no name for, go through an edit
untouched (SPEC D4).

Library projects hold the same table as XML. It is read into the same model
and not written (SPEC 9.2 B7).
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from smcint.project.errors import CodecError

MAGIC = b"[SLWD"
LINE_END = "\r\n"
GROUP = "+"
VARIABLE = "++"

# A variable line's keys.
TYPE = "D"
NAME = "N"
SECTION = "G"
ADDRESS = "AT"
INITIAL = "IV"
COMMENT = "Com"
RETAIN = "R"
CONSTANT = "Const"
PUBLISH = "NTP"
EDGE = "E"
SET = "1"

# What the XML form calls each key, and the value it writes where the line
# format writes nothing.
_XML_KEYS = (
    ("DataTypeName", TYPE, None), ("Name", NAME, None),
    ("Address", ADDRESS, ""), ("InitialValue", INITIAL, ""),
    ("Retained", RETAIN, "false"),
    ("NetworkPublication", PUBLISH, "NoPublication"),
    ("Id", "ID", ""), ("Order", "Ord", ""), ("IsReadOnly", "RO", "false"),
    ("IsConstant", CONSTANT, "false"), ("Group", SECTION, None),
    ("Comment", COMMENT, ""), ("Edge", EDGE, "NoEdge"),
    ("IsAddedInOnlineEdit", "AOE", "false"),
)
_XML_GROUP_KEYS = (("Name", "GN"), ("Attribute", "GA"), ("ViewType", "GVT"))


@dataclass(frozen=True)
class Line:
    """One line: what it starts with, and its cells.

    A cell is `(key, value)`; the value is None for a cell with no `=`.
    """

    mark: str
    cells: tuple

    def get(self, key, default=None):
        for name, value in self.cells:
            if name == key:
                return value
        return default


@dataclass(frozen=True)
class VariableTable:
    lines: tuple

    def variables(self):
        return [line for line in self.lines if line.mark == VARIABLE]


def is_line_format(data):
    return data.startswith(MAGIC)


def decode(data):
    """The table, from either form."""
    if is_line_format(data):
        return _decode_lines(data)
    return _decode_xml(data)


def encode(table, original):
    """The payload for this table.

    Nothing is taken from the original but its form: the model holds every
    line, so a table nobody changed comes back as the bytes it was read from
    (SPEC D4) without being told to.
    """
    if not is_line_format(original):
        raise CodecError("the XML form of a variable table is not written")
    return LINE_END.join(_render_line(line)
                         for line in table.lines).encode("utf-8")


def _decode_lines(data):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CodecError("the variable table is not UTF-8: %s" % exc) from exc
    return VariableTable(tuple(_parse_line(line)
                               for line in text.split(LINE_END)))


def _parse_line(line):
    mark = next(mark for mark in (VARIABLE, GROUP, "")
                if line.startswith(mark))
    return Line(mark, tuple(_parse_cell(cell)
                            for cell in line[len(mark):].split("\t")))


def _parse_cell(cell):
    key, equals, value = cell.partition("=")
    return (key, value if equals else None)


def _render_line(line):
    return line.mark + "\t".join(
        key if value is None else key + "=" + value
        for key, value in line.cells)


def _decode_xml(data):
    try:
        root = ET.fromstring(data.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise CodecError("the variable table is neither the line format nor "
                         "XML: %s" % exc) from exc
    lines = []
    for group in root.iter("VariableGroup"):
        lines.append(Line(GROUP, _mapped(group.attrib, _XML_GROUP_KEYS)))
        lines.extend(_xml_variable(node) for node in group.iter("Variable"))
    return VariableTable(tuple(lines))


def _mapped(attributes, names):
    return tuple((key, attributes[name]) for name, key in names
                 if attributes.get(name))


def _xml_variable(node):
    """One XML variable as the line format would say it.

    A flag the XML spells `true` is the line format's `1`. An attribute this
    table has no key for is kept under its own name, so that nothing the XML
    said is dropped on the way into the model.
    """
    known = {name for name, _key, _default in _XML_KEYS}
    cells = [(key, SET if node.get(name) == "true" else node.get(name))
             for name, key, default in _XML_KEYS
             if node.get(name) is not None and node.get(name) != default]
    cells.extend((name, value) for name, value in node.attrib.items()
                 if name not in known)
    return Line(VARIABLE, tuple(cells))
