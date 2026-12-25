"""Which tree item a label means, and whether a confirmation names it.

The three parts of the rule that keeps a deletion from hitting anything but
the unit it was asked for (SPEC D11): only an item that sits where units
sit can be meant at all, the label has to be one of those and no more, and
the IDE's question has to list that label and no other before it is
answered Yes.
"""
from smcint.ide import texts
from smcint.ide.errors import IdeError

_LISTED = " - "

# Where the units are in the project tree, by position and not by what the
# folders are called in a display language. The tree has two roots, the
# second for programming; that one has three children, the first of which
# holds one folder for each kind of unit. Measured on Sysmac Studio 1.63.
_ROOTS = 2
_PROGRAMMING = 1
_PARTS_OF_PROGRAMMING = 3
_UNITS = 0
_KINDS_OF_UNIT = 3


def clean(label):
    """A tree label without the padding the IDE ends every one with (SPEC
    9.1 F24)."""
    return label.rstrip(" ")


def units(items):
    """The tree items that are units, as (handle, path).

    `items` is the whole tree, parents first. Everything else in it has a
    label too, and the IDE asks about an axis, a task or a network node in
    the same words as about a unit, so the question cannot tell them
    apart: where the item sits has to. A program that a task runs is
    listed again under its task; that second item is not the unit. A tree
    that is not laid out as measured holds no place known to be a unit's,
    and then nothing in it is one.
    """
    roots = [index for index, (_handle, path) in enumerate(items)
             if len(path) == 1]
    _laid_out(len(roots) == _ROOTS, "%d roots" % len(roots))
    parts = _children(items, roots[_PROGRAMMING])
    _laid_out(len(parts) == _PARTS_OF_PROGRAMMING,
              "%d items under its second root" % len(parts))
    kinds = _children(items, parts[_UNITS])
    _laid_out(len(kinds) == _KINDS_OF_UNIT,
              "%d folders where the kinds of unit are" % len(kinds))
    return [items[unit] for kind in kinds
            for unit in _children(items, kind)]


def _children(items, parent):
    """The places in `items` of the items directly under the one at
    `parent`."""
    depth = len(items[parent][1])
    found = []
    for index in range(parent + 1, len(items)):
        deep = len(items[index][1])
        if deep <= depth:
            break
        if deep == depth + 1:
            found.append(index)
    return found


def _laid_out(as_measured, found):
    if not as_measured:
        raise IdeError(
            "the project tree is not laid out as the one that was measured "
            "(it has %s), so no item of it is known to be a unit and "
            "nothing was selected" % found)


def matching(items, label):
    """The items whose label is exactly this one, as (handle, path).

    Exactly: `Motor` is not `Motor2`, and `FC_Clamp` is not the unit the
    tree calls `FC_Clamp {Demo\\Math}`.
    """
    return [(handle, path) for handle, path in items if path[-1] == label]


def listed(text):
    """The question a confirmation asks, and the things it lists below."""
    lines = texts.plain(text).split("\n")
    names = [line[len(_LISTED):] for line in lines
             if line.startswith(_LISTED)]
    question = "\n".join(line for line in lines
                         if not line.startswith(_LISTED))
    return texts.plain(question), names


def confirms(text, label):
    """Does this text ask to delete exactly this item and nothing else?

    The question must be the IDE's delete question, whole, and the list
    under it must be this one label. A list is compared, never searched: a
    text that names `Motor2`, or `Motor` and something more, does not
    confirm `Motor`.
    """
    question, names = listed(text)
    return (texts.meaning_of(question) == texts.DELETE_QUESTION
            and names == [label])
