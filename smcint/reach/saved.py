"""The project as an open IDE has just saved it (SPEC D18).

What is not saved is not on disk, so before a command reads a project an
IDE has open, that IDE is made to save. The helper comes back when the IDE
is at rest, which says nothing of the disk: a save shows no window and no
mark (SPEC 9.1 F38). So the disk is looked at here, and `settle` is the one
rule for when it is taken to hold the save.
"""
import os

from smcint.reach import where
from smcint.reach.errors import TimedOut
from smcint.reach.helper import SAVE

# The disk holds the save when it has looked the same this many times
# running, this far apart.
LOOKS = 3
EVERY_S = 0.5
WITHIN_S = 60


def fresh(place, helper, world, within=None):
    """Have the IDE save, wait for the disk, and read the project."""
    helper.do(SAVE)
    settle(lambda: stamp(place), world, within or WITHIN_S)
    return place.project()


def settle(look, world, within):
    """Wait until what `look` sees has stopped moving.

    A look that sees nothing (None) is the disk in the middle of
    something, and counts as movement.
    """
    deadline = world.clock() + within
    last, same = look(), 1
    while last is None or same < LOOKS:
        if world.clock() >= deadline:
            raise TimedOut("the project on disk was still changing %d s "
                           "after the IDE was told to save" % within)
        world.sleep(EVERY_S)
        seen = look()
        same = same + 1 if seen == last else 1
        last = seen


def stamp(place):
    """When the project on disk was last written: the project file, or the
    newest file of the store project. None while it cannot be looked at,
    as a file is that is being replaced."""
    try:
        if place.kind == where.FILE:
            return os.stat(place.path).st_mtime_ns
        return max((os.stat(os.path.join(folder, name)).st_mtime_ns
                    for folder, _dirs, files in os.walk(place.path)
                    for name in files), default=None)
    except OSError:
        return None
