"""A project as a set of named byte strings (SPEC 5.1).

Two things on disk hold one: a project file, which is a ZIP whose entries all
sit under one folder named by the solution id, and one solution folder of the
IDE's store. They hold the same entries (SPEC 9.1 F1), so both answer the same
three questions and everything above this file is written once.

Entry names are relative to the solution folder and use `/`, whichever of the
two the project came from.

Both are written the same way too: `write` takes the entries that change,
`{name: bytes}` with None for one that goes, and a `check` that is handed
the container as written and raises when it is not what was meant. The check
comes before anything of the project changes, so one that raises leaves the
project as it was. Every entry the changes do not name keeps its bytes and
its place (SPEC D4).
"""
import contextlib
import os
import time
import zipfile

from smcint.project.errors import ContainerError

INDEX_SUFFIX = ".oem"

_PART = ".part"


class ZipContainer:
    """A project file."""

    def __init__(self, path):
        self.path = path
        try:
            with zipfile.ZipFile(path) as archive:
                entries = [name for name in archive.namelist()
                           if not name.endswith("/")]
        except (zipfile.BadZipFile, OSError) as exc:
            raise ContainerError("cannot read %s: %s" % (path, exc)) from exc
        self._prefix = _single_folder(path, entries) + "/"
        self._names = [name[len(self._prefix):] for name in entries]
        self.solution_id = _solution_id(path, self._names)

    def names(self):
        """Every entry, in the order the archive lists them."""
        return list(self._names)

    def read(self, name):
        with zipfile.ZipFile(self.path) as archive:
            return archive.read(self._prefix + name)

    def write(self, changes, check):
        """Replace the file by one that holds the changes.

        The new file is written beside this one and checked there; it takes
        this one's place only when the check lets it, so a file of this name
        is at every moment a whole project file (SPEC 6.1).
        """
        part = self.path + _PART
        try:
            self._fill(part, changes)
            check(ZipContainer(part))
            os.replace(part, self.path)
        except OSError as exc:
            raise ContainerError("cannot write %s: %s"
                                 % (self.path, exc)) from exc
        finally:
            with contextlib.suppress(OSError):
                os.remove(part)
        self.__init__(self.path)

    def _fill(self, part, changes):
        """Write the archive anew: the entries that stay in their order,
        with the dates and attributes they had, and new ones after them.
        The folders are entries of their own and are copied like the rest:
        the IDE's own files have them."""
        moment = time.localtime()[:6]
        with zipfile.ZipFile(self.path) as old, \
                zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as new:
            for info in old.infolist():
                name = info.filename[len(self._prefix):]
                if name not in changes:
                    new.writestr(info, old.read(info))
                elif changes[name] is not None:
                    info.date_time = moment
                    new.writestr(info, changes[name])
            for name in changes:
                if name not in self._names:
                    new.writestr(
                        zipfile.ZipInfo(self._prefix + name, moment),
                        changes[name], zipfile.ZIP_DEFLATED)


class DirContainer:
    """One solution folder of the IDE's store."""

    def __init__(self, path):
        self.path = path
        self._names = sorted(_files_under(path))
        self.solution_id = _solution_id(path, self._names)

    def names(self):
        return list(self._names)

    def read(self, name):
        with open(self._locate(name), "rb") as handle:
            return handle.read()

    def write(self, changes, check):
        """Change the folder's files where they lie (SPEC 6.3).

        The check is handed the folder as the changes will leave it,
        before a file of it is touched. The order is what keeps a write
        that stops halfway from leaving an index that names a payload
        which is not there: payloads are written before the index, and
        removed after it. What was checked is then looked for on disk.
        """
        check(_Changed(self, changes))
        index = self.solution_id + INDEX_SUFFIX
        try:
            for name, data in changes.items():
                if data is not None and name != index:
                    self._put(name, data)
            if changes.get(index) is not None:
                self._put(index, changes[index])
            for name, data in changes.items():
                if data is None:
                    os.remove(self._locate(name))
            self.__init__(self.path)
            wrong = [name for name, data in changes.items()
                     if (self.read(name) if name in self._names else None)
                     != data]
        except OSError as exc:
            raise ContainerError("cannot write %s: %s"
                                 % (self.path, exc)) from exc
        if wrong:
            raise ContainerError("%s does not hold what was written to it: %s"
                                 % (self.path, ", ".join(wrong)))

    def _locate(self, name):
        return os.path.join(self.path, *name.split("/"))

    def _put(self, name, data):
        """One file, whole or not at all."""
        target = self._locate(name)
        with open(target + _PART, "wb") as handle:
            handle.write(data)
        os.replace(target + _PART, target)


class _Changed:
    """A container as changes will leave it, with nothing written yet."""

    def __init__(self, container, changes):
        self.path = container.path
        self.solution_id = container.solution_id
        self._container = container
        self._changes = changes

    def names(self):
        held = self._container.names()
        return [name for name in held
                if self._changes.get(name, b"") is not None] \
            + [name for name, data in self._changes.items()
               if data is not None and name not in held]

    def read(self, name):
        if name not in self._changes:
            return self._container.read(name)
        if self._changes[name] is None:
            raise KeyError(name)
        return self._changes[name]


def open_container(path):
    """The container for a project file or a store folder."""
    if os.path.isdir(path):
        return DirContainer(path)
    if not os.path.exists(path):
        raise ContainerError("%s does not exist" % path)
    return ZipContainer(path)


def _single_folder(path, entries):
    folders = {name.split("/", 1)[0] for name in entries if "/" in name}
    loose = [name for name in entries if "/" not in name]
    if len(folders) != 1 or loose:
        raise ContainerError(
            "%s is not a Sysmac Studio project file: its entries are not "
            "under one folder" % path)
    return folders.pop()


def _files_under(path):
    for folder, _dirs, files in os.walk(path):
        relative = os.path.relpath(folder, path)
        parts = [] if relative == "." else relative.split(os.sep)
        for name in files:
            yield "/".join(parts + [name])


def _solution_id(path, names):
    """The solution id, which is what the one index entry is named after."""
    indexes = [name for name in names
               if name.endswith(INDEX_SUFFIX) and "/" not in name]
    if len(indexes) != 1:
        raise ContainerError(
            "%s is not a Sysmac Studio project: it holds %d index (%s) "
            "entries, not one" % (path, len(indexes), INDEX_SUFFIX))
    return indexes[0][:-len(INDEX_SUFFIX)]
