"""The files the compiler is given, written as the IDE writes its own
(SPEC 6.4, 9.1 F51 to F55).

Four kinds, each a function of what the text says and of nothing an IDE
build left behind (SPEC D8):

- the type file: every data type, in an order where each comes after the
  types it is made of, because the compiler reads once from the top;
- a signature for every function block and function: its pins, which is
  all another unit needs of it;
- a declaration file for one unit: all its variables;
- a body file for one unit: its Structured Text in a wrapper that names
  the unit and its namespaces.

The wrapper and the declaration file both have lines that are no line of
the `.st`, so each of the two functions also says which of its lines is
which of the unit's: that is how a line the compiler reports is found in
the text.
"""
from dataclasses import dataclass
from itertools import groupby

from smcint.check import literals, names as naming
from smcint.check.errors import Unwritten
from smcint.sync import content
from smcint.sync.content import NAMESPACE_SEPARATOR

EOL = "\r\n"
INDENT = "    "
SYSTEM = "MODULE NX END_MODULE {USING<\\\\NX>}"
UNDIVIDED = "{a<_n_o_t_d_i_v_i_d_e_d_!_>}"
EXTERNAL = "VAR_EXTERNAL"
# The two pins the IDE puts into a function's table, and into some function
# blocks' (SPEC 9.1 F35). Its files for the compiler declare neither.
ENABLE = ("en", "eno")

_DECLARATION_HEAD = (
    "VAR", "    _dmmy : BOOL;", "END_VAR",
    "__VAR_SYSTEM CONSTANT", "    P_On : BOOL;", "    P_Off : BOOL;",
    "    P_CY : BOOL;", "    P_First_RunMode : BOOL;",
    "    P_First_Run : BOOL;", "__END_VAR",
    "__VAR_SYSTEM", "    P_PRGER : BOOL;", "__END_VAR")
_DECLARATION_TAIL = (
    "END_INTERFACE", "MODULE NX", "TYPE", " _dummy4 : (_dummydummy4 := 4);",
    "END_TYPE", "END_MODULE", "")
_NO_TYPES = (
    "TYPE", "    _dummyStruct : STRUCT", "        _dummyBool : BOOL;",
    "    END_STRUCT;", "END_TYPE")
_CLOSERS = {content.STRUCT: "END_STRUCT;", content.UNION: "END_UNION;"}
_KIND_ORDER = (content.ENUM, content.UNION, content.STRUCT)


@dataclass(frozen=True)
class Written:
    """A file's text, and for each of its lines that stands for something
    of the text tree, what: a variable's or a type's name by line number.
    `first` is the line the unit's body begins on, in a body file."""

    text: str
    lines: dict
    first: int | None = None


def output(directive, path):
    return "{SET<OUTPUT-%s-FILE=%s>}" % (directive, path)


def imported(path):
    return "{IMPORT<%s>}" % path


def types_file(types, names, head):
    """The data types. `head` is the lines that say where the compiled
    library goes and what it is built on."""
    out = list(head) + [SYSTEM]
    lines = {}
    for _kind, group in groupby(in_order(types), key=lambda t: t.kind):
        opened = None
        for type_ in group:
            opened = _block(out, opened, _modules(type_.namespace))
            for row, member in _type(type_, names):
                lines[len(out) + 1] = (content.qualified(
                    type_.namespace, type_.name), member)
                out.append(INDENT * (len(opened) + 2) + row)
        _block(out, opened, None)
    if not types:
        out.extend(_NO_TYPES)
    return Written(EOL.join(out) + EOL, lines)


def _block(out, opened, wanted):
    """Close the block of types that is open and open the one wanted, in
    the namespace the next type is in; either can be None for no block.
    A namespace both share stays open, and types that follow each other
    in one namespace share a block: that is how the IDE lays them out."""
    if opened == wanted:
        return opened
    shared = 0
    if opened is not None:
        out.append(INDENT * (len(opened) + 1) + "END_TYPE")
        while (wanted is not None and shared < min(len(opened), len(wanted))
               and opened[shared] == wanted[shared]):
            shared += 1
        out.extend(INDENT * (level + 1) + "END_MODULE"
                   for level in reversed(range(shared, len(opened))))
    if wanted is not None:
        out.extend(INDENT * (level + 1) + "MODULE " + wanted[level]
                   for level in range(shared, len(wanted)))
        out.append(INDENT * (len(wanted) + 1) + "TYPE")
    return wanted


def in_order(types):
    """The types, each after those it is made of.

    First as the IDE lists them (SPEC 9.1 F53): enumerations, then unions,
    both in the order of the text; then the structures another structure
    is made of, then the other structures, last one first. That has been
    seen to be enough where a structure holds structures that hold none.
    Then whatever still needs a later type is moved behind it. Types that
    need each other cannot be ordered, and are left for the compiler to
    refuse.
    """
    by_kind = {kind: [type_ for type_ in types if type_.kind == kind]
               for kind in _KIND_ORDER}
    listed = (by_kind[content.ENUM] + by_kind[content.UNION]
              + _parts_first(by_kind[content.STRUCT][::-1]))
    known = {_key(type_) for type_ in listed}
    return _each_after(listed, _key, lambda type_: _needs(type_, known))


def users_last(callables, names):
    """Function blocks and functions, as `(unit, source)` pairs, each
    after those its pins are instances of: the compiler reads their pins
    in the order it is given them, as it reads the types."""
    def key(pair):
        return content.key(content.qualified(pair[0].namespace,
                                             pair[0].name))
    known = {key(pair) for pair in callables}
    return _each_after(
        list(callables), key, lambda pair: {
            content.key(naming.split(variable.type)[1])
            for variable in _pins(pair[0])} & known - {key(pair)})


def _each_after(items, key, needs):
    """The items in their order, but for one that needs a later one: it
    waits for that one."""
    waiting, placed, done = list(items), [], set()
    while waiting:
        ready = next((item for item in waiting
                      if set(needs(item)) <= done), waiting[0])
        waiting.remove(ready)
        placed.append(ready)
        done.add(key(ready))
    return placed


def _parts_first(structures):
    """The structures that are a member of another, in the order they are
    first needed, and then the rest."""
    by_key = {_key(type_): type_ for type_ in structures}
    parts = []
    for type_ in structures:
        parts.extend(by_key[key]
                     for key in reversed(_needs(type_, set(by_key)))
                     if by_key[key] not in parts)
    return parts + [type_ for type_ in structures if type_ not in parts]


def signature(unit, names):
    """What another unit needs to know of this one: its name and pins."""
    modules = _modules(unit.namespace)
    out = [SYSTEM] + _opened(modules, 0) + ["", _header(unit, names)]
    for header, run in groupby(_pins(unit), key=_section):
        out.append(INDENT + header)
        out.extend(INDENT * 2 + "%s : %s;" % (
            variable.name, names.rooted(variable.type, variable.edge))
            for variable in run)
        out.append(INDENT + "END_VAR")
    out.append("END_" + unit.keyword)
    return EOL.join(out + _closed(modules, 0) + ["", ""])


def declaration(unit, stem, names, library, renamed=None,
                structures=literals.Structures()):
    """Every variable of one unit, as an interface the body file includes.

    `renamed` is the controller's instructions that the IDE declares under
    another name than the text has (smcint/check/library.py); `structures`
    the data types, for the initial value of a structure.
    """
    out = [imported(library), SYSTEM, "INTERFACE " + stem]
    out.extend(_DECLARATION_HEAD)
    lines = {}
    for header, run in groupby(_declared(unit), key=_section):
        out.append(header)
        for variable in run:
            lines[len(out) + 1] = variable.name
            out.append(INDENT + _variable(variable, names, renamed or {},
                                          structures))
        out.append("END_VAR")
    out.extend(_DECLARATION_TAIL)
    return Written(EOL.join(out) + EOL, lines)


def body(unit, stem, names, include, pad=0):
    """One unit's Structured Text in the wrapper the compiler wants.

    `pad` is a number of blank lines put before the text. The compiler
    names a line of the included declaration file by its number alone, so
    the text is moved below every such number for the two to be told
    apart (SPEC 9.1 F56).
    """
    modules = _modules(unit.namespace)
    out = ["{INCLUDE<%s>}" % include]
    out.extend(_using(unit.using))
    out.extend(_opened(modules, 0))
    out.extend([_header(unit, names), INDENT + "IMP %s;" % stem, ""])
    out.extend([""] * pad)
    out.append("{BEGIN<ST>}")
    first = len(out) + 1
    out.extend(content_lines(unit.body))
    out.extend(["{END<ST>}", "END_" + unit.keyword])
    out.extend(_closed(modules, 0))
    return Written(EOL.join(out) + EOL, {}, first)


def content_lines(text):
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _modules(namespace):
    return [part for part in namespace.split(NAMESPACE_SEPARATOR) if part]


def _opened(modules, depth):
    return [INDENT * (depth + level) + "MODULE " + name
            for level, name in enumerate(modules)]


def _closed(modules, depth):
    return [INDENT * (depth + level) + "END_MODULE"
            for level in reversed(range(len(modules)))]


def _using(imported_namespaces):
    """The line that opens a body file: the namespaces the unit imports,
    each declared empty so that importing it is no error, and the
    controller's own."""
    if not imported_namespaces:
        return [SYSTEM]
    declared = "".join(
        "".join("MODULE %s   " % part for part in _modules(namespace))
        + "END_MODULE " * len(_modules(namespace))
        for namespace in imported_namespaces)
    used = "".join("{USING<%s%s>}" % (naming.ROOT, namespace)
                   for namespace in imported_namespaces)
    return [declared + "MODULE NX END_MODULE " + used, "{USING<\\\\NX>}"]


def _header(unit, names):
    header = "%s %s %s" % (unit.keyword, UNDIVIDED, unit.name)
    if unit.returns is None:
        return header
    if names.owns(unit.returns):
        raise Unwritten("the function %s returns %s, a type of the "
                        "project's own, and how the IDE writes that for "
                        "the compiler has not been seen"
                        % (unit.name, unit.returns))
    return header + " : " + unit.returns


def _section(variable):
    return " ".join([variable.section] + ["RETAIN"] * variable.retain
                    + ["CONSTANT"] * variable.constant)


def _own(unit):
    """The unit's variables, less the two the IDE keeps for itself."""
    return [variable for variable in unit.variables
            if content.key(variable.name) not in ENABLE]


def _pins(unit):
    return [variable for variable in _own(unit)
            if variable.section in content.PINS]


def _declared(unit):
    """The variables in the order the IDE declares them: the external
    ones, constants first; the pins as the text has them; then the unit's
    own, retained, constant, and the rest."""
    variables = _own(unit)
    external = [v for v in variables if v.section == EXTERNAL]
    internal = [v for v in variables
                if v.section != EXTERNAL and v.section not in content.PINS]
    return (sorted(external, key=lambda v: not v.constant) + _pins(unit)
            + sorted(internal, key=lambda v: (not v.retain, not v.constant)))


def _variable(variable, names, renamed, structures):
    if variable.address is not None:
        raise Unwritten("the variable %s has an address, and how the IDE "
                        "writes one for the compiler in a unit has not "
                        "been seen" % variable.name)
    line = "%s : %s" % (variable.name, names.written(
        _declared_as(variable, names, renamed), variable.edge))
    if variable.initial is not None and variable.section != EXTERNAL:
        line += " := " + literals.typed(variable.initial, variable.type,
                                        structures)
    return line + ";"


def _declared_as(variable, names, renamed):
    """The variable's type under the name the IDE declares it by: an
    instruction the controller has in two versions goes by the later
    one's name where that was seen (smcint/check/library.py)."""
    bounds, base = naming.split(variable.type)
    if names.owns(base) or content.key(base) not in renamed:
        return variable.type
    later = renamed[content.key(base)]
    if later is None:
        raise Unwritten("the variable %s is a %s, an instruction the "
                        "controller has in two versions, and which of "
                        "them the IDE declares has not been seen for this "
                        "controller" % (variable.name, base))
    return later if bounds is None else "ARRAY[%s] OF %s" % (bounds, later)


def _type(type_, names):
    """The lines of one type and, for each, the member it declares."""
    if type_.kind == content.ENUM:
        listed = ",".join(
            member.name + ("" if member.value is None
                           else " := " + member.value)
            for member in type_.members)
        return [("%s : (%s);" % (type_.name, listed), None)]
    rows = [("%s : %s" % (type_.name, type_.kind), None)]
    rows.extend((INDENT + "%s : %s;" % (member.name,
                                         names.rooted(member.type)),
                 member.name) for member in type_.members)
    return rows + [(_CLOSERS[type_.kind], None)]


def _key(type_):
    return content.key(content.qualified(type_.namespace, type_.name))


def _needs(type_, known):
    """The project's own types this one is made of, in member order."""
    needed = [content.key(naming.split(member.type)[1])
              for member in type_.members if member.type is not None]
    return [key for key in dict.fromkeys(needed)
            if key in known and key != _key(type_)]
