"""An IDE started for a project nobody has open, on a copy of it (SPEC 4.1).

What only the IDE can do, a build, needs an IDE. When none has the project
open, one is started for the length of the command, and what it is given
is never the project itself but a copy under a name no project has:

- an entry of the IDE's store cannot be handed to an IDE that is being
  started (SPEC 9.1 F64), and
- an IDE that keeps its projects in its store copies a project file it is
  given by path into the store anyway (F3), so the file's own name would
  only be the name of one more entry beside the user's.

So the copy costs nothing that was not going to be paid, it is the same
steps for a project file and a store project, and nothing the user owns is
opened, saved or locked. The IDE is closed without saving, and the entry it
made of the copy is taken out of the store again: a folder of the store
that no IDE holds is forgotten by deleting it (F65). The IDE also keeps, in
a folder beside its store, what it shows of a project on its start page;
what it kept of the copy goes with the entry. One thing stays: the record
of the copy's id in the IDE's own list of every project it ever had, which
the IDE does not take out for a project it deletes itself either (F66).

Only what this run made is removed, found as the entry that was not there
before and has the copy's name. An IDE that could not be closed keeps its
entry, and the remarks say that both are still there; so does the error of
an IDE that was started and never showed the project.
"""
import contextlib
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass, field

from smcint.reach import helper as helpers
from smcint.reach.errors import HelperFailed, ReachError
from smcint.reach.helper import CLOSE, Helper
from smcint.reach.where import FILE, Ide
from smcint.store import entries, pack

PREFIX = "smcint-build-"
PROJECT_FILE = ".smc2"
DISCARD = "discard"
GONE_WITHIN_S = 30
LOOK_EVERY_S = 0.5
# Beside the store, and named by the entry's id: a folder, a file whose
# name goes on after the id, or both.
KEPT_BESIDE = "History"


@dataclass
class Started:
    """The IDE, the name it has the copy under, and what the user has to
    be told once it is closed."""

    helper: Helper
    name: str
    remarks: list = field(default_factory=list)


@contextlib.contextmanager
def on_a_copy(place, world, within=None):
    """An IDE with a copy of the project open, closed again at the end."""
    folder = os.path.realpath(tempfile.mkdtemp(prefix=PREFIX))
    try:
        name = PREFIX + uuid.uuid4().hex[:8]
        path = os.path.join(folder, name + PROJECT_FILE)
        _copy(place, path)
        before = _ids(world)
        try:
            opened = helpers.started(world.ask, path, within)
        except HelperFailed as exc:
            raise _Left(exc, _left(name, exc.done.get("pid"), world,
                                   before)) from exc
        if opened["project"] != name:
            # Never work in a window that is not the copy's: whatever is
            # asked of it next would be asked of somebody's project.
            raise ReachError("; ".join(
                ["the IDE that came up shows %s and not the copy %s"
                 % (opened["project"], name)]
                + _left(name, None, world, before)))
        started = Started(Helper(world.ask, Ide(opened["pid"], name),
                                 within), name)
        try:
            yield started
        except ReachError as exc:
            _end(started, world, before)
            raise _Left(exc, started.remarks) from exc
        except BaseException:
            _end(started, world, before)
            raise
        _end(started, world, before)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


class _Left(ReachError):
    """What stopped the command, with what of the started IDE is still
    there at the end of the message: the IDE that never came to show the
    copy, or that did and failed at what it was asked."""

    def __init__(self, cause, left):
        ReachError.__init__(self, "; ".join([str(cause)] + list(left)))
        self.failure = cause.failure
        self._data = cause.data

    @property
    def data(self):
        return self._data


def _copy(place, path):
    if place.kind == FILE:
        shutil.copyfile(place.path, path)
    else:
        pack.pack(place.path, path)


def _ids(world):
    return {entry.id for entry in entries.entries(world.store, world.is_ide)}


def _end(started, world, before):
    """Close the IDE and take its copy out of the store.

    An IDE the command left on its start page, as `import --reopen` does
    when it cannot open the project again, shows no project to find its
    window by, and is closed by its process instead. Nothing here raises:
    whatever the command came to is its answer, and an IDE that stays open
    is something to say beside it.
    """
    pid = started.helper.ide.get("pid")
    try:
        if started.helper.on_start_page():
            started.helper.close_start_page()
        else:
            started.helper.do(CLOSE, unsaved=DISCARD)
        _gone(pid, world)
    except ReachError as exc:
        started.remarks.append("closing the IDE that was started failed: %s"
                               % exc)
    started.remarks.extend(_left(started.name, pid, world, before))


def _left(name, pid, world, before):
    """Take the copy's entry out of the store, and say what of this run
    could not be taken away: an IDE still running, an entry it still
    holds, a folder that would not go."""
    left = []
    if pid is not None and world.is_ide(pid):
        left.append("the IDE that was started (process %d) is still open "
                    "on the copy %s" % (pid, name))
    for entry in entries.entries(world.store, world.is_ide):
        if entry.id in before or entry.name != name:
            continue
        if not entry.pids:
            shutil.rmtree(entry.path, ignore_errors=True)
        if os.path.exists(entry.path):
            left.append("the copy is still in the IDE's store as %s (%s)"
                        % (entry.name, entry.id))
        else:
            _forget(world.store, entry.id)
    return left


def _forget(store, entry_id):
    """Remove what the IDE kept beside its store of an entry that is gone."""
    folder = os.path.join(os.path.dirname(os.path.normpath(store)),
                          KEPT_BESIDE)
    if not os.path.isdir(folder):
        return
    for name in os.listdir(folder):
        if not name.startswith(entry_id):
            continue
        path = os.path.join(folder, name)
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            with contextlib.suppress(OSError):
                os.remove(path)


def _gone(pid, world):
    """Wait until the process is no IDE any more: its lock in the store
    counts for as long as it is one."""
    deadline = world.clock() + GONE_WITHIN_S
    while world.is_ide(pid) and world.clock() < deadline:
        world.sleep(LOOK_EVERY_S)
