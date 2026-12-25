"""Menu items, found by where they are and what their access key is, never
by what they are called (SPEC 6.5, bet B9).

A route is the position of an item in each menu on the way to it, counting
the items that have a name: a separator is listed as an item without one.
With each position go the access keys the item had, the letter after the
underscore in its automation id (`儲存(_S)`, `_Save`, `_Enregistrer`): one
per display language where they differ. Position alone would choose
something in whatever menu was there; Project sits beside Controller and
Tools beside Simulation, whose items talk to hardware. An item that has none
of the keys it had is not the item that was measured, and then nothing is
chosen.

How many items a menu holds is not looked at: newer versions add items at
the end of a menu. Measured on Sysmac Studio 1.54, 1.63 and 1.68 in
Traditional Chinese, and on 1.68 in the other eight languages it installs
(English, Japanese, Simplified Chinese, Korean, German, French, Spanish,
Italian): the items stand at the same positions in all of them.
"""
import re
from dataclasses import dataclass

from smcint.ide.errors import Disabled, IdeError


@dataclass(frozen=True)
class Step:
    index: int
    keys: str


SAVE = (Step(0, "FDA"), Step(1, "SEG"))
DELETE = (Step(1, "EBÉM"), Step(5, "DLSE"))
REBUILD = (Step(4, "P"), Step(3, "RC"))
CHECK_ALL = (Step(4, "P"), Step(0, "CLV"))
IMPORT_XML = (Step(7, "TOHS"), Step(8, "X"), Step(0, "I"))
# The sizing import has no access key in Korean, so it is not found there.
IMPORT_SIZING = (Step(7, "TOHS"), Step(10, "M"))
CLOSE_PROJECT = (Step(0, "FDA"), Step(0, "CSF"))

_KEY = re.compile(r"(?<!_)_([^_])")


def access_key(item):
    """The item's access key, upper case, or "" when it has none."""
    found = _KEY.search(item.identity)
    return found.group(1).upper() if found else ""


def choose(desk, main, route, what):
    """Press the item at the end of a route, without waiting for what it
    opens. `what` is the item's name for a person, used only in errors."""
    opened = []
    try:
        entries = desk.menu_bar(main)
        for step in route[:-1]:
            opened.append(_at(entries, step, what))
            entries = desk.open(opened[-1])
        item = _at(entries, route[-1], what)
        if not item.enabled:
            raise Disabled("%s is disabled in the IDE's menu (%r)"
                           % (what, item.name))
        if not item.pressable:
            raise Disabled("%s offers no way to press it yet in the IDE's "
                           "menu (%r)" % (what, item.name))
    except IdeError:
        for entry in reversed(opened):
            desk.collapse(entry)
        raise
    desk.press(item)


def _at(entries, step, what):
    key = access_key(entries[step.index]) if step.index < len(entries) else ""
    if not key or key not in step.keys:
        raise IdeError(
            "on the way to %s item %d of a menu has not one of the access "
            "keys %s that were measured, so nothing was chosen. It holds: %s"
            % (what, step.index, ", ".join(step.keys),
               ", ".join(entry.name for entry in entries)))
    return entries[step.index]
