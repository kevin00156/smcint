"""The copy an import keeps of the project it is about to change (SPEC D19,
4.5).

An import overwrites without asking who changed what. What makes that
safe is this copy: the project as it was last saved, whole, as a project
file anybody can open in the IDE. A store project is packed into one; a
project file is copied.

Copies are named after the project and the moment, and only the newest
few of one project are kept.
"""
import os
import re
import shutil

from smcint.reach import where
from smcint.reach.errors import Refused
from smcint.store.errors import StoreError
from smcint.store.pack import pack

PROJECT_FILE = ".smc2"

_MOMENT = r"\.\d{8}-\d{6}(-\d+)?"


def keep(place, folder, count, moment):
    """Copy the project into `folder`; the path of the copy.

    `moment` is the time as text, for the name. `count` is how many copies
    of this project the folder is left with, the new one among them
    whatever the number says.
    """
    extension = PROJECT_FILE if place.kind == where.STORE \
        else os.path.splitext(place.path)[1]
    try:
        os.makedirs(folder, exist_ok=True)
        target = _free(os.path.join(folder, "%s.%s" % (place.name, moment)),
                       extension)
        if place.kind == where.STORE:
            pack(place.path, target)
        else:
            shutil.copyfile(place.path, target)
        _prune(folder, place.name, extension, max(count, 1))
    except (OSError, StoreError) as exc:
        raise Refused("the project could not be copied aside before the "
                      "import, so nothing was changed: %s" % exc) from exc
    return target


def _free(stem, extension):
    """A name nothing has yet: two imports can fall in one second."""
    number, path = 1, stem + extension
    while os.path.exists(path):
        number += 1
        path = "%s-%d%s" % (stem, number, extension)
    return path


def _prune(folder, name, extension, count):
    """Remove this project's copies but the `count` newest."""
    ours = re.compile(re.escape(name) + _MOMENT + re.escape(extension))
    copies = sorted((os.path.join(folder, each)
                     for each in os.listdir(folder) if ours.fullmatch(each)),
                    key=os.path.getmtime)
    for path in copies[:-count]:
        os.remove(path)
