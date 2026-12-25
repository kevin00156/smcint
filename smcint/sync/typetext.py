"""`Data Types.st`, written and read (SPEC 4.4).

One `TYPE` … `END_TYPE` block per type, in the order the project lists them.
A structure and a union hold members declared like variables; an enumeration
holds its names between parentheses, with the type they are stored as after
the closing one. A type in a namespace has the namespace pragma above it.
"""
import re

from smcint.sync import content, lines
from smcint.sync.lines import EOL, INDENT

NAMESPACE = "namespace"
END_TYPE = "END_TYPE"
OPEN_ENUM = "("
CLOSERS = {content.STRUCT: "END_STRUCT", content.UNION: "END_UNION"}

_TYPE = re.compile(r"\s*TYPE\s+([^\s:]+)\s*:(.*)$")
_NAME = re.compile(r"\s*([^\s:,/]+)\s*(?::=([^,/]*))?,?(.*)$")
_CLOSE_ENUM = re.compile(r"\s*\)\s*([^;]*?)\s*;\s*$")


def render_types(types):
    return EOL.join(EOL.join(_block(type_)) + EOL for type_ in types.types)


def parse_types(text):
    reader = lines.Reader(text)
    found = []
    while (type_ := _read_type(reader)) is not None:
        found.append(type_)
    return content.Types(tuple(found))


def _block(type_):
    out = [lines.pragma(NAMESPACE, type_.namespace)] * bool(type_.namespace)
    out.append("TYPE %s :" % type_.name + _comment(type_.comment))
    out.extend(_enum(type_) if type_.kind == content.ENUM
               else _members(type_))
    out.append(END_TYPE)
    return out


def _comment(text):
    return "" if text is None else " %s %s" % (lines.COMMENT, text)


def _members(type_):
    out = [type_.kind]
    out.extend(INDENT + lines.declaration(
        member.name, member.type, initial=member.initial,
        comment=member.comment) for member in type_.members)
    out.append(CLOSERS[type_.kind])
    return out


def _enum(type_):
    out = [OPEN_ENUM]
    last = len(type_.members) - 1
    for position, member in enumerate(type_.members):
        out.append(INDENT + member.name
                   + ("" if member.value is None else " := " + member.value)
                   + "," * (position < last) + _comment(member.comment))
    out.append(")" + ("" if type_.base is None else " " + type_.base) + ";")
    return out


def _read_type(reader):
    pragmas = lines.read_pragmas(reader, {NAMESPACE})
    line = reader.next()
    if line is None:
        if pragmas:
            raise reader.fail("a pragma stands above a type, and none "
                              "follows this one")
        return None
    match = _TYPE.match(line)
    if match is None:
        raise reader.fail("expected 'TYPE Name :', found: %s" % line.strip())
    comment = lines.read_comment(match.group(2), reader)
    kind, base, members = _read_shape(reader)
    if (reader.next() or "").strip() != END_TYPE:
        raise reader.fail("the type is not closed by %s" % END_TYPE)
    return content.Type(
        name=match.group(1), kind=kind, base=base, members=members,
        namespace=pragmas.get(NAMESPACE, ""), comment=comment)


def _read_shape(reader):
    opener = (reader.next() or "").strip()
    if opener == OPEN_ENUM:
        return (content.ENUM,) + _read_enum(reader)
    if opener not in CLOSERS:
        raise reader.fail("expected STRUCT, UNION or '(' to open the type")
    return opener, None, _read_members(reader, CLOSERS[opener])


def _read_members(reader, closer):
    members = []
    while (line := reader.next()) is not None:
        if line.strip() == closer:
            return tuple(members)
        parts = lines.read_declaration(line, reader)
        if parts.pop("address") is not None:
            raise reader.fail("a member has no address")
        members.append(content.Member(**parts))
    raise reader.fail("the type is not closed by %s" % closer)


def _read_enum(reader):
    """The enumeration's base type and names, up to its closing line."""
    members = []
    while (line := reader.next()) is not None:
        closing = _CLOSE_ENUM.match(line)
        if closing is not None:
            return closing.group(1) or None, tuple(members)
        match = _NAME.match(line)
        if match is None:
            raise reader.fail("expected a name of the enumeration")
        members.append(content.Member(
            name=match.group(1), value=(match.group(2) or "").strip() or None,
            comment=lines.read_comment(match.group(3), reader)))
    raise reader.fail("the enumeration is not closed by ')'")
