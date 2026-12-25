"""One project of the store, written out as a project file (SPEC 6.3).

A project file is the store folder's entries in a ZIP, under one folder
named by the project's id (SPEC 5.1), and one made this way opens in the
IDE (SPEC 9.1 F1). The folders are written as entries of their own because
the IDE's export writes them.

What is on disk is what is packed: the project as it was last saved. What
an open IDE has not saved is not there.
"""
import contextlib
import os
import zipfile

from smcint.store.entries import LOCK_SUFFIX
from smcint.store.errors import StoreError

# What a store folder holds that is not the project's. A file is left out
# when its name ends in one of these.
LEFT_OUT = (LOCK_SUFFIX,)

_PART = ".part"


def pack(entry_path, target):
    """Write the project in this store folder to the file `target`.

    It is written beside `target` and moved over it when it is whole, so
    that a file of that name is at every moment a whole project file.
    """
    try:
        # A file dated before 1980 has no date a ZIP can hold, and is
        # packed with the earliest one rather than refused.
        with zipfile.ZipFile(target + _PART, "w", zipfile.ZIP_DEFLATED,
                             strict_timestamps=False) as archive:
            _fill(archive, entry_path)
        os.replace(target + _PART, target)
    except OSError as exc:
        with contextlib.suppress(OSError):
            os.remove(target + _PART)
        raise StoreError("cannot pack %s into %s: %s"
                         % (entry_path, target, exc)) from exc


def _fill(archive, entry_path):
    root = os.path.basename(os.path.normpath(entry_path))
    for folder, dirs, files in os.walk(entry_path):
        dirs.sort()
        inside = os.path.normpath(
            os.path.join(root, os.path.relpath(folder, entry_path)))
        archive.write(folder, inside)
        for name in sorted(files):
            if not name.endswith(LEFT_OUT):
                archive.write(os.path.join(folder, name),
                              os.path.join(inside, name))
