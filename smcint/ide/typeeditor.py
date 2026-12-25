"""The data type editor, as plain data, and what may be deleted in it
(SPEC D11, 9.1 F67, F69).

A data type whose text is gone cannot be taken out of an open project by
the IDE's import, which leaves alone what its file does not name. It can be
deleted where an engineer deletes it: its row in the data type editor,
selected, and Edit > Delete.

The IDE asks nothing before it deletes a type, and its Edit > Delete acts
on whatever has the keyboard focus. So everything that a confirmation
would have said is checked here before the menu is touched: there is one
row of that name that is a type's own, it is the selected one and no other
is, and the focus is on it. Afterwards the types the editor shows have to
be the ones it showed, less that one.

Measured on Sysmac Studio 1.63:

- the editor is opened from the project tree, by the item that is the
  first of two under the second of the three parts of the tree's second
  root (the units are under the first part, smcint/ide/deletion.py);
- it has three tabs, for structures, unions and enumerations in that
  order, and only the tab that is showing has rows;
- a row is a type's own or one of its members', both in one list, the
  members after their type. A type's row shows the control that folds its
  members away; a member's row has that control too, off screen;
- the list makes rows only for what is on screen, some twenty of them: of
  forty structures the editor gave the first six. So a tab is read a page
  at a time from its top, and a row is selected when it has scrolled into
  the page;
- above the tabs the editor says which namespace it is showing: a row of
  buttons, one for the root and one more for each level below it, and a
  text box beside them. With one button and an empty box it shows the
  root, and that is the only state it was ever seen in: no project with a
  type in a namespace was opened. So the editor is worked in only in that
  state, and what it then lists is taken to be what a name without a
  namespace means. Two rows of one name in one tab are two types, and a
  name that fits two is not deleted;
- when a type has been deleted the IDE selects the row above where it
  was, a member of the type before it. A row stays selected to the IDE
  when it scrolls out of the list, where nothing shows it any more, and
  Edit > Delete with a type's row and such a row selected deletes nothing
  and says that the selection is not one type. So whenever a tab is read
  through, every row found selected is taken out of the selection as its
  page comes by; a tab is read through before anything is deleted in it
  and after every deletion, so nothing is selected out of sight when a
  type's row is. The sentence is one the helper knows all the same, for
  the selection it did not get to see.
"""
from dataclasses import dataclass, field

from smcint.ide.errors import IdeError

TABS = 3

_ROOTS = 2
_PROGRAMMING = 1
_PARTS_OF_PROGRAMMING = 3
_DATA = 1
_KINDS_OF_DATA = 2
_TYPES = 0


@dataclass(frozen=True)
class Row:
    """One row of the showing tab. `heads` says it is a type's own row."""

    name: str
    heads: bool
    selected: bool = False
    focused: bool = False
    handle: object = field(default=None, compare=False, repr=False)


def item(items):
    """The tree item that opens the editor: its handle.

    `items` is the project tree as (handle, path of labels), parents
    first. It is found by where it is, as the units are, and a tree that
    is not laid out as the one measured gives nothing.
    """
    roots = [index for index, (_handle, path) in enumerate(items)
             if len(path) == 1]
    _laid_out(len(roots) == _ROOTS, "%d roots" % len(roots))
    parts = _children(items, roots[_PROGRAMMING])
    _laid_out(len(parts) == _PARTS_OF_PROGRAMMING,
              "%d items under its second root" % len(parts))
    kinds = _children(items, parts[_DATA])
    _laid_out(len(kinds) == _KINDS_OF_DATA,
              "%d items where the data types and the global variables are"
              % len(kinds))
    return items[kinds[_TYPES]][0]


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


def _laid_out(as_measured, found):
    if not as_measured:
        raise IdeError("the project tree has %s, and is not laid out as the "
                       "one the data type editor was found in" % found)


def heads(rows):
    """The names of the types a tab shows, in their order."""
    return [row.name for row in rows if row.heads]


def tab_of(tabs, name):
    """Which tab holds the one type of this name.

    `tabs` are the names of each tab's types. A type that is not there,
    or is there twice, is not something to delete by its name.
    """
    hits = [tab for tab, names in enumerate(tabs) for each in names
            if each == name]
    if len(hits) != 1:
        raise IdeError(
            "the data type editor shows %d types named %r, and exactly one "
            "is needed to delete it; it shows the types of the root "
            "namespace: %s" % (len(hits), name, ", ".join(
                each for names in tabs for each in names) or "none"))
    return hits[0]


def at_root(crumbs, text):
    """Is the editor showing the root namespace? `crumbs` is how many
    buttons its row of namespaces has, `text` what the box beside them
    says."""
    return crumbs == 1 and not text


def taken(names, previous, rows):
    """`names` with the types of one more page of rows.

    A page begins with the rows the one before ended with, as many as did
    not scroll away: those are the same rows seen again, and everything
    after them is new. Told by the rows themselves and not by their
    names, so that two types of one name stay two.
    """
    return names + heads(rows[_seen_again(previous, rows):])


def _seen_again(previous, rows):
    """How many rows at the head of a page are the tail of the last."""
    def shape(some):
        return [(row.name, row.heads) for row in some]
    for count in range(min(len(previous), len(rows)), 0, -1):
        if shape(previous[-count:]) == shape(rows[:count]):
            return count
    return 0


def ready(rows, name):
    """Why Edit > Delete must not be chosen now, or None when it may.

    `rows` are the showing tab's, read after the row was selected.
    """
    selected = [row for row in rows if row.selected]
    if len(selected) != 1 or not selected[0].heads \
            or selected[0].name != name:
        return ("the selected rows are %s, not the one row of the type %s"
                % (", ".join(repr(row.name) for row in selected) or "none",
                   name))
    if not selected[0].focused:
        return "the row of %s is selected and has not the keyboard focus" \
            % name
    return None


def less(names, gone):
    """The types of a tab once these have been deleted, in their order."""
    return [name for name in names if name not in gone]
