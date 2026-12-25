"""Codec for the data type payload (SPEC 5.1).

An XML tree of `DataType` elements and nothing else: the top one is the
editor's folder, its children are the types, theirs are the members. Every
fact is an attribute, and the model keeps all of them in file order, the ones
smcint has no use for included.

The payload is written the way the IDE's XML writer writes it: one element a
line, two spaces a level, CRLF, attribute values escaped as below. What comes
before the first `DataType` (a byte order mark or none, the declaration, the
root element and its version) differs between IDE versions and is taken from
the original.
"""
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from smcint.project.errors import CodecError

ELEMENT = "DataType"
LINE_END = "\r\n"
_INDENT = "  "
_ROOT_CLOSE = "</data>"
_HEAD = re.compile(r"\A﻿?<\?xml[^>]*\?>\r\n<data[^>]*(?<!/)>")
_ESCAPES = (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ('"', "&quot;"),
            ("\t", "&#x9;"), ("\r", "&#xD;"), ("\n", "&#xA;"))


@dataclass
class TypeNode:
    attributes: dict
    children: list = field(default_factory=list)

    def get(self, name, default=""):
        return self.attributes.get(name, default)


def decode(data):
    """The top nodes of the payload."""
    try:
        root = ET.fromstring(data.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise CodecError("the data types are not XML: %s" % exc) from exc
    return [_node(element) for element in root]


def encode(nodes, original):
    """The payload for these nodes, framed as the original was."""
    head = _HEAD.match(original.decode("utf-8"))
    if head is None:
        raise CodecError("the data type payload does not start the way the "
                         "IDE writes it")
    lines = [head.group(0)]
    for node in nodes:
        lines.extend(_lines(node, 1))
    lines.append(_ROOT_CLOSE)
    return LINE_END.join(lines).encode("utf-8")


def _node(element):
    if element.tag != ELEMENT:
        raise CodecError("the data types hold a %s element" % element.tag)
    return TypeNode(dict(element.attrib),
                    [_node(child) for child in element])


def _lines(node, depth):
    opening = _INDENT * depth + "<" + ELEMENT + "".join(
        ' %s="%s"' % (name, _escape(value))
        for name, value in node.attributes.items())
    if not node.children:
        return [opening + " />"]
    lines = [opening + ">"]
    for child in node.children:
        lines.extend(_lines(child, depth + 1))
    lines.append(_INDENT * depth + "</" + ELEMENT + ">")
    return lines


def _escape(value):
    for plain, escaped in _ESCAPES:
        value = value.replace(plain, escaped)
    return value
