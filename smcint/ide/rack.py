"""The CPU rack's editor and the option board page, as plain data: where
each is opened from, and what is read in them (SPEC 6.5, 9.1 F103, F104).

A unit of the CPU rack and an option board are added where an engineer
adds them, because the IDE makes more than the one thing: a unit comes
with its I/O ports and its place in the task's list of what to refresh,
an option board with the node its I/O hangs from.

Measured on Sysmac Studio 1.63, in a project for an NX1P2:

- the rack's editor is opened from the project tree, by the first item
  under the second of the first root's items; the option board page by
  the fourth item under the fourth. Other controllers have other items
  there, so what came up is looked at before anything is done in it;
- the editor lists the rack from left to right: the controller, each unit,
  and the end cover, an item each, named by the class it is made from. A
  unit that is inserted goes in after the item chosen, and is then the
  item chosen;
- beside it a table says what the item chosen is, a row for each thing
  said and the value last in the row: its device name first, its model
  second, its unit number fifth;
- the toolbox lists units by model, `NX-OC4633 Ver:1.0`, and makes rows
  only for what is on screen. A model written into the box inside its
  search box leaves the rows of the models that hold the text, and Return
  with a row chosen and focused inserts it.
"""
from smcint.ide.errors import IdeError

CONTROLLER = "NXBusMaster"
UNIT = "NXBusUnit"
END = "NXBusEndCover"

# Where the two are in the tree: the path of places from the first root.
RACK_PATH = (1, 0)
BOARD_PATH = (3, 3)

# The rows of the table beside the rack that are read.
NAME_ROW, MODEL_ROW, NUMBER_ROW = 0, 1, 4

_VERSION = " Ver:"


def item(items, path):
    """The handle of the tree item at this path of places below the first
    root. `items` is the project tree as (handle, path of labels), parents
    first; a tree with no item there gives an error that says so."""
    at = next((index for index, (_handle, labels) in enumerate(items)
               if len(labels) == 1), None)
    for place in path:
        below = _children(items, at) if at is not None else []
        if place >= len(below):
            raise IdeError(
                "the project tree is not laid out as the one smcint "
                "measured: it has no item at the place %s under its first "
                "root" % ", ".join(str(each + 1) for each in path))
        at = below[place]
    return items[at][0]


def _children(items, parent):
    depth = len(items[parent][1])
    found = []
    for index in range(parent + 1, len(items)):
        deep = len(items[index][1])
        if deep <= depth:
            break
        if deep == depth + 1:
            found.append(index)
    return found


def units(rows):
    """How many units the rack holds, or an error for a rack that is not
    a controller, its units and an end cover in that order."""
    names = [row.name for row in rows]
    if names[:1] != [CONTROLLER] or names[-1:] != [END] \
            or any(name != UNIT for name in names[1:-1]):
        raise IdeError("the CPU rack's editor lists %s, which is not a "
                       "controller, its units and an end cover"
                       % (", ".join(names) or "nothing"))
    return len(names) - 2


def board(rows, wanted):
    """The one row of a slot's list for the board the project would name
    `wanted`: the project's name for a board begins with what the list
    calls it. An error that says what the list offers otherwise."""
    hits = [row for row in rows if row.name and wanted.startswith(row.name)]
    if len(hits) != 1:
        raise IdeError(
            "the slot's list has %d boards whose name begins %s, where one "
            "was looked for; it offers: %s"
            % (len(hits), wanted,
               ", ".join(repr(row.name) for row in rows) or "nothing"))
    return hits[0]


def offered(rows, model):
    """The one row of the toolbox that is this model's, or an error that
    says what the toolbox shows instead."""
    hits = [row for row in rows if row.name.startswith(model + _VERSION)]
    if len(hits) != 1:
        raise IdeError(
            "the toolbox shows %d units of the model %s, where one was "
            "looked for; it shows: %s"
            % (len(hits), model,
               ", ".join(row.name for row in rows[:8]) or "nothing"))
    return hits[0]
