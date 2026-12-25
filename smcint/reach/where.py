"""Where a project is, and which IDE has it open (SPEC D1).

A project is a project file (`--project`) or a project of the IDE's store
(`--store`). Whether an IDE has it open is found out, never asked:

- a store project is open when it holds the lock of a running IDE;
- a project file is open when it cannot be opened for writing, which is
  how an IDE set to manage projects in their files holds one (SPEC 9.1
  F28). Which IDE that is, the file does not say, so the IDE windows are
  asked for and the one that shows this project is it;
- a project file that can be written may still be open in a way: an IDE
  that keeps its projects in the store, given the file by path, works on a
  copy and leaves the file alone (SPEC 9.1 F30). Nothing in the copy says
  where it came from, but the IDE names it after the file, so an open
  store project of that name stops the command, which then names `--store`.

Finding the place asks nothing of an IDE; finding who has it open may. So
they are two steps, and a command can refuse on its own grounds between
them.
"""
import os
import re
from dataclasses import dataclass

from smcint.project.container import open_container
from smcint.project.errors import ProjectError
from smcint.project.index import Project
from smcint.reach import helper
from smcint.reach.errors import NoIde, Refused
from smcint.store import entries

FILE = "file"
STORE = "store"


@dataclass(frozen=True)
class Place:
    """A project file, or one project of the store.

    `name` is the file's name without its extension, or the name the IDE's
    list has for the store project. `pids` are the running IDEs whose lock
    a store project holds.
    """

    kind: str
    path: str
    name: str
    pids: tuple = ()

    def project(self):
        """The project as it is on disk now, read anew at every call: a
        save changes what is there, down to the archive's root folder
        (SPEC 9.1 F28)."""
        return Project(open_container(self.path))


@dataclass(frozen=True)
class Ide:
    """The IDE that has the project open, as a request to the helper names
    it: its process, and the project's name as its title has it."""

    pid: int
    project: str


def place(project_file, store_name, world):
    """The place a command line names with one of its two flags."""
    if store_name is not None:
        entry = entries.resolve(world.store, store_name, world.is_ide)
        if entry.name is None:
            raise Refused("the store project in %s has an index that "
                          "cannot be read, and so no name" % entry.path)
        return Place(STORE, entry.path, entry.name, entry.pids)
    if os.path.isdir(project_file):
        raise Refused("%s is a folder; --project takes a project file"
                      % project_file)
    if not os.path.exists(project_file):
        raise Refused("%s does not exist" % project_file)
    return Place(FILE, project_file,
                 os.path.splitext(os.path.basename(project_file))[0])


def ide_on(found, world, timeout=None):
    """The IDE that has this project open, or None when none has."""
    if found.kind == STORE:
        return _lock_holder(found)
    if world.held(found.path):
        return _file_holder(found, world, timeout)
    _no_copy_is_open(found, world)
    return None


def as_it_lies(found, world):
    """The project read where it lies, with nothing asked of an IDE.

    For a command that needs no desktop (SPEC 4.1). An IDE that has the
    project open is left alone, and what it has not saved is not read;
    but a file whose copy an IDE works on is refused as everywhere (SPEC
    D1), since what is done there is in no file.
    """
    if found.kind == FILE and not world.held(found.path):
        _no_copy_is_open(found, world)
    return found.project()


def still_closed(found, world):
    """Refuse unless, at this moment, no IDE has the project (SPEC D9).

    For whoever is about to write it. The place was looked at when the
    command began and an IDE may have opened the project since, so nothing
    the place remembers is used: the locks and the file are looked at
    again.
    """
    if found.kind == STORE:
        pids = entries.live(found.path, world.is_ide)
        if pids:
            raise Refused(
                "an IDE (process %s) has opened the store project %s since "
                "this command began, so nothing was written; run the "
                "command again and it goes through that IDE"
                % (", ".join(map(str, pids)), found.name))
        return
    if world.held(found.path):
        raise Refused(
            "a program has opened %s since this command began, so nothing "
            "was written; run the command again" % found.path)
    _no_copy_is_open(found, world)


def _lock_holder(found):
    if len(found.pids) > 1:
        raise NoIde(
            "the store project %s holds the locks of %d running processes "
            "(%s) and one IDE at most has it open; the others are locks an "
            "IDE left behind, in %s"
            % (found.name, len(found.pids),
               ", ".join(map(str, found.pids)), found.path))
    return Ide(found.pids[0], found.name) if found.pids else None


def _file_holder(found, world, timeout):
    """The one IDE window that shows this file's project.

    An IDE names a project it was given by path after the file (SPEC 9.1
    F30), and the index in the file still says what the project was called
    where it was last saved, so a window showing either name counts. An
    IDE with a store project open does not: that one works in the store,
    and this file is held by somebody who works in the file.
    """
    names = {name.casefold() for name in (found.name, _saved_name(found))
             if name}
    in_store = {pid for entry in entries.held(world.store, world.is_ide)
                for pid in entry.pids}
    windows = helper.windows(world.ask, timeout)
    hits = [window for window in windows
            if (window["project"] or "").casefold() in names
            and window["pid"] not in in_store]
    if len(hits) != 1:
        raise NoIde(
            "%s cannot be opened for writing, so a program has it open, "
            "and %d IDE windows show its project; the IDE windows are: %s"
            % (found.path, len(hits),
               ", ".join("%r (process %d)" % (window["title"], window["pid"])
                         for window in windows) or "none"))
    return Ide(hits[0]["pid"], hits[0]["project"])


def _saved_name(found):
    """What the file's own index calls the project; None while the file
    cannot be read, as in the middle of a save."""
    try:
        return found.project().top.name
    except (ProjectError, OSError):
        return None


def _no_copy_is_open(found, world):
    """Refuse a file whose copy an IDE is working on (SPEC D1).

    The IDE calls the copy what the file is called, and the next copy of a
    file of that name the same with `_1`, `_2` and so on (SPEC 9.1 F30).
    """
    copy = re.compile(re.escape(found.name) + r"(_\d+)?", re.IGNORECASE)
    open_copies = [entry.name for entry
                   in entries.held(world.store, world.is_ide)
                   if entry.name and copy.fullmatch(entry.name)]
    if open_copies:
        raise Refused(
            "an IDE has the store project %s open, which is what an IDE "
            "that keeps its projects in the store calls its copy of a file "
            "named %s; what is done there is not in this file. Name the "
            "project the IDE has: --store %s"
            % (" and ".join(open_copies), os.path.basename(found.path),
               open_copies[0]))
