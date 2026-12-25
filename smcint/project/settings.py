"""Readers for the settings payloads that are XML (SPEC 5.1): a task, the
referenced libraries, an axis; and a writer for an axis.

Each is read into a tree of `Node`s, a name and a value or a name and
children, under the names the payload itself uses and with the values as
they are written there: nobody can tell a wrong unit conversion from a right
one by reading a renamed parameter or a reformatted number.

What a reader finds in another shape than it expects becomes a node with a
`problem` and no value, so that it is still there to be shown and named
(SPEC D7). A payload that is not XML at all raises `CodecError`.
"""
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from smcint.project.errors import CodecError

# A task lists its programs in an order of its own; the order they run in
# is this attribute's.
_PROGRAMS = "Programs"
_SEQUENCE = "SequenceNumber"

# Where a referenced library is described, and what of that is the answer
# to "which library, in which version". The rest is who built it, when and
# from which path on that machine, and lists of its parts.
_LIBRARY = "ReferredLibraries/ReferredLibrary/data/LibraryModel"
LIBRARY_NAME = "Name"
_LIBRARY_FACTS = ("NameSpace", "Version", "Revision")

# An axis parameter is an element holding these: its present value, the one
# it has when nobody gave it any, and the words it may be, if it is a choice.
_VALUE = "CurrentValue"
_DEFAULT = "DefaultValue"
_OPTIONS = "Options"
_NUMBER = re.compile(r"[+-]?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?")
_TRUTH = ("True", "False")


@dataclass(frozen=True)
class Node:
    name: str
    value: str | None = None
    children: tuple = ()
    problem: str | None = None
    # Of an axis parameter: its default value and the words it may be.
    default: str = field(default="", compare=False)
    options: tuple = field(default=(), compare=False)


def task(data):
    """Everything a task's payload says, programs in the order they run."""
    return tuple(_whole(element) for element in _root(data))


def libraries(data):
    """The libraries a project references: a node each, named after it."""
    found = [model for holder in _root(data).iter("ReferredLibrariesModel")
             for model in holder.findall(_LIBRARY)]
    return tuple(_library(model) for model in found)


def axis(data):
    """An axis's parameters with their present values, group by group."""
    return tuple(Node(_local(group.tag), children=tuple(
        _parameter(element) for element in group)) for group in _root(data))


def _root(data):
    try:
        return ET.fromstring(data.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise CodecError("the payload is not XML: %s" % exc) from exc


def _local(tag):
    return tag.rpartition("}")[2]


def _whole(element):
    """An element with nothing left out: attributes, then children."""
    held = list(element)
    if _local(element.tag) == _PROGRAMS:
        held.sort(key=_sequence)
    children = [Node(_local(name), value)
                for name, value in element.attrib.items()]
    children.extend(_whole(child) for child in held)
    return Node(_local(element.tag), (element.text or "").strip() or None,
                tuple(children))


def _sequence(element):
    """Where a program stands in its task; one that does not say goes
    last, in the order the payload has it."""
    number = element.get(_SEQUENCE, "")
    return (0, int(number)) if number.isdecimal() else (1, 0)


def _library(model):
    facts = tuple(Node(name, model.findtext(name) or "")
                  for name in _LIBRARY_FACTS if model.find(name) is not None)
    return Node(model.findtext(LIBRARY_NAME) or "", children=facts)


def _parameter(element):
    value = element.find(_VALUE)
    if value is None or len(value):
        return Node(_local(element.tag),
                    problem="it holds no %s to read" % _VALUE)
    return Node(_local(element.tag), value.text or "",
                default=element.findtext(_DEFAULT) or "",
                options=tuple(option.text or "" for option in
                              element.findall("%s/*" % _OPTIONS)))


def misfit(parameter, value):
    """Why `value` is none this axis parameter can have, or None.

    The IDE's build says nothing of a wrong one (SPEC 9.1 F13), so it is
    held to what the payload says of the parameter: one of its options
    where it has any, else a number where it holds a number, and True or
    False where it holds one of those. What its default is it can be.
    """
    if value == parameter.default:
        return None
    if parameter.options:
        return None if value in parameter.options else (
            "is one of %s" % ", ".join(parameter.options))
    known = parameter.value or parameter.default
    if _NUMBER.fullmatch(known):
        return None if _NUMBER.fullmatch(value) else "is a number"
    if known in _TRUTH:
        return None if value in _TRUTH else "is True or False"
    return None


# A tag of the payload: closing, name, and whether it closes itself.
_TAG = re.compile(r"<(/?)([\w.:-]+)[^>]*?(/?)>")
# Below the root: a group, a parameter, the parameter's present value.
_PARAMETER_DEPTH, _VALUE_DEPTH = 2, 3
_BOM = b"\xef\xbb\xbf"


def axis_written(data, groups):
    """The axis payload `data` with each parameter's present value set to
    the one `groups` gives, as `axis` reads them; every other byte as it
    was. A parameter given no value keeps the one it has."""
    text = data.decode("utf-8-sig")
    wanted = [parameter.value for group in groups
              for parameter in group.children]
    spans = _value_spans(text)
    if len(spans) != len(wanted):
        raise CodecError("the axis holds %d parameters and %d were given"
                         % (len(spans), len(wanted)))
    pieces, at = [], 0
    for span, value in zip(spans, wanted):
        if value is None or span is None:
            continue
        start, end, closed = span
        pieces.append(text[at:start])
        pieces.append(_value_element(value, closed))
        at = end
    pieces.append(text[at:])
    written = "".join(pieces).encode("utf-8")
    return _BOM + written if data.startswith(_BOM) else written


def _value_spans(text):
    """For each parameter in order, where its present value element
    stands (start, end, written as one closed tag), or None."""
    spans, depth, opened = [], -1, None
    for match in _TAG.finditer(text):
        closing, name, closed = match.groups()
        if closing:
            if depth == _VALUE_DEPTH and opened is not None:
                spans[-1] = (opened, match.end(), False)
                opened = None
            depth -= 1
            continue
        depth += 1
        if depth == _PARAMETER_DEPTH:
            spans.append(None)
        elif depth == _VALUE_DEPTH and name == _VALUE and spans[-1] is None:
            if closed:
                spans[-1] = (match.start(), match.end(), True)
            else:
                opened = match.start()
        if closed:
            depth -= 1
    return spans


def _value_element(value, closed):
    if closed and value == "":
        return "<%s />" % _VALUE
    return "<%s>%s</%s>" % (_VALUE, escape(value), _VALUE)
