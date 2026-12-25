"""An initial value as the compiler takes it (SPEC 9.1 F54).

The project holds `100.0` for a REAL and the compiler refuses that: it
wants the literal to say its type, `REAL#100.0`, and the IDE adds it when
it writes a declaration. The forms below are the ones seen in the IDE's
files, or taken by the compiler as they stand. Any other raises
`Unwritten`: a guess here would have the compiler refuse a declaration
the IDE builds.

A structure's value is its members by name, `(Speed := 1.0, ...)`, each
written by its member's type as a variable of that type is (SPEC 9.1
F110). That takes the structure's members, so the types are given as a
`Structures`.
"""
import re

from smcint.check import names
from smcint.check.errors import Unwritten
from smcint.sync import content

# The type goes in front of the value.
PREFIXED = frozenset(
    "BOOL BYTE WORD DWORD LWORD SINT INT DINT LINT USINT UINT UDINT ULINT "
    "REAL LREAL TIME".split())
# The value is written as the project holds it. A date or a time of day
# only when it says what it is (`D#2026-01-01`), which the compiler takes.
AS_IT_IS = frozenset(["STRING"])
SELF_NAMED = frozenset("DATE TIME_OF_DAY DATE_AND_TIME TOD DT".split())
ELEMENTARY = PREFIXED | AS_IT_IS | SELF_NAMED

_SAYS_ITS_TYPE = re.compile(r"[A-Za-z_]\w*#")
_NAME = re.compile(r"[A-Za-z_]\w*$")
_REPEATED = re.compile(r"(\d+)\s*\((.*)\)$", re.DOTALL)
_ELEMENT_END = ", "
_QUOTE_ESCAPE = "$"
_GIVEN = ":="
_MEMBERS = re.compile(r"\(.*\)$", re.DOTALL)


class Structures:
    """The data types a structure's value may be of, found by name: with
    its namespace, or without when no other type has that name. A bare
    name two types share is neither: which one it is depends on what the
    unit imports, and the compiler is who resolves that."""

    def __init__(self, types=()):
        self._by_key = {}
        short = {}
        for type_ in types:
            name = content.qualified(type_.namespace, type_.name)
            self._by_key[content.key(name)] = type_
            short.setdefault(content.key(type_.name), []).append(type_)
        for key, found in short.items():
            self._by_key[key] = found[0] if len(found) == 1 else None

    def find(self, base):
        return self._by_key.get(content.key(base.removeprefix(names.ROOT)))


def typed(value, type_text, structures=Structures()):
    """The value of a variable of this type, written for the compiler."""
    bounds, base = names.split(type_text)
    value = value.strip()
    if bounds is None:
        return _one(value, base, structures)
    if not (value.startswith("[") and value.endswith("]")):
        raise Unwritten("the initial value %s of an array is not a list "
                        "in brackets" % value)
    return "[%s]" % _ELEMENT_END.join(
        _element(part, base, structures) for part in _parts(value[1:-1]))


def _element(part, base, structures):
    repeated = _REPEATED.match(part)
    if repeated is None:
        return _one(part, base, structures)
    return "%s(%s)" % (repeated.group(1), _one(repeated.group(2).strip(),
                                               base, structures))


def _one(value, base, structures):
    kind = base.partition("[")[0].strip().upper()
    if kind in AS_IT_IS or _SAYS_ITS_TYPE.match(value):
        return value
    if kind in PREFIXED:
        return "%s#%s" % (kind, value)
    if kind not in ELEMENTARY and _NAME.match(value):
        # A name of an enumeration.
        return value
    if kind not in ELEMENTARY and _MEMBERS.match(value):
        return _structure(value, base, structures)
    raise Unwritten("the initial value %s of a %s has a form smcint does "
                    "not write for the compiler" % (value, base))


def _structure(value, base, structures):
    """A structure's value, `(member := value, ...)`, every member named
    once: the compiler refuses a value that leaves one out (SPEC 9.1
    F110), and whether the IDE then fills it in has not been seen."""
    type_ = structures.find(base)
    if type_ is None:
        raise Unwritten("the initial value %s gives members, and %s "
                        "names no one data type of the project's or of a "
                        "library it refers to" % (value, base))
    if type_.kind != content.STRUCT:
        raise Unwritten("the initial value %s of a %s gives members, and "
                        "the compiler was not seen to take that for a %s"
                        % (value, base, type_.kind.lower()))
    members = {content.key(member.name): member for member in type_.members}
    given = [_member(part, value, base) for part in _parts(value[1:-1])]
    named = [content.key(name) for name, _given in given]
    if sorted(named) != sorted(members):
        raise Unwritten("the initial value %s of a %s does not name each "
                        "of its members once, and the compiler takes only "
                        "a value that does" % (value, base))
    return "(%s)" % _ELEMENT_END.join(
        "%s %s %s" % (name, _GIVEN, typed(
            text, members[content.key(name)].type, structures))
        for name, text in given)


def _member(part, value, base):
    name, given, text = part.partition(_GIVEN)
    if not (given and _NAME.match(name.strip())):
        raise Unwritten("the initial value %s of a %s holds %s, which is "
                        "no member's name and value" % (value, base, part))
    return name.strip(), text.strip()


def _parts(text):
    """The elements of a list, split at the commas that are not inside a
    string or a pair of brackets."""
    parts, depth, quote, start, escaped = [], 0, None, 0, False
    for position, char in enumerate(text):
        if escaped:
            escaped = False
        elif quote is not None:
            escaped = char == _QUOTE_ESCAPE
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(text[start:position].strip())
            start = position + 1
    parts.append(text[start:].strip())
    return parts
