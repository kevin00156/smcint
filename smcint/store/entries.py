"""The projects of the store, and which of them an IDE has open (SPEC 6.3).

A project is a sub-folder named by the project's id that holds the index
of that name. What the IDE's list calls the project is the name of the
index's top entity; two projects can share it, and the id is what tells
them apart.

An IDE that has a project open leaves an empty file there, named by its
process id (SPEC 9.1 F22). Whether such a file still means anything is
asked of `is_ide`, which every function here is handed:
smcint/store/process.py is the real one.
"""
import io
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from smcint.project.container import INDEX_SUFFIX
from smcint.store.errors import StoreError

DEFAULT = r"C:\OMRON\Data\Solution"
LOCK_SUFFIX = ".applicationlock"

_LOCK = re.compile(r"(\d+)" + re.escape(LOCK_SUFFIX))

# How much of an id `--store` has to give before it is taken for one: its
# first group. A few letters that happen to be hexadecimal are far more
# likely a name typed wrong, and an import must not land in whatever
# project's id begins with them.
ID_START = 8


@dataclass(frozen=True)
class Entry:
    """One project of the store.

    `name` is None when the index would not give one. `saved` is when the
    index was last written, which is the last save that had something to
    save (SPEC 9.1 F41). `pids`
    are the IDEs that hold a lock here and are running: none, or one.
    More than one is a lock that outlived its IDE and cannot be told from
    a live one (smcint/store/process.py); it is for the caller to refuse.
    """

    id: str
    name: str | None
    path: str
    saved: float
    pids: tuple


def entries(folder, is_ide):
    """Every project of the store, by name and then by id."""
    found = [_entry(id_, path, live(path, is_ide))
             for id_, path in _folders(folder)]
    return sorted(found, key=lambda entry: (entry.name or "", entry.id))


def held(folder, is_ide):
    """The projects an IDE has open.

    The locks are looked at first and an index is read only where one
    counts: this is asked on every command that names a project file
    (SPEC D1), and the store of a working engineer holds many projects.
    """
    return [_entry(id_, path, pids) for id_, path in _folders(folder)
            if (pids := live(path, is_ide))]


def resolve(folder, wanted, is_ide):
    """The one project `--store` means: by its name, or by the start of
    its id when the name is not enough (SPEC 4.1)."""
    found = entries(folder, is_ide)
    for what, hits in (
            ("are named %r; give the start of the id of the one that is "
             "meant", [entry for entry in found if entry.name == wanted]),
            ("have an id that starts with %r",
             [entry for entry in found if len(wanted) >= ID_START
              and entry.id.casefold().startswith(wanted.casefold())])):
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise StoreError("%d projects in %s %s: %s" % (
                len(hits), folder, what % wanted, _listed(hits)))
    raise StoreError(
        "no project in %s is named %r or has an id that starts with it "
        "(an id is told by its first %d characters or more); the store "
        "holds: %s" % (folder, wanted, ID_START, _listed(found) or "nothing"))


def _listed(found):
    return ", ".join("%s (%s)" % (entry.name, entry.id) for entry in found)


def _folders(folder):
    """The id and the path of every project folder.

    No store at all is the state of a machine with no Sysmac Studio, and
    means no project. A store that is there and cannot be listed is not
    the same thing, and says so.
    """
    try:
        names = sorted(os.listdir(folder))
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise StoreError("the store at %s cannot be listed: %s"
                         % (folder, exc)) from exc
    return [(name, os.path.join(folder, name)) for name in names
            if os.path.isfile(_index(os.path.join(folder, name), name))]


def _index(path, id_):
    return os.path.join(path, id_ + INDEX_SUFFIX)


def _entry(id_, path, pids):
    index = _index(path, id_)
    return Entry(id=id_, name=_name(index), path=path,
                 saved=os.path.getmtime(index), pids=pids)


def _name(index):
    """What the index's top entity is called; None when it cannot be read.

    The index is parsed only as far as that element. The index of a large
    project is large, and the name is in its first lines.
    """
    try:
        with open(index, "rb") as handle:
            data = handle.read()
        for _event, element in ET.iterparse(io.BytesIO(data),
                                            events=("start",)):
            if element.tag == "Entity":
                return element.get("name")
    except (OSError, ET.ParseError):
        pass
    return None


def live(path, is_ide):
    """The running IDEs that hold a lock in this folder."""
    locks = (_LOCK.fullmatch(name) for name in os.listdir(path))
    pids = sorted(int(lock.group(1)) for lock in locks if lock)
    return tuple(pid for pid in pids if is_ide(pid))
