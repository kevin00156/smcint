"""A unit file and `Global Variables.st`, written and read (SPEC 4.4).

A unit file is unit pragmas, the header line, variable sections, the
separator, and then the body exactly as the project holds it. The global
variable file is variable sections and nothing else.

A section is opened for every run of variables that share a keyword and its
RETAIN and CONSTANT words, in the order the table lists them. The file keeps
the table's order, so a section comes back as often as the table goes back to
it. Which of that order counts as content is smcint/sync/content.py's to say.
"""
import re
from itertools import groupby

from smcint.sync import content, lines
from smcint.sync.errors import TextError
from smcint.sync.lines import EOL, INDENT

SEPARATOR = "// === IMPLEMENTATION ==="
END_SECTION = "END_VAR"
RETAIN = "RETAIN"
CONSTANT = "CONSTANT"

NAMESPACE = "namespace"
USING = "using"
USING_SEPARATOR = ";"
PUBLISH = "publish"
EDGE = "edge"

_HEADER = re.compile(r"\s*(PROGRAM|FUNCTION_BLOCK|FUNCTION)\s+([^\s:]+)"
                     r"\s*(?::\s*(\S.*?))?\s*$")
_SECTION = re.compile(r"\s*(VAR[A-Z_]*)((?:\s+(?:RETAIN|CONSTANT))*)\s*$")


def render_unit(unit):
    head = declaration_lines(unit) + [SEPARATOR]
    return EOL.join(head) + EOL + unit.body


def declaration_lines(unit):
    """A unit's pragmas, header line and variable sections.

    The rendering of a ladder unit opens with the same lines
    (smcint/sync/laddertext.py), so that a declaration reads one way in
    every file of the text tree.
    """
    head = []
    if unit.namespace:
        head.append(lines.pragma(NAMESPACE, unit.namespace))
    if unit.using:
        head.append(lines.pragma(USING, USING_SEPARATOR.join(unit.using)))
    head.append(unit.keyword + " " + unit.name
                + ("" if unit.returns is None else " : " + unit.returns))
    head.extend(_sections(unit.variables))
    return head


def parse_unit(text):
    declaration, body = _split(text)
    reader = lines.Reader(declaration)
    pragmas = lines.read_pragmas(reader, {NAMESPACE, USING})
    keyword, name, returns = _read_header(reader)
    return content.Unit(
        keyword=keyword, name=name, returns=returns,
        namespace=pragmas.get(NAMESPACE, ""),
        using=tuple(part.strip() for part
                    in pragmas.get(USING, "").split(USING_SEPARATOR)
                    if part.strip()),
        variables=_read_sections(reader),
        body=body.replace("\n", EOL))


def render_globals(table):
    return "".join(line + EOL for line in _sections(table.variables))


def parse_globals(text):
    return content.Globals(_read_sections(lines.Reader(text)))


def _sections(variables):
    out = []
    for header, run in groupby(variables, key=_section_header):
        out.append(header)
        for variable in run:
            out.extend(INDENT + line for line in _variable(variable))
        out.append(END_SECTION)
    return out


def _section_header(variable):
    return " ".join([variable.section]
                    + [RETAIN] * variable.retain
                    + [CONSTANT] * variable.constant)


def _variable(variable):
    out = [lines.pragma(key, value)
           for key, value in ((PUBLISH, variable.publish),
                              (EDGE, variable.edge)) if value is not None]
    out.append(lines.declaration(
        variable.name, variable.type, address=variable.address,
        initial=variable.initial, comment=variable.comment))
    return out


def lines_before_body(text):
    """How many lines of a unit file come before its body: the number of
    the first separator's line. None for a text with no separator.

    The body's line N is the file's line N after that, which is how a line
    the IDE reports in a body is found in the file (SPEC 4.3).
    """
    for number, row in enumerate(lines.unix(text).split("\n"), start=1):
        if row.rstrip() == SEPARATOR:
            return number
    return None


def _split(text):
    """The declaration and the body, either side of the first separator."""
    rows = lines.unix(text).split("\n")
    before = lines_before_body(text)
    if before is None:
        raise TextError(len(rows), "there is no '%s' line" % SEPARATOR)
    return "\n".join(rows[:before - 1]), "\n".join(rows[before:])


def _read_header(reader):
    line = reader.next()
    match = _HEADER.match(line or "")
    if match is None:
        raise reader.fail("expected PROGRAM, FUNCTION_BLOCK or FUNCTION and "
                          "a name")
    keyword, name, returns = match.groups()
    if (returns is None) == (keyword == content.FUNCTION):
        raise reader.fail("a FUNCTION names its return type after ' : ', "
                          "and nothing else does")
    return keyword, name, returns


def _read_sections(reader):
    variables = []
    while (line := reader.next()) is not None:
        match = _SECTION.match(line)
        if match is None:
            raise reader.fail("expected a VAR section, found: %s"
                              % line.strip())
        words = match.group(2).split()
        variables.extend(_read_section(
            reader, section=match.group(1), retain=RETAIN in words,
            constant=CONSTANT in words))
    return tuple(variables)


def _read_section(reader, **header):
    variables = []
    while True:
        pragmas = lines.read_pragmas(reader, {PUBLISH, EDGE})
        line = reader.next()
        if line is None:
            raise reader.fail("the section is not closed by %s" % END_SECTION)
        if line.strip() == END_SECTION:
            return _closed(reader, pragmas, variables)
        variables.append(content.Variable(
            publish=pragmas.get(PUBLISH) or None,
            edge=pragmas.get(EDGE) or None,
            **lines.read_declaration(line, reader), **header))


def _closed(reader, pragmas, variables):
    if pragmas:
        raise reader.fail("a pragma stands above a variable, and none "
                          "follows this one")
    return variables
