"""Settings as text (SPEC 4.4): tasks and libraries, for reading; an
EtherCAT slave, an axis and an axes group, also read back.

One layout for all of them, since all of them are names with values: a
heading, then `name = value` a line, and what belongs to a name indented
under it. A value is what the project holds, on one line, so a parameter
that changes is one line of a diff and nothing in it was converted. A value
that a line could not hold as it is (one that is not printable, or has
spaces at an end, or opens with a quote) is written as a JSON string, and
so is read back.

A node its reader could not make sense of is a line under `?`, and is
handed back by name for the export's record (SPEC D7). Read back, it is the
same node, and it is never a value: there is none to compare or write.

A file that is read back says only what it means to change. A line it has
is that value; a name it leaves out keeps the value the project has. So
`Settings.changes` is about the lines the file has and no other. It is
about every one of them, though: a line with no value is a group's heading
if the project has it so, and anything else it may be is a value somebody
wrote another way than `name = value`, which would be passed over in
silence if only the lines with a value were compared.
"""
import json
from dataclasses import dataclass, replace

from smcint.project.settings import Node
from smcint.sync.errors import TextError
from smcint.sync.lines import EOL, INDENT, unix

NOT_UNDERSTOOD = "?"
# The first line of a file `export` writes for reading only.
FOR_READING = ("// Written by smcint export for reading only: no command "
               "reads this file back.")
# The first line of a settings file that compare and import read. A
# settings file that opens with FOR_READING was written by an export that
# did not read them.
READ_BACK = ("// Written by smcint export: compare and import read this file "
             "back, and a line left out keeps the project's value.")
# The first line of a ladder unit's file. One that opens with FOR_READING
# was written by an export from before the boxes were read back, and is
# read the same.
LADDER_READ_BACK = ("// Written by smcint export: compare and import read "
                    "back the variables and the text under each [ST], and "
                    "refuse any other change.")
HEADING = "heading"
_SEPARATOR = " ="


def render(heading, nodes):
    """The lines for one heading and its nodes, and what was not read."""
    out, problems = [heading], []
    for node in nodes:
        _node(node, 1, out, problems)
    return out, problems


@dataclass(frozen=True)
class Settings:
    """One slave, axis or axes group: its heading's keyword and name, and
    its nodes."""

    keyword: str
    name: str
    nodes: tuple

    def changes(self, said):
        """(place, the project's value, the file's value) for each line
        the file `said` has otherwise than this, a place being what
        `places` keys a node by. A value is None where there is none: for
        the file, a line that gives no value; for the project, a line
        that gives none or a place it does not have. A heading that names
        another thing is the place HEADING."""
        found = []
        if (self.keyword, self.name) != (said.keyword, said.name):
            found.append((HEADING, "%s %s" % (self.keyword, self.name),
                          "%s %s" % (said.keyword, said.name)))
        held = {place: NOT_UNDERSTOOD if node.problem is not None
                else node.value for place, node in _placed(self.nodes)}
        for place, node in _placed(said.nodes):
            if node.problem is not None:
                continue
            if place not in held or held[place] != node.value:
                found.append((place, held.get(place), node.value))
        return found

    def differing(self, said):
        """The names of what `said` changes."""
        return [name_of(place) for place, _old, _new in self.changes(said)]


def name_of(place):
    """What a report calls a place: its path, and which of the same path
    it is when there is more than one."""
    if place == HEADING:
        return HEADING
    path, occurrence = place
    name = "/".join(path)
    return name if occurrence == 0 else "%s#%d" % (name, occurrence + 1)


def places(nodes):
    """{place: node} for every node that holds a value or was not
    understood, a place being its path of names and which one of that path
    it is, counted from 0 among all the nodes of that path."""
    return {place: node for place, node in _placed(nodes)
            if node.value is not None or node.problem is not None}


def _placed(nodes):
    seen = {}
    stack = [((), node) for node in reversed(nodes)]
    while stack:
        above, node = stack.pop()
        path = above + (node.name,)
        occurrence = seen.get(path, 0)
        seen[path] = occurrence + 1
        yield (path, occurrence), node
        stack.extend((path, child) for child in reversed(node.children))


def render_settings(settings):
    lines, _problems = render("%s %s" % (settings.keyword, settings.name),
                              settings.nodes)
    return EOL.join([READ_BACK] + lines) + EOL


def parse_settings(text):
    """A settings file, read back. Comment lines and blank ones are
    skipped; the heading is the first other line."""
    lines = [(number, line) for number, line
             in enumerate(unix(text).split("\n"), 1)
             if line.strip() and not line.lstrip().startswith("//")]
    if not lines:
        raise TextError(1, "the file has no heading")
    number, heading = lines[0]
    keyword, _space, name = heading.partition(" ")
    if heading[:1].isspace() or not name.strip():
        raise TextError(number, "the first line is the heading, a keyword "
                        "and a name, and this one is %r" % heading)
    return Settings(keyword, name.strip(), _tree(lines[1:]))


def _tree(lines):
    """The nodes of indented lines. Each is made once the lines under it
    are, last read first, so nothing here recurses."""
    made, top = [], []
    open_ = [top]
    for number, line in lines:
        depth, rest = _depth(number, line)
        if depth > len(open_):
            raise TextError(number, "the line is indented deeper than the "
                            "one above it allows")
        del open_[depth:]
        children = []
        open_[-1].append(len(made))
        made.append((_parsed(number, rest), children))
        open_.append(children)
    built = [None] * len(made)
    for place in range(len(made) - 1, -1, -1):
        node, children = made[place]
        built[place] = replace(node, children=tuple(
            built[child] for child in children))
    return tuple(built[child] for child in top)


def _depth(number, line):
    stripped = line.lstrip(" ")
    spaces = len(line) - len(stripped)
    if spaces % len(INDENT) or stripped[:1].isspace() or not spaces:
        raise TextError(number, "a line under the heading is indented by "
                        "%d spaces a level, and this one is not"
                        % len(INDENT))
    return spaces // len(INDENT), stripped.rstrip()


def _parsed(number, rest):
    if rest.startswith(NOT_UNDERSTOOD + " "):
        name, _colon, problem = rest[2:].partition(": ")
        return Node(name, problem=problem)
    name, separator, value = rest.partition(_SEPARATOR)
    if not separator:
        return Node(rest)
    if value and not value.startswith(" "):
        return Node(rest)
    return Node(name, _value(number, value[1:]))


def _value(number, value):
    if not value.startswith('"'):
        return value
    try:
        decoded = json.loads(value)
    except ValueError as exc:
        raise TextError(number, "a value that opens with a quote is a JSON "
                        "string, and this one is not: %s" % exc) from exc
    if not isinstance(decoded, str):
        raise TextError(number, "a value that opens with a quote is a JSON "
                        "string, and this one is not")
    return decoded


def _node(node, depth, out, problems):
    out.append(INDENT * depth + _line(node))
    if node.problem is not None:
        problems.append("%s: %s" % (node.name, node.problem))
    for child in node.children:
        _node(child, depth + 1, out, problems)


def _line(node):
    if node.problem is not None:
        return "%s %s: %s" % (NOT_UNDERSTOOD, node.name, node.problem)
    if node.value is None:
        return node.name
    if node.value == "":
        return node.name + _SEPARATOR
    return "%s%s %s" % (node.name, _SEPARATOR, _one_line(node.value))


def _one_line(value):
    """The value as it is, unless the line could not give it back so."""
    if value.isprintable() and value == value.strip() \
            and not value.startswith('"'):
        return value
    return json.dumps(value, ensure_ascii=False)
