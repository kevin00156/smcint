"""The little XML writing the file needs, done by hand.

The same elements give the same bytes on every run and every Python:
attributes in the order they were given, two spaces a level, LF line ends,
UTF-8 with no byte order mark. That is the layout of the one file the IDE has
been seen to import (tests/fixtures/demo/demo-source.xml).

A line end inside text is written as LF and never as a character reference.
A parser reads CRLF and LF alike, and the IDE stores the body it reads with
its own line ends.
"""
import re
from dataclasses import dataclass

from smcint.iecxml.errors import NoForm

DECLARATION = '<?xml version="1.0"?>'
EOL = "\n"
INDENT = "  "

_TEXT = (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"))
# A parser turns a literal tab or line end inside an attribute into a space.
_ATTRIBUTE = _TEXT + (('"', "&quot;"), ("\t", "&#x9;"), ("\n", "&#xA;"))
_NOT_XML = re.compile("[^\t\n\x20-퟿-�\U00010000-\U0010ffff]")


@dataclass(frozen=True)
class Element:
    """One element: text or children, never both.

    `attributes` is `(name, value)` pairs in the order they are written.
    """

    tag: str
    attributes: tuple = ()
    children: tuple = ()
    text: str | None = None


def render(root):
    """The bytes of a file whose one top element is this."""
    return (DECLARATION + EOL + EOL.join(_lines(root, 0))
            + EOL).encode("utf-8")


def _lines(node, depth):
    pad = INDENT * depth
    opening = pad + "<" + node.tag + "".join(
        ' %s="%s"' % (name, _escape(value, _ATTRIBUTE))
        for name, value in node.attributes)
    if node.text is not None:
        return ["%s>%s</%s>" % (opening, _escape(node.text, _TEXT), node.tag)]
    if not node.children:
        return [opening + " />"]
    lines = [opening + ">"]
    for child in node.children:
        lines.extend(_lines(child, depth + 1))
    lines.append("%s</%s>" % (pad, node.tag))
    return lines


def _escape(value, escapes):
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    bad = _NOT_XML.search(value)
    if bad is not None:
        raise NoForm("the character U+%04X cannot be written in XML"
                     % ord(bad.group()))
    for plain, escaped in escapes:
        value = value.replace(plain, escaped)
    return value
