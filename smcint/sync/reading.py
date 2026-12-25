"""From a project's payloads to what the text tree says of them.

The one place that knows which fields of a payload the text carries (SPEC 4.4,
6.2). Everything else a payload holds stays in the project and is not looked
at here.

A payload that cannot be brought to text raises `Unreadable`, and the caller
names the unit it belongs to (SPEC D7).
"""
from dataclasses import replace

from smcint.project import body, datatypes, units, variables
from smcint.project.errors import CodecError
from smcint.sync import content

KEYWORDS = {units.PROGRAM: content.PROGRAM,
            units.FUNCTION_BLOCK: content.FUNCTION_BLOCK,
            units.FUNCTION: content.FUNCTION}
# The section a function's return type is kept in. It is the header line of
# the file and not a section of it.
RETURN = "RETURN"

# The words of the publish and edge pragmas (SPEC 9.3), by what the table
# says. A value with no word is written as it stands: a pragma nobody has a
# name for still round-trips, where a dropped one would not.
PUBLISH = {"PublicationOnly": "only", "PublicationInput": "input",
           "PublicationOutput": "output"}
# Both spellings are the IDE's own: its import of an input with a rising
# edge and of one with a falling edge was read back from what it saved.
EDGE = {"UpDirection": "rising", "DownDirection": "falling"}

CONTROLLER_DEFINED = "IsControllerDefinedType"
KINDS = (content.STRUCT, content.UNION, content.ENUM)


class Unreadable(Exception):
    """This payload has no text form, and the message says why not."""


def unit(project, found):
    """The content of one Structured Text unit."""
    return replace(interface(project, found),
                   body=_body(project, _only(found.bodies, "body")))


def interface(project, found):
    """A unit less its body: its name and its variables.

    That much can be read of a unit whose body has no text form (SPEC D7),
    and it is what the units that call it are compiled against (SPEC 6.4).
    """
    table = _table(project, _only(found.tables, "variable table"))
    declared = [line for line in table.variables()
                if line.get(variables.SECTION) != RETURN]
    return content.Unit(
        keyword=KEYWORDS[found.kind], name=found.name,
        returns=_returns(found, table),
        namespace=found.namespace, using=found.using,
        variables=tuple(variable(line) for line in declared), body="")


def global_variables(project, entity):
    table = _table(project, entity)
    return content.Globals(tuple(variable(line)
                                 for line in table.variables()))


def data_types(project, entities):
    """The user's types, from every data type entity of one program root."""
    found = []
    for entity in entities:
        namespace = entity.attributes.get(units.NAMESPACE, "")
        for folder in _decoded(datatypes, project, entity):
            found.extend(_type(node, namespace) for node in folder.children
                         if node.get(CONTROLLER_DEFINED) != "true")
    return content.Types(tuple(found))


def _only(entities, what):
    if len(entities) != 1:
        raise Unreadable("it has %d %s entities, not one"
                         % (len(entities), what))
    return entities[0]


def _decoded(codec, project, entity):
    data = project.payload(entity)
    if data is None:
        raise Unreadable("the project file holds no payload for it")
    try:
        return codec.decode(data)
    except CodecError as exc:
        raise Unreadable(str(exc)) from exc


def _table(project, entity):
    return _decoded(variables, project, entity)


def _body(project, entity):
    return _decoded(body, project, entity)


def _returns(found, table):
    """A function's return type; None for a unit that returns nothing."""
    rows = [line for line in table.variables()
            if line.get(variables.SECTION) == RETURN]
    expected = int(found.kind == units.FUNCTION)
    if len(rows) != expected:
        raise Unreadable("it has %d return rows, not %d"
                         % (len(rows), expected))
    return rows[0].get(variables.TYPE) if rows else None


def variable(line):
    return content.Variable(
        name=line.get(variables.NAME, ""),
        type=line.get(variables.TYPE, ""),
        section=line.get(variables.SECTION, ""),
        retain=line.get(variables.RETAIN) == variables.SET,
        constant=line.get(variables.CONSTANT) == variables.SET,
        address=line.get(variables.ADDRESS) or None,
        initial=line.get(variables.INITIAL) or None,
        comment=line.get(variables.COMMENT) or None,
        publish=_word(PUBLISH, line.get(variables.PUBLISH)),
        edge=_word(EDGE, line.get(variables.EDGE)))


def _word(words, value):
    return words.get(value, value) if value else None


def _type(node, namespace):
    kind = node.get("BaseType")
    if kind not in KINDS:
        raise Unreadable("the data type %s is a %s, which has no text form"
                         % (node.get("Name"), kind or "type with no kind"))
    members = tuple(_member(child, kind) for child in node.children)
    return content.Type(
        name=node.get("Name"), kind=kind, namespace=namespace,
        base=_base(node, members) if kind == content.ENUM else None,
        comment=node.get("Comment") or None,
        members=tuple(member for member, _stored in members))


def _base(node, members):
    """The type an enumeration is stored as; each of its names repeats it."""
    stored = {stored for _member, stored in members}
    if len(stored) > 1:
        raise Unreadable("the names of the enumeration %s are not all of "
                         "one type" % node.get("Name"))
    return stored.pop() if stored else None


def _member(node, kind):
    """One member, and the type it is stored as."""
    if node.children or node.get("ArrayType") or node.get("Length"):
        raise Unreadable("the member %s has a shape with no text form"
                         % node.get("Name"))
    stored = node.get("BaseType")
    if kind == content.ENUM:
        return content.Member(name=node.get("Name"),
                              value=node.get("EnumValue") or None,
                              comment=node.get("Comment") or None), stored
    return content.Member(name=node.get("Name"), type=stored,
                          initial=node.get("InitialValue") or None,
                          comment=node.get("Comment") or None), stored
