"""The rungs of a ladder body as text, for reading (SPEC 4.4).

No command reads this back, so the layout answers to two readers only: a
person or an agent who wants to follow the logic, and a diff that should
show which element of which rung changed. So there is one element a line,
one pin a line under a call, and the wiring is said by structure, not drawn.

Elements that follow one another are in series: power passes through them
top to bottom. Where the wiring forks, each way is a `BRANCH` block, and
`END_BRANCH` is where the ways meet again, at the next element or at the
right rail. That covers every rung whose wiring is series and parallel
only, which a rung can fail to be: then the rung is written net by net, as
`NET a -> b` blocks, each holding what sits between two nodes.

Whatever the reader of the body could not make sense of, or could not
show, is still a line here, under a `?`, and is handed back by name for the
export's record (SPEC D7).
"""
from collections import defaultdict
from dataclasses import dataclass

from smcint.project import ladder
from smcint.sync.lines import COMMENT, INDENT, unix

BRANCH = "BRANCH"
END_BRANCH = "END_BRANCH"
POWER = "<power>"
NOT_UNDERSTOOD = "?"

_SYMBOLS = {ladder.NEGATED: "/", ladder.RISING: "P", ladder.FALLING: "N",
            ladder.SET: "S", ladder.RESET: "R"}


@dataclass(frozen=True)
class _Series:
    parts: tuple


@dataclass(frozen=True)
class _Parallel:
    branches: tuple


@dataclass
class _Edge:
    """What sits between two nets: an element, or elements already put
    together in series and parallel."""

    source: int
    target: int
    tree: object


def render(rungs):
    """The lines for these rungs, and what in them was not understood."""
    out, problems = [], []
    for number, rung in enumerate(rungs):
        out.append("")
        out.extend(_rung(number, rung))
        problems.extend("rung %d: %s" % (number, problem)
                        for problem in _problems(rung))
    return out, problems


def _problems(rung):
    found = ["%s is not understood" % item for item in rung.extra]
    for element in rung.elements:
        if element.kind == ladder.UNKNOWN:
            found.append("an element of type %s is not understood"
                         % element.name)
        found.extend("%s of %s is not understood" % (item, _title(element))
                     for item in element.extra)
        found.extend("%s: %s" % (_title(element), note)
                     for note in element.notes)
    return found


def _rung(number, rung):
    out = [("RUNG %d %s" % (number, rung.label)).rstrip()]
    body = [COMMENT + (" " + line if line else "")
            for line in _lines(rung.comment)]
    body.extend("%s %s" % (NOT_UNDERSTOOD, item) for item in rung.extra)
    edges = _reduced(rung)
    if len(edges) == 1 and (edges[0].source, edges[0].target) \
            == (ladder.LEFT, rung.right):
        body.extend(_tree(edges[0].tree))
    else:
        for edge in edges:
            body.append("NET %s -> %s" % (_node(edge.source, rung),
                                          _node(edge.target, rung)))
            body.extend(INDENT + line for line in _tree(edge.tree))
    return out + [INDENT + line if line else line for line in body]


def _node(net, rung):
    if net == ladder.LEFT:
        return "left"
    return "right" if net == rung.right else "n%d" % net


def _reduced(rung):
    """The rung's elements, put together in series and in parallel as far
    as its wiring is that: one edge from rail to rail when all of it is."""
    edges = [_Edge(element.source, element.target, element)
             for element in rung.elements]
    while _join_parallel(edges) or _join_series(edges, rung):
        pass
    return sorted(edges, key=lambda edge: _place(edge.tree))


def _join_parallel(edges):
    """Make one edge of each group that shares both ends. Was any made?"""
    groups = defaultdict(list)
    for edge in edges:
        groups[edge.source, edge.target].append(edge)
    joined = False
    for (source, target), group in groups.items():
        if len(group) > 1 and source != target:
            branches = sorted((branch for edge in group
                               for branch in _branches(edge.tree)),
                              key=_place)
            for edge in group:
                edges.remove(edge)
            edges.append(_Edge(source, target, _Parallel(tuple(branches))))
            joined = True
    return joined


def _join_series(edges, rung):
    """Make one edge of two that meet at a net nothing else touches."""
    arriving, leaving = defaultdict(list), defaultdict(list)
    for edge in edges:
        arriving[edge.target].append(edge)
        leaving[edge.source].append(edge)
    for net in list(arriving):
        if net in (ladder.LEFT, rung.right) or len(arriving[net]) != 1 \
                or len(leaving[net]) != 1:
            continue
        first, second = arriving[net][0], leaving[net][0]
        if first is second:
            continue
        edges.remove(first)
        edges.remove(second)
        edges.append(_Edge(first.source, second.target, _Series(
            _parts(first.tree) + _parts(second.tree))))
        return True
    return False


def _branches(tree):
    return tree.branches if isinstance(tree, _Parallel) else (tree,)


def _parts(tree):
    return tree.parts if isinstance(tree, _Series) else (tree,)


def _place(tree):
    """Where a tree starts on the drawing: its topmost, leftmost element."""
    if isinstance(tree, _Series):
        return min(_place(part) for part in tree.parts)
    if isinstance(tree, _Parallel):
        return min(_place(branch) for branch in tree.branches)
    return tree.place


def _tree(tree):
    if isinstance(tree, _Series):
        return [line for part in tree.parts for line in _tree(part)]
    if isinstance(tree, _Parallel):
        out = []
        for branch in tree.branches:
            out.append(BRANCH)
            out.extend(INDENT + line for line in _tree(branch))
        return out + [END_BRANCH]
    return _element(tree)


def _element(element):
    out = [_title(element)]
    inner = [COMMENT + " " + line for line in _lines(element.comment)]
    inner.extend(_pin(pin) for pin in element.pins)
    inner.extend(_lines(element.text))
    inner.extend("%s %s" % (NOT_UNDERSTOOD, item)
                 for item in element.extra + element.notes)
    return out + [INDENT + line if line else line for line in inner]


def _title(element):
    """The line an element opens with, which is all of a contact or coil."""
    marks = "".join(_SYMBOLS[mark] for mark in element.marks) or " "
    words = {
        ladder.CONTACT: ["|%s|" % marks, element.name],
        ladder.COIL: ["(%s)" % marks, element.name],
        ladder.FUNCTION: ["[F]", element.name],
        ladder.FUNCTION_BLOCK: ["[FB]", element.name, element.instance],
        ladder.INLINE: ["[ST]"],
        ladder.JUMP: ["[JUMP]", element.name],
        ladder.UNKNOWN: ["[%s]" % NOT_UNDERSTOOD, element.name],
    }[element.kind]
    words.extend("[%s]" % flag for flag in element.flags)
    return " ".join(word for word in words if word)


def _pin(pin):
    words = [pin.name, "=>" if pin.output else ":=",
             POWER if pin.value is None else pin.value]
    words.extend("[%s]" % flag for flag in pin.flags)
    return " ".join(word for word in words if word)


def _lines(text):
    """A comment or an inline body as lines, less the line ends it closes
    with: the project holds its own, and the file has one kind."""
    return unix(text).rstrip("\n").split("\n") if text.strip() else []
