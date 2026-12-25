"""What a new unit is made of in a project: its index nodes and the payloads
that are the same for every unit (SPEC 6.1).

A unit is its own entity over a variable table and a body, and under each
of those the holders the IDE keeps its generated source in. A program has a
debug setting besides. The shapes are the ones the IDE's own import was seen
to make for a function, a function block and a program, on Sysmac Studio
1.63 (tests/fixtures/README.md); the holders start without payloads, as the
IDE's do, and a build fills them.

The table and the body are named in the IDE's display language, so their
names are taken from a unit the project already has.
"""
from dataclasses import dataclass

from smcint.project import body, units
from smcint.project.indexedit import MOMENT, Node

GROUPS = {units.PROGRAM: "IecPrograms", units.FUNCTION: "IecFunctions",
          units.FUNCTION_BLOCK: "IecFunctionBlocks"}

# What the nodes are called where no unit of the project says.
TABLE_NAME = "Variables"
BODY_NAME = "Program Body"

DEBUG_SETTING = ('\N{BYTE ORDER MARK}<?xml version="1.0" encoding="utf-8"?>\r\n<data>\r\n'
                 '  <DebugProgramSetting Flag="False" />\r\n</data>'
                 ).encode("utf-8")
EMPTY_BODY = ('<StructuredTextModel xmlns="http://schemas.datacontract.org/'
              '2004/07/Omron.Cxap.Modules.StructuredText.Core" xmlns:i="http:'
              '//www.w3.org/2001/XMLSchema-instance"><Text></Text>'
              '</StructuredTextModel>').encode("utf-8")

_TYPES = {kind: type_ for type_, kind in units.KINDS.items()}
_TABLES = {units.PROGRAM: "StructuredText",
           units.FUNCTION_BLOCK: "StructuredTextFunctionBlock",
           units.FUNCTION: "StructuredTextFunction"}
_SOURCE = ("SourceHolder", "Source")
_INTERFACE = ("PouIFLibraryHolder", "PouIFLibrary")
_BODY_SOURCE = ("PouBodySourceHolder", "PouBodySourceHolder")
_DEBUG = ("DebugProgramSetting", "DebugProgramSetting0.00")
_BODY_VERSION = "0.2"


@dataclass(frozen=True)
class Made:
    """A unit to add: its node, the ids its table and body were given, and
    the payloads it comes with, by the id that owns each."""

    node: Node
    table: str
    body: str
    payloads: dict


def table_subtype(kind):
    """The subtype of the table a unit of this kind has."""
    return _TABLES[kind]


def names_in(top):
    """What this project calls a unit's table and a unit's body."""
    found = [units.Unit(units.KINDS[node.type], node)
             for node in top.walk() if node.type in units.KINDS]
    tables = [table.name for unit in found for table in unit.tables]
    bodies = [each.name for unit in found for each in unit.bodies
              if each.subtype == units.STRUCTURED_TEXT]
    return (tables or [TABLE_NAME])[0], (bodies or [BODY_NAME])[0]


def unit(kind, name, label, attributes, names, moment, new_id):
    """A new unit with an empty body.

    `label` is what the project tree is to call it, `attributes` the
    unit's own as `(name, value)` pairs, `names` what `names_in` gave.
    `new_id` gives an id nothing has yet, each time it is called.
    """
    def node(type_, subtype, name, children=(), extra=(), last=(),
             version="0"):
        identity = new_id()
        stamp = moment.strftime(MOMENT)
        return identity, Node(
            (("type", type_), ("subtype", subtype), ("id", identity),
             ("name", name), ("version", version), ("dateCreated", stamp),
             ("dateLastModified", stamp)) + tuple(extra)
            + (("trackingId", new_id()),) + tuple(last), tuple(children))

    def holder(kind_and_name):
        return node(kind_and_name[0], "", kind_and_name[1])[1]

    table_name, body_name = names
    payloads, first = {}, ()
    if kind == units.PROGRAM:
        debug, setting = node(_DEBUG[0], "", _DEBUG[1])
        payloads[debug] = DEBUG_SETTING
        first = (setting,)
    interface = () if kind == units.PROGRAM else (holder(_INTERFACE),)
    table, table_node = node(units.VARIABLES, _TABLES[kind], table_name,
                             interface + (holder(_SOURCE),))
    text, body_node = node(
        units.BODY, units.STRUCTURED_TEXT, body_name,
        (holder(_SOURCE), holder(_BODY_SOURCE)), version=_BODY_VERSION)
    _identity, whole = node(
        _TYPES[kind], units.STRUCTURED_TEXT, name,
        first + (table_node, body_node), extra=attributes,
        last=(("DN", label),))
    return Made(whole, table, text, payloads)


def body_of(text):
    """The payload of a new body holding this text."""
    return body.splice(text, EMPTY_BODY)
