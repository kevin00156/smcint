"""What the project holds of a unit that the text does not say (SPEC D5).

The IDE's import writes a unit as its file declares it. So on the way through
the IDE, a field the text form leaves in the project has to be put into that
file, or the import would be free to wipe it. This is the one place that knows
those fields; smcint/sync/reading.py is the one that knows the fields the text
does carry.

Everything is looked up by name, as SPEC 6.2 has it: a renamed variable is a
new one and finds nothing here.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime

from smcint.project import datatypes, units, variables
from smcint.sync import reading
from smcint.sync.content import qualified

# A variable line's cell holding the comments on the variable's members and
# array elements, as a small XML fragment of its own.
ELEMENT_COMMENTS = "EC"
_ELEMENT = "EK"
_COMMENT = "C"

# The index entity's attributes. `label` is what the unit's property page
# shows as its version.
_UNIT_COMMENT = "comment"
_AUTHOR = "author"
_VERSION = "label"
_CREATED = "dateCreated"
_INDEX_MOMENT = "%m/%d/%Y %H:%M:%S"
_XML_MOMENT = "%Y-%m-%dT%H:%M:%S"


@dataclass(frozen=True)
class Variable:
    """`elements` is `(member or index, comment)` pairs, in file order."""

    elements: tuple = ()


@dataclass(frozen=True)
class Unit:
    comment: str | None = None
    author: str | None = None
    version: str | None = None
    created: str | None = None
    result_comment: str | None = None
    variables: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Type:
    """`offsets` is each member's place in memory, by member name."""

    offset_type: str | None = None
    offsets: dict = field(default_factory=dict)


def unit(project, found):
    table = variables.decode(project.payload(found.tables[0]))
    said = found.entity.attributes
    returned = [line for line in table.variables()
                if line.get(variables.SECTION) == reading.RETURN]
    return Unit(
        comment=said.get(_UNIT_COMMENT) or None,
        author=said.get(_AUTHOR) or None,
        version=said.get(_VERSION) or None,
        created=_moment(said.get(_CREATED)),
        result_comment=next((line.get(variables.COMMENT) or None
                             for line in returned), None),
        variables=_variables(table))


def global_variables(project, entity):
    """What is kept of each global variable, by name."""
    return _variables(variables.decode(project.payload(entity)))


def data_types(project, entities):
    """What is kept of each of the user's types, by qualified name."""
    found = {}
    for entity in entities:
        namespace = entity.attributes.get(units.NAMESPACE, "")
        for folder in datatypes.decode(project.payload(entity)):
            found.update((qualified(namespace, node.get("Name")), _type(node))
                         for node in folder.children
                         if node.get(reading.CONTROLLER_DEFINED) != "true")
    return found


def _variables(table):
    return {line.get(variables.NAME, ""):
            Variable(elements=_elements(line))
            for line in table.variables() if line.get(ELEMENT_COMMENTS)}


def _elements(line):
    try:
        cell = ET.fromstring(line.get(ELEMENT_COMMENTS))
    except ET.ParseError as exc:
        raise reading.Unreadable(
            "the member comments of %s are not readable: %s"
            % (line.get(variables.NAME, ""), exc)) from exc
    return tuple((node.get(_ELEMENT, ""), node.get(_COMMENT, ""))
                 for node in cell)


def _moment(written):
    """The index's date as XML writes one, or None.

    A date that is not in the one form seen so far is left out rather than
    refused: it is the IDE's own bookkeeping, and no import should stop for
    it.
    """
    try:
        return datetime.strptime(written or "", _INDEX_MOMENT).strftime(
            _XML_MOMENT)
    except ValueError:
        return None


def _type(node):
    return Type(offset_type=node.get("OffsetType") or None,
                offsets={member.get("Name"): _offset(member)
                         for member in node.children
                         if member.get("OffsetChannel")})


def _offset(member):
    """A member's channel, and its bit when it has one, as `channel.bit`."""
    return ".".join(filter(None, [member.get("OffsetChannel"),
                                  member.get("OffsetBit")]))
