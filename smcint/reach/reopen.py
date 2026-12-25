"""import, into a project an IDE has open, for what the IDE takes no file
of: a setting's value, a task's programs, a deletion (SPEC 6.1).

Chosen by `import --reopen`; without it such an import is refused, as the
IDE's own import cannot carry it. Only a store project is taken: the IDE
opens the project again from the list on its start page, which was only
ever seen to hold the store's projects (SPEC 9.1 F23, F90), and its lock
there is what says the IDE has this one and not another of the name. A
project file holds no lock, and nothing else tells which project of its
name an IDE has open, so it is refused before the IDE is asked anything.
The steps, in the order they are taken:

1. the IDE saves, and the project is read as saved (SPEC D18);
2. smcint/sync/direct.py says what to write and what it refuses, as for a
   project no IDE has open. A refusal ends the run here;
3. the project is copied aside (SPEC D19);
4. the IDE closes the project and stays, on its start page; the run waits
   until the IDE has let go of its lock, and then wants the project's
   files to be as they were when it was read in step 1. What step 5
   writes was made from that reading, so a file written since, by the
   IDE as it closed or by an engineer's save, ends the run here;
5. the entries are written as smcint/reach/direct.py writes them, and read
   back as the text;
6. the IDE opens the project again from its start page, the run waits
   until the IDE holds this store project's lock again, the IDE saves, and
   the project is read once more: the run is ok only if a new plan
   through the IDE finds nothing left to do.

What the IDE does on the way was not all measured (SPEC 9.2 B21, 9.1
F90): whether it saves again when it closes, whether the values written
are what it shows once it has the project again. A step that fails is the
last one taken, and the error says where it left the IDE and the project
and what is left to do: a write that stops halfway leaves the project
closed in the IDE and not opened again, since a store project may then
hold only some of the new files, and the copy of step 3 is what puts it
right.
"""
import os

from smcint.project.container import open_container
from smcint.project.errors import ProjectError
from smcint.reach import saved, where
from smcint.reach.direct import as_meant, tasks_sent, undone
from smcint.reach.errors import ReachError, Refused, TimedOut
from smcint.reach.helper import CLOSE_PROJECT, OPEN_LISTED
from smcint.reach.importing import SAVED, replaced, verdict
from smcint.store import entries
from smcint.sync import direct
from smcint.sync.errors import SyncError
from smcint.sync.outcome import INFO
from smcint.sync.plan import plan

REOPENED = "the project was written while the IDE had it closed, and opened " \
    "again"
LET_GO_WITHIN_S = 30
LOOK_EVERY_S = 0.5
# How many of the files that changed an error names; an IDE that wrote the
# project anew changed them all.
NAMED = 5
# Files of a store project that are the user's own state in the IDE and
# none of the project. The IDE writes them anew every time it closes a
# project (SPEC 9.1 F94), and nothing of smcint reads them.
_OF_THE_USER = "UserData"

# Where a step that fails leaves the IDE and the project, and what is left
# to do. Each is what holds while the steps after it are taken, and says no
# more than the run then knows: of an IDE that failed at something, only
# that it was asked.
_ONLY_SAVED = "; nothing was written, and the IDE was asked nothing but to " \
    "save"
_ASKED_TO_CLOSE = "; nothing was written, and the IDE is as File > Close " \
    "left it"
_CLOSED = "; the project is closed in the IDE: open it there from the " \
    "start page"
_ASKED_TO_OPEN = "; the project is written, and the IDE was asked to open " \
    "it again and may have come any part of the way: look at what it " \
    "shows, and open the project from the start page if it is not open"
_NOT_HELD = "; the project is written, and what the IDE opened is taken to " \
    "be another project of that name: close that one and open this one " \
    "from the start page"
_OPEN_AGAIN = "; the project is written and open in the IDE again"


def import_by_reopening(place, helper, sync_dir, keep_copy, world,
                        within=None):
    if place.kind != where.STORE:
        raise Refused(
            "import --reopen takes only a project of the IDE's list "
            "(--store): the IDE opens the project again from that list, and "
            "nothing then tells whether what it has open is the project "
            "file %s or a project of the list that has its name. The IDE "
            "was asked nothing and nothing was written. Close the project "
            "in Sysmac Studio and import again without --reopen" % place.path)
    project = saved.fresh(place, helper, world, within)
    # Before the plan reads the payloads: a file written while it reads
    # then counts as written since.
    read = _on_disk(place)
    made = direct.plan(project, sync_dir, direct.STORE)
    outcome, data = made.outcome, made.outcome.data
    data.update(replaced=replaced(data), backup=None, sent=[], deleted=[],
                left=None, closed=False, written=False, reopened=False)
    if not outcome.ok:
        outcome.say(INFO, "nothing was changed in the IDE or the project: an "
                    "import does all of what the text says, or none of it")
        return outcome
    if not made.changes:
        verdict(outcome, outcome, SAVED)
        return outcome
    so_far = _ONLY_SAVED
    try:
        data["backup"] = keep_copy() if keep_copy else None
        so_far = _ASKED_TO_CLOSE
        helper.do(CLOSE_PROJECT)
        data["closed"], so_far = True, _CLOSED
        _let_go(place, world)
        _as_read(place, read)
        open_container(place.path).write(
            made.changes,
            lambda written: as_meant(written, sync_dir, direct.STORE,
                                     tasks_sent(data)))
        data.update(written=True, sent=data["send"], deleted=data["delete"])
        for level, text in made.remarks:
            outcome.say(level, text)
        so_far = _ASKED_TO_OPEN
        helper.do(OPEN_LISTED)
        so_far = _NOT_HELD
        _taken_again(place, world, helper.ide.get("pid"))
        data["reopened"], so_far = True, _OPEN_AGAIN
        after = plan(saved.fresh(place, helper, world, within), sync_dir)
    except (ReachError, SyncError, ProjectError) as exc:
        outcome.fail(undone(place, exc, data["backup"]) + so_far,
                     getattr(exc, "failure", None))
        if getattr(exc, "dialog", None):
            data["dialog"] = exc.dialog
        return outcome
    verdict(outcome, after.outcome, REOPENED)
    return outcome


def _let_go(place, world):
    """Wait until the IDE holds the project no more."""
    deadline = world.clock() + LET_GO_WITHIN_S
    while entries.live(place.path, world.is_ide):
        if world.clock() >= deadline:
            raise TimedOut("the IDE closed the project and still held it %d s "
                           "later, so nothing was written" % LET_GO_WITHIN_S)
        world.sleep(LOOK_EVERY_S)


def _on_disk(place):
    """The store project's files, each with when it was last written and
    its size. A lock is none of the project, and neither is the user's
    state: the IDE takes its lock away as it closes, and writes that
    state."""
    paths = (os.path.join(folder, name)
             for folder, _dirs, names in os.walk(place.path)
             for name in names
             if not name.endswith((entries.LOCK_SUFFIX, _OF_THE_USER)))
    try:
        return {os.path.relpath(path, place.path): _written(path)
                for path in paths}
    except OSError as exc:
        # A file that goes while it is looked at is being written.
        raise ReachError("the files of the project in %s could not be "
                         "looked at, so nothing was written: %s"
                         % (place.path, exc)) from exc


def _written(path):
    status = os.stat(path)
    return status.st_mtime_ns, status.st_size


def _as_read(place, read):
    """Raise unless the project's files are as they were when it was read.

    What is about to be written is whole entries made from that reading
    (smcint/sync/direct.py). Whether the IDE writes the project once more
    as it closes was not measured (SPEC 9.2 B21), and an engineer can
    save between the reading and the close; either would be written over
    without a word.
    """
    now = _on_disk(place)
    moved = sorted(name for name in read.keys() | now.keys()
                   if read.get(name) != now.get(name))
    if not moved:
        return
    named = ", ".join(moved[:NAMED])
    if len(moved) > NAMED:
        named += " and %d more" % (len(moved) - NAMED)
    raise ReachError(
        "the project on disk is not as it was read for this import: %s "
        "changed between the IDE's save and its letting go of the project, "
        "so nothing was written; run the import again once the project is "
        "open" % named)


def _taken_again(place, world, pid):
    """Wait until the IDE holds this store project again. The start page
    lists projects by name, and two can share one: the IDE showing the
    name is not yet the IDE having this project."""
    deadline = world.clock() + LET_GO_WITHIN_S
    while pid not in entries.live(place.path, world.is_ide):
        if world.clock() >= deadline:
            raise TimedOut("the IDE opened a project named %s again and did "
                           "not hold %s within %d s"
                           % (place.name, place.path, LET_GO_WITHIN_S))
        world.sleep(LOOK_EVERY_S)
