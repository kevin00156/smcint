"""A declared name as the file holds it: a variable, a member, their lists.

The schema fixes the order of an element's children, and it is not the order
the text says things in. Every builder here returns a tuple, empty when the
thing is absent, so that an element is put together by adding them up in the
schema's order.

What the text says of a variable goes where the IDE was seen to read it
(SPEC 9.1 F17, F31). RETAIN and CONSTANT are attributes of the list a variable
is in, not of the variable, and which of the two a list has depends on the
section. What the file cannot say of a variable raises `NoForm`.
"""
from dataclasses import dataclass
from itertools import groupby

from smcint.iecxml.errors import NoForm
from smcint.iecxml.markup import Element

SMC = "https://www.ia.omron.com/Smc"
SMC_SCHEMA = SMC + " IEC61131_10_Ed1_0_SmcExt1_0_Spc1_0.xsd"
TRUE = "true"

# The pragma's words (SPEC 9.3) by the file's. The edge pragma already uses
# the file's own two words.
EDGES = ("rising", "falling")
PUBLISH = {"only": "PublishOnly", "input": "Input", "output": "Output"}
# The IDE keeps several comments per name, numbered; this is the one the
# variable table shows.
COMMENT_ID = "1"


@dataclass(frozen=True)
class Section:
    """How the file holds the variables of one section of the text.

    `flags` are the words of the section header that the list element has an
    attribute for, `fixed` the attributes it always has. A `pin` is numbered
    across all the pins of its unit. A `reference` names a variable declared
    somewhere else and has no value or address of its own.
    """

    element: str
    flags: tuple = ()
    fixed: tuple = ()
    pin: bool = False
    edge: bool = False
    publish: bool = False
    reference: bool = False


INPUT = Section("InputVars", ("retain",), pin=True, edge=True)
OUTPUT = Section("OutputVars", ("retain",), pin=True)
IN_OUT = Section("InoutVars", pin=True)
EXTERNAL = Section("ExternalVars", ("constant",), reference=True)
LOCAL = Section("Vars", ("constant", "retain"),
                fixed=(("accessSpecifier", "private"),))
# A function's own variables: it keeps nothing between calls.
TEMPORARY = Section("TempVars", ("constant", "retain"))
GLOBAL = Section("GlobalVars", ("constant", "retain"), publish=True)


def pins(variables, sections, kept):
    """The lists of a unit's pins, one for each kind of list they need.

    The number on each pin is its place among all of them in the text, which
    is the order the IDE draws them in. A list therefore need not be split to
    keep that order, and is not: one list per kind is how the IDE writes them.
    """
    lists = {}
    ordered = [variable for variable in variables
               if sections[variable.section].pin]
    for order, variable in enumerate(ordered):
        section = sections[variable.section]
        lists.setdefault((section, _flags(variable, section)), []).append(
            _variable(variable, section, kept, order))
    return tuple(Element(section.element, flags, tuple(members))
                 for (section, flags), members in lists.items())


def listed(variables, section, kept):
    """One list for each run of variables that share the section's words.

    These variables have no number, so their order in the file is the only
    order there is, and a run is never merged with a later one.
    """
    return tuple(
        Element(section.element, flags + section.fixed,
                tuple(_variable(variable, section, kept) for variable in run))
        for flags, run in groupby(variables,
                                  key=lambda each: _flags(each, section)))


def declared(comment, extensions, type_, initial, address):
    """The children of a variable or of a member."""
    return (documentation(comment) + add_data(extensions)
            + (Element("Type", children=(type_name(type_),)),)
            + _initial(initial) + _address(address))


def documentation(comment):
    if comment is None:
        return ()
    return (Element("Documentation", (("xsi:type", "SimpleText"),),
                    text=comment),)


def add_data(extensions):
    """The vendor's own elements, each in a wrapper of its own."""
    if not extensions:
        return ()
    return (Element("AddData", children=tuple(
        Element("Data", (("name", SMC_SCHEMA), ("handleUnknown", "discard")),
                (extension,)) for extension in extensions)),)


def type_name(name):
    return Element("TypeName", text=name)


def comment_text(comment):
    return Element("smcext:Text", (("id", COMMENT_ID),), text=comment)


def _variable(variable, section, kept, order=None):
    _refuse_unsaid(variable, section)
    attributes = [("name", variable.name)]
    if order is not None:
        attributes.append(("orderWithinParamSet", str(order)))
    if variable.edge is not None:
        attributes.append(("edgeDetection", variable.edge))
    extensions = (_publication(variable) + _constant_pin(variable, section)
                  + _element_comments(kept.get(variable.name)))
    return Element("Variable", tuple(attributes), declared(
        variable.comment, extensions, variable.type, variable.initial,
        variable.address))


def _flags(variable, section):
    """The attributes of the list this variable belongs in."""
    return tuple((flag, TRUE) for flag in section.flags
                 if getattr(variable, flag))


def _refuse_unsaid(variable, section):
    refusals = (
        (variable.retain and "retain" not in section.flags,
         "is RETAIN, and its section's list in the XML has no such word"),
        (variable.edge is not None
         and not (section.edge and variable.edge in EDGES),
         "has the edge %s, and the XML has only rising and falling, on an "
         "input" % variable.edge),
        (variable.publish is not None
         and not (section.publish and variable.publish in PUBLISH),
         "is published as %s, and the XML has only input, output and only, "
         "on a global variable" % variable.publish),
        (section.reference
         and (variable.initial, variable.address) != (None, None),
         "is external, and the XML gives an external variable no initial "
         "value and no address"))
    for refused, why in refusals:
        if refused:
            raise NoForm("the variable %s %s" % (variable.name, why))


def _publication(variable):
    if variable.publish is None:
        return ()
    return (Element("smcext:GlobalVariableAdditionalProperties",
                    (("networkPublish", PUBLISH[variable.publish]),)),)


def _constant_pin(variable, section):
    """CONSTANT on a pin: a pin's list has no attribute for it."""
    if not variable.constant or "constant" in section.flags:
        return ()
    return (Element("smcext:ParameterSetVariableAdditionalProperties",
                    (("constant", TRUE),)),)


def _element_comments(kept):
    if kept is None or not kept.elements:
        return ()
    return (Element("smcext:VariableComment", children=tuple(
        Element("smcext:ElementComment", (("element", element),),
                (comment_text(comment),))
        for element, comment in kept.elements)),)


def _initial(value):
    if value is None:
        return ()
    return (Element("InitialValue", children=(
        Element("SimpleValue", (("value", value),)),)),)


def _address(address):
    if address is None:
        return ()
    return (Element("Address", (("address", address),)),)
