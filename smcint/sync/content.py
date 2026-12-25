"""What a file of the text tree says, as data.

This is the content `compare` compares (SPEC D6): a project payload and a file
on disk are both brought to one of these, and two that are equal are the same
unit however differently their bytes are laid out. A field the text does not
carry (SPEC 6.2) is not here, which is what keeps the IDE rewriting such a
field from showing up as a difference.

Order is content only where it means something and can be set: the pins of a
unit, the members of a structure or union, the names of an enumeration. Every
other variable, and the data types among themselves, are compared one by one
and not by place. The IDE puts a new one where it sees fit and its import
cannot be told otherwise, so a place in the text is a wish no import could
grant and no compare should hold against the project.
"""
from collections import Counter
from dataclasses import dataclass, replace

PROGRAM = "PROGRAM"
FUNCTION_BLOCK = "FUNCTION_BLOCK"
FUNCTION = "FUNCTION"

STRUCT = "STRUCT"
UNION = "UNION"
ENUM = "ENUM"

DECLARATION = "declaration"
BODY = "body"

INPUT = "VAR_INPUT"
# The sections whose variables are a unit's pins.
PINS = (INPUT, "VAR_OUTPUT", "VAR_IN_OUT")

NAMESPACE_SEPARATOR = "\\"


def qualified(namespace, name):
    """A name with its namespace in front, as a type reference writes it."""
    return NAMESPACE_SEPARATOR.join(part for part in (namespace, name)
                                    if part)


def key(name):
    """What two spellings of one name share: IEC names ignore case.

    A name the text only spells differently is the same thing changed, not
    one thing gone and another come.
    """
    return name.casefold()


@dataclass(frozen=True)
class Variable:
    name: str
    type: str
    section: str
    retain: bool = False
    constant: bool = False
    address: str | None = None
    initial: str | None = None
    comment: str | None = None
    publish: str | None = None
    edge: str | None = None


@dataclass(frozen=True)
class Unit:
    keyword: str
    name: str
    returns: str | None
    namespace: str
    using: tuple
    variables: tuple
    body: str

    def differing(self, other):
        """Which halves differ. Line ends are not content: git owns them."""
        parts = []
        if self._declaration() != other._declaration():
            parts.append(DECLARATION)
        if _lines(self.body) != _lines(other.body):
            parts.append(BODY)
        return parts

    def _declaration(self):
        """The declaration as it is compared: the pins in their order, and
        each other variable for itself."""
        pins = tuple(variable for variable in self.variables
                     if variable.section in PINS)
        return replace(self, body="", variables=pins), Counter(
            variable for variable in self.variables
            if variable.section not in PINS)


@dataclass(frozen=True)
class Globals:
    variables: tuple

    def differing(self, other):
        same = Counter(self.variables) == Counter(other.variables)
        return [] if same else [DECLARATION]


@dataclass(frozen=True)
class Member:
    """A member of a structure or union, or one name of an enumeration."""

    name: str
    type: str | None = None
    initial: str | None = None
    value: str | None = None
    comment: str | None = None


@dataclass(frozen=True)
class Type:
    name: str
    kind: str
    namespace: str = ""
    base: str | None = None
    comment: str | None = None
    members: tuple = ()


@dataclass(frozen=True)
class Types:
    types: tuple

    def differing(self, other):
        same = Counter(self.types) == Counter(other.types)
        return [] if same else [DECLARATION]


def _lines(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")
