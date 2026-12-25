"""From what the text tree says to a project's payloads.

The way back from smcint/sync/reading.py, for an import that writes the
project itself (SPEC D9). That file knows which fields of a payload the text
carries; this one puts exactly those back and leaves the rest of a line, or
of a type, as the project has it. What is there is found by name: a variable
or a type under another name is a new one, and has nothing to keep (SPEC D5,
6.2).

What the text says and no payload can take raises `Unwritable`, and the
caller refuses the unit by name.
"""
import re
from dataclasses import dataclass
from itertools import count

from smcint.project import variables
from smcint.project.datatypes import TypeNode
from smcint.project.pairs import placed
from smcint.project.variables import GROUP, VARIABLE, Line, VariableTable
from smcint.sync import content, importable, reading
from smcint.sync.content import key

ORDER = "Ord"
READ_ONLY = "RO"
GROUP_NAME = "GN"

# Where the IDE writes each cell of a variable line.
_CELLS = (variables.TYPE, variables.NAME, variables.ADDRESS,
          variables.INITIAL, variables.RETAIN, variables.PUBLISH,
          variables.EDGE, "ID", ORDER, READ_ONLY, variables.CONSTANT,
          variables.SECTION, variables.COMMENT)

_PUBLISH = {word: value for value, word in reading.PUBLISH.items()}
_EDGE = {word: value for value, word in reading.EDGE.items()}
# The pins a function has whether its author declares them or not, which
# the IDE lets nobody edit.
_ENABLES = tuple(tuple(map(key, pin)) for pin in (importable.ENABLE,
                                                  importable.ENABLE_OUT))

# What a structure's members are laid out as when nothing says.
_DEFAULT_OFFSETS = "NJ"
_NEW_TYPE = (("Name", ""), ("BaseType", ""), ("ArrayType", ""),
             ("Length", ""), ("InitialValue", ""), ("EnumValue", ""),
             ("Comment", ""), ("OffsetChannel", ""), ("OffsetBit", ""),
             ("IsControllerDefinedType", "false"), ("Order", "0"),
             ("OffsetType", ""))
_ARRAY = re.compile(r"\s*ARRAY\b", re.IGNORECASE)


class Unwritable(Exception):
    """The text says something no payload can take, and the message says
    what."""


@dataclass(frozen=True)
class Group:
    """One group of a table: the line that opens it, and the sections whose
    variables stand under it. The three kinds of pin share one."""

    name: str
    cells: tuple
    sections: tuple

    def line(self):
        return Line(GROUP, ((GROUP_NAME, self.name),) + self.cells)


_INTERNAL = Group("VAR", (("GVT", "DefaultGroup"),), ("VAR",))
_PINS = Group("VAR_INPUT", (("GA", "InputOutput"),
                            ("GVT", "EdgeInputOutputGroup")), content.PINS)
_EXTERNAL = Group("VAR_EXTERNAL", (("GA", "External"),
                                   ("GVT", "ExternalGroup")),
                  ("VAR_EXTERNAL",))
_RETURN = Group(reading.RETURN, (("GA", "Return"), ("GVT", "ReturnGroup")),
                (reading.RETURN,))
_GLOBAL = Group("VAR_GLOBAL", (("GVT", "GlobalNamespaceGroup"),),
                ("VAR_GLOBAL",))

# The groups a table has, by the subtype of its entity, in the order the
# IDE writes them. It writes every one of them, with or without variables.
GROUPS = {
    "StructuredText": (_INTERNAL, _EXTERNAL),
    # A ladder program's table has a program's groups (SPEC 9.1 F109). A
    # ladder function block's has not been seen.
    "Ladder": (_INTERNAL, _EXTERNAL),
    "StructuredTextFunctionBlock": (_INTERNAL, _PINS, _EXTERNAL),
    "StructuredTextFunction": (_INTERNAL, _PINS, _EXTERNAL, _RETURN),
    "Global": (_GLOBAL,),
}
_HEAD = (Line("", (("[SLWD version", "1.0]"),)),
         Line("", (("_EN", "Variables"),)))
_LAST = Line("", (("", None),))


def unit_table(unit, subtype, original=None):
    """The variable table of a unit as its file declares it.

    `subtype` is that of the table's entity; `original` is the table the
    project has for the unit, None for a unit that is new.
    """
    old = _by_name(original)
    function = unit.keyword == content.FUNCTION
    place = count()
    lines = [_line(variable, old.get(key(variable.name)),
                   next(place) if variable.section in content.PINS else None,
                   read_only=function and _is_enable(variable))
             for variable in unit.variables]
    if unit.returns is not None:
        lines.append(_return_line(unit, original))
    return _assembled(subtype, lines, original)


def global_table(said, original):
    """The global variable table as `Global Variables.st` declares it."""
    old = _by_name(original)
    wanted = {key(variable.name): variable for variable in said.variables}
    for name, line in old.items():
        if line.get(READ_ONLY) == variables.SET \
                and wanted.get(name) != reading.variable(line):
            raise Unwritable(
                "%s is a variable the IDE keeps for itself (its table has "
                "it read-only), and the text changes or removes it"
                % line.get(variables.NAME))
    return _assembled("Global", [
        _line(variable, old.get(key(variable.name)))
        for variable in said.variables], original)


def types(said, original):
    """The nodes of one data type payload holding these types.

    A type the project has keeps its place, a new one goes after them, and
    one the text no longer has is gone. The types the controller defines
    are not the text's and stay.
    """
    if len(original) != 1:
        raise Unwritable("the data type payload holds %d folders, not one"
                         % len(original))
    folder = original[0]
    wanted = {key(type_.name): type_ for type_ in said}
    children = []
    for node in folder.children:
        if node.get(reading.CONTROLLER_DEFINED) == "true":
            children.append(node)
        elif key(node.get("Name")) in wanted:
            children.append(_type(wanted.pop(key(node.get("Name"))), node))
    children.extend(_type(type_, None) for type_ in wanted.values())
    return [TypeNode(dict(folder.attributes), children)]


def _by_name(table):
    """The variable lines of a table by the key of their name; the row of
    a function's return type is not a variable."""
    if table is None:
        return {}
    return {key(line.get(variables.NAME, "")): line
            for line in table.variables()
            if line.get(variables.SECTION) != reading.RETURN}


def _is_enable(variable):
    return (key(variable.name), key(variable.type)) in _ENABLES


def _line(variable, old, pin=None, read_only=False):
    """One variable's line: the old one with what the text carries put in,
    or a new one."""
    cells = list(old.cells) if old else []
    carried = {
        variables.TYPE: variable.type, variables.NAME: variable.name,
        variables.ADDRESS: variable.address,
        variables.INITIAL: variable.initial,
        variables.RETAIN: _flag(variable.retain),
        variables.PUBLISH: _value(_PUBLISH, variable.publish),
        variables.EDGE: _value(_EDGE, variable.edge),
        variables.CONSTANT: _flag(variable.constant),
        variables.SECTION: variable.section,
        variables.COMMENT: variable.comment}
    if pin is not None:
        carried[ORDER] = str(pin)
    elif old and old.get(variables.SECTION) in content.PINS:
        # The place it had among the pins is no place among the others.
        carried[ORDER] = None
    if read_only and not old:
        carried[READ_ONLY] = variables.SET
    for name, value in carried.items():
        cells = placed(cells, name, value, _CELLS)
    return Line(VARIABLE, tuple(cells))


def _flag(is_set):
    return variables.SET if is_set else None


def _value(values, word):
    return values.get(word, word) if word else None


def _return_line(unit, original):
    """The row a function's return type is kept in. The text says its type
    and, by the unit's name, its name; a comment on it is the project's."""
    rows = [line for line in original.variables()
            if line.get(variables.SECTION) == reading.RETURN] \
        if original else []
    cells = list(rows[0].cells) if rows else []
    for name, value in ((variables.TYPE, unit.returns),
                        (variables.NAME, unit.name),
                        (variables.SECTION, reading.RETURN)):
        cells = placed(cells, name, value, _CELLS)
    return Line(VARIABLE, tuple(cells))


def _assembled(subtype, lines, original):
    """The table: what the original holds beside its variables, with each
    variable under the group its section belongs to, in the order given."""
    if subtype not in GROUPS:
        raise Unwritable("smcint knows no groups for a variable table of "
                         "the kind %s" % (subtype or "with no name"))
    under = {group.name: [] for group in GROUPS[subtype]}
    for line in lines:
        under[_group_of(subtype, line).name].append(line)
    frame = [line for line in original.lines if line.mark != VARIABLE] \
        if original else list(_HEAD) + [_LAST]
    out = []
    for line in frame:
        out.append(line)
        if line.mark == GROUP:
            out.extend(under.pop(line.get(GROUP_NAME), ()))
    missing = [group for group in GROUPS[subtype] if group.name in under
               and (under[group.name] or original is None)]
    end = len(out) - (out[-1] == _LAST)
    for group in missing:
        added = [group.line()] + under[group.name]
        out[end:end] = added
        end += len(added)
    return VariableTable(tuple(out))


def _group_of(subtype, line):
    section = line.get(variables.SECTION)
    for group in GROUPS[subtype]:
        if section in group.sections:
            return group
    raise Unwritable("the variable %s is in a %s section, which the "
                     "variable table of this kind of unit has no group for"
                     % (line.get(variables.NAME), section))


def _type(type_, old):
    """One type's node: the old one with what the text carries put in. A
    type that has become another kind of type keeps nothing."""
    if old is not None and old.get("BaseType") != type_.kind:
        old = None
    attributes = dict(old.attributes) if old else dict(
        _NEW_TYPE, OffsetType=_DEFAULT_OFFSETS
        if type_.kind == content.STRUCT else "")
    attributes.update(Name=type_.name, BaseType=type_.kind,
                      Comment=type_.comment or "")
    was = {key(node.get("Name")): node for node in old.children} \
        if old else {}
    return TypeNode(attributes, [
        _member(type_, member, was.get(key(member.name)))
        for member in type_.members])


def _member(type_, member, old):
    attributes = dict(old.attributes) if old else dict(_NEW_TYPE)
    attributes.update(Name=member.name, Comment=member.comment or "")
    if type_.kind == content.ENUM:
        attributes.update(BaseType=_stored_as(type_, old),
                          EnumValue=member.value or "")
    else:
        _refuse_unheld(type_, member, attributes)
        attributes.update(BaseType=member.type,
                          InitialValue=member.initial or "")
    return TypeNode(attributes)


def _refuse_unheld(type_, member, held):
    """Refuse what the text can say of a member and a data type cannot
    hold.

    An array is stored in fields of its own, which no text has been read
    back from. An initial value has a field, and the IDE rejects a type
    whose member has one in it ("the initial value does not match the data
    type"); its own import neither sets nor clears that field. So one that
    the project holds may stay or go, and none is ever put in.
    """
    if _ARRAY.match(member.type or ""):
        raise Unwritable("the member %s of %s is an array, which smcint "
                         "cannot write into a data type yet"
                         % (member.name, type_.name))
    if member.initial not in (None, held.get("InitialValue")):
        raise Unwritable(
            "the member %s of %s has an initial value, and a data type in "
            "Sysmac Studio holds none for a member; take ':= %s' out of "
            "the text" % (member.name, type_.name, member.initial))


def _stored_as(type_, old):
    """The type an enumeration's name is stored as: each name repeats the
    enumeration's own."""
    if type_.base is not None:
        return type_.base
    if old is None:
        raise Unwritable("the enumeration %s does not say what type it is "
                         "stored as" % type_.name)
    return old.get("BaseType")
