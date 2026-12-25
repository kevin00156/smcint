"""The index, edited as the text it is (SPEC D4).

The IDE writes the index one element a line: an entity is its opening line,
a line for its access list, its children between two lines or one line that
says it has none, and its closing line, each level four spaces further in.
An edit finds an entity's lines by its id and changes those lines only, so
that everything nobody asked to change keeps the bytes it had. Reading the
index into a tree and writing the tree out again would keep its meaning and
nothing else.

Every function takes the index as text and gives the text back. An index
that is not laid out this way is refused, never guessed at.
"""
import re
from dataclasses import dataclass

from smcint.project.errors import IndexFormatError
from smcint.project.pairs import placed

LINE_END = "\r\n"
MOMENT = "%m/%d/%Y %H:%M:%S"

_HALF = "  "
_ATTRIBUTE = re.compile(r'([\w:.-]+)="([^"]*)"')
_OPENING = re.compile(r'( *)<Entity( [\w:.-]+="[^"]*")*>')
_NO_CHILDREN = "<ChildEntities />"
_CHILDREN = "<ChildEntities>"
_END_CHILDREN = "</ChildEntities>"
_ACCESS = "<AccessInfos />"
_END = "</Entity>"
_ESCAPES = (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ('"', "&quot;"),
            ("\t", "&#x9;"), ("\r", "&#xD;"), ("\n", "&#xA;"))

# Where the IDE writes each attribute of an entity.
_ORDER = ("type", "subtype", "id", "name", "version", "dateCreated",
          "dateLastModified", "comment", "namespace", "usingNamespaces",
          "author", "trackingId", "DN")


@dataclass(frozen=True)
class Node:
    """An entity that is not in the index yet. `attributes` are
    `(name, value)` in the order they are written."""

    attributes: tuple
    children: tuple = ()


def removed(text, identity):
    """The index without this entity and everything under it."""
    lines = text.split(LINE_END)
    first, last = _block(lines, identity)
    del lines[first:last + 1]
    if lines[first - 1].strip() == _CHILDREN \
            and lines[first].strip() == _END_CHILDREN:
        indent = _indent(lines[first])
        lines[first - 1:first + 1] = [indent + _NO_CHILDREN]
    return LINE_END.join(lines)


def appended(text, parent, node):
    """The index with `node` as the last child of the entity `parent`."""
    lines = text.split(LINE_END)
    first, last = _block(lines, parent)
    inner = _indent(lines[first]) + _HALF
    if lines[last - 1] == inner + _NO_CHILDREN:
        lines[last - 1:last] = [inner + _CHILDREN, inner + _END_CHILDREN]
        last += 1
    if lines[last - 1] != inner + _END_CHILDREN:
        raise IndexFormatError("the entity %s does not end the way the IDE "
                               "writes one" % parent)
    lines[last - 1:last - 1] = _rendered(node, inner + _HALF)
    return LINE_END.join(lines)


def with_attributes(text, identity, changes):
    """The index with these attributes of one entity set, or taken away
    where `changes` gives None."""
    lines = text.split(LINE_END)
    first, _last = _block(lines, identity)
    attributes = _ATTRIBUTE.findall(lines[first])
    for name, value in changes.items():
        attributes = placed(attributes, name,
                            None if value is None else escape(value), _ORDER)
    lines[first] = _indent(lines[first]) + _opening(attributes)
    return LINE_END.join(lines)


def escape(value):
    """An attribute's value as the IDE's XML writer writes it."""
    for plain, escaped in _ESCAPES:
        value = value.replace(plain, escaped)
    return value


def _block(lines, identity):
    """The numbers of the first and the last line of one entity."""
    wanted = ' id="%s"' % identity
    hits = [number for number, line in enumerate(lines)
            if wanted in line and _OPENING.fullmatch(line)]
    if len(hits) != 1:
        raise IndexFormatError("the index holds %d entities with the id %s "
                               "on a line of their own" % (len(hits),
                                                           identity))
    closing = _indent(lines[hits[0]]) + _END
    for number in range(hits[0] + 1, len(lines)):
        if lines[number] == closing:
            return hits[0], number
    raise IndexFormatError("the entity %s is not closed" % identity)


def _indent(line):
    return line[:len(line) - len(line.lstrip(" "))]


def _opening(attributes):
    return "<Entity" + "".join(' %s="%s"' % pair
                               for pair in attributes) + ">"


def _rendered(node, indent):
    opening = _opening([(name, escape(value))
                        for name, value in node.attributes])
    inner = indent + _HALF
    if not node.children:
        return [indent + opening, inner + _ACCESS, inner + _NO_CHILDREN,
                indent + _END]
    lines = [indent + opening, inner + _ACCESS, inner + _CHILDREN]
    for child in node.children:
        lines.extend(_rendered(child, inner + _HALF))
    return lines + [inner + _END_CHILDREN, indent + _END]
