"""One file for the IDE's import: its frame, the units and the data types.

`document` is given what to declare as `(said, kept)` pairs. `said` is what
the text says (smcint/sync/content.py). `kept` is what the project holds of
the same thing beyond that (smcint/sync/kept.py), written into the file so
that the import has nothing to wipe (SPEC D5); for a thing the project does
not have yet it is an empty record.

The import merges: a variable or a type the file leaves out stays as it is in
the project (SPEC 9.1 F31). So the caller passes only what differs, and what
is passed is written whole.

The frame, and every element the demo fixture's source uses, are as in that
file, which the IDE imported (tests/fixtures/README.md). The rest follows the
schema the IDE installs next to its own sample.
"""
from dataclasses import dataclass, field

import smcint
from smcint.iecxml import declarations, markup
from smcint.iecxml.declarations import EXTERNAL, GLOBAL, IN_OUT, INPUT, \
    LOCAL, OUTPUT, TEMPORARY, TRUE, add_data, comment_text, declared, \
    documentation, type_name
from smcint.iecxml.errors import NoForm
from smcint.iecxml.markup import Element
from smcint.sync import content

IEC = "www.iec.ch/public/TC65SC65BWG7TF10"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
PRODUCT = "smcint"
# The schema wants a moment here and nothing was seen to read it. It is a
# constant because the clock would make two files from the same text differ.
CREATED = "2000-01-01T00:00:00"
# What a structure's members are laid out as when the file says nothing.
DEFAULT_OFFSETS = "NJ"

_PINS = {"VAR_INPUT": INPUT, "VAR_OUTPUT": OUTPUT, "VAR_IN_OUT": IN_OUT}
_OVERLAP = {content.STRUCT: (), content.UNION: (("overlap", TRUE),)}


@dataclass(frozen=True)
class Kind:
    """How the file holds one kind of unit.

    `sections` are the sections of the text it has a list for; the ones that
    are not pins are listed in the order the schema wants their lists in.
    """

    tag: str
    sections: dict
    namespaced: bool = True


KINDS = {
    content.PROGRAM: Kind(
        "Program", {"VAR_EXTERNAL": EXTERNAL, "VAR": LOCAL},
        namespaced=False),
    content.FUNCTION_BLOCK: Kind(
        "FunctionBlock", {**_PINS, "VAR_EXTERNAL": EXTERNAL, "VAR": LOCAL}),
    content.FUNCTION: Kind(
        "Function", {**_PINS, "VAR_EXTERNAL": EXTERNAL, "VAR": TEMPORARY}),
}


def document(units=(), types=(), variables=()):
    """The bytes of one file that declares these, each a `(said, kept)`.

    `variables` are global variables. Types come first in their namespace,
    then units, then the namespaces inside it, each in the order given.
    """
    top = _Scope()
    for said, kept in types:
        top.at(said.namespace).declared.append(_type(said, kept))
    for said, kept in units:
        top.at(said.namespace).declared.append(_unit(said, kept))
    global_lists = declarations.listed(
        [said for said, _kept in variables], GLOBAL,
        {said.name: kept for said, kept in variables})
    return markup.render(Element("Project", (
        ("xmlns:xsi", XSI), ("xmlns:smcext", declarations.SMC),
        ("xsi:schemaLocation", declarations.SMC_SCHEMA),
        ("schemaVersion", "1"), ("xmlns", IEC)), _frame(top, global_lists)))


def _frame(top, global_lists):
    return (
        Element("FileHeader", (("companyName", PRODUCT),
                               ("productName", PRODUCT),
                               ("productVersion", smcint.__version__))),
        Element("ContentHeader", (("name", PRODUCT),
                                  ("creationDateTime", CREATED)), (
            Element("AddDataInfo", children=(
                Element("Info", (("name", declarations.SMC_SCHEMA),
                                 ("vendor", declarations.SMC))),)),)),
        Element("Types", children=(
            Element("GlobalNamespace", children=top.children()),)),
        Element("Instances", children=(
            Element("Configuration", (("name", "ConfigurationName"),), (
                Element("Resource", (("name", "ResourceName"),
                                     ("resourceTypeName", "")),
                        global_lists),)),)))


@dataclass
class _Scope:
    """One namespace: what is declared in it, and the namespaces inside."""

    declared: list = field(default_factory=list)
    inner: dict = field(default_factory=dict)

    def at(self, namespace):
        scope = self
        for name in namespace.split(content.NAMESPACE_SEPARATOR):
            scope = scope.inner.setdefault(name, _Scope()) if name else scope
        return scope

    def children(self):
        return tuple(self.declared) + tuple(
            Element("NamespaceDecl", (("name", name),), inner.children())
            for name, inner in self.inner.items())


def _unit(unit, kept):
    kind = KINDS[unit.keyword]
    _refuse_misplaced(unit, kind)
    return Element(kind.tag, (("name", unit.name),), (
        documentation(kept.comment)
        + add_data(_unit_info(kept) + _result_comment(kept))
        + tuple(Element("UsingDirective", text=namespace)
                for namespace in unit.using)
        + _result_type(unit.returns)
        + _pins(unit, kind, kept)
        + _lists(unit, kind, kept)
        + (_body(unit.body),)))


def _refuse_misplaced(unit, kind):
    if unit.namespace and not kind.namespaced:
        raise NoForm("the %s %s is in the namespace %s, and the XML has no "
                     "place for one inside a namespace"
                     % (unit.keyword, unit.name, unit.namespace))
    for variable in unit.variables:
        if variable.section not in kind.sections:
            raise NoForm("the variable %s is in a %s section, and the XML "
                         "gives a %s no such list"
                         % (variable.name, variable.section, unit.keyword))


def _unit_info(kept):
    attributes = tuple(
        (name, value) for name, value in (
            ("version", kept.version), ("author", kept.author),
            ("creationDateTime", kept.created)) if value is not None)
    return (Element("smcext:PouInfo", attributes),) if attributes else ()


def _result_comment(kept):
    if kept.result_comment is None:
        return ()
    return (Element("smcext:FunctionResultComment",
                    children=(comment_text(kept.result_comment),)),)


def _result_type(returns):
    if returns is None:
        return ()
    return (Element("ResultType", children=(type_name(returns),)),)


def _pins(unit, kind, kept):
    """The pins' element, for every unit of a kind that can have pins.

    The schema wants it on a function even when it is empty, and allows it
    empty on a function block, so neither is asked whether it has any.
    """
    if not any(section.pin for section in kind.sections.values()):
        return ()
    return (Element("Parameters", children=declarations.pins(
        unit.variables, kind.sections, kept.variables)),)


def _lists(unit, kind, kept):
    found = ()
    for name, section in kind.sections.items():
        if not section.pin:
            found += declarations.listed(
                [variable for variable in unit.variables
                 if variable.section == name], section, kept.variables)
    return found


def _body(text):
    return Element("MainBody", children=(
        Element("BodyContent", (("xsi:type", "ST"),),
                (Element("ST", text=text),)),))


def _type(type_, kept):
    return Element("DataTypeDecl", (("name", type_.name),),
                   documentation(type_.comment)
                   + (_SPECS[type_.kind](type_, kept),))


def _enumeration(type_, _kept):
    if type_.base is None:
        raise NoForm("the enumeration %s does not say what type it is stored "
                     "as" % type_.name)
    return Element(
        "UserDefinedTypeSpec", (("xsi:type", "EnumTypeWithNamedValueSpec"),),
        tuple(_enumerator(type_, member) for member in type_.members)
        + (Element("BaseType", text=type_.base),))


def _enumerator(type_, member):
    if member.value is None:
        raise NoForm("the name %s of the enumeration %s has no value"
                     % (member.name, type_.name))
    return Element("Enumerator",
                   (("name", member.name), ("value", member.value)),
                   documentation(member.comment))


def _structure(type_, kept):
    members = tuple(
        Element("Member", (("name", member.name),), declared(
            member.comment, (), member.type, member.initial,
            kept.offsets.get(member.name)))
        for member in type_.members)
    return Element(
        "UserDefinedTypeSpec",
        (("xsi:type", "StructTypeSpec"),) + _OVERLAP[type_.kind],
        members + add_data(_offset_type(kept)))


def _offset_type(kept):
    if kept.offset_type in (None, DEFAULT_OFFSETS):
        return ()
    return (Element("smcext:StructTypeSpecAdditionalProperties",
                    (("offsetType", kept.offset_type),)),)


_SPECS = {content.ENUM: _enumeration, content.STRUCT: _structure,
          content.UNION: _structure}
