"""Stand-ins for the IDE's store, made in a temporary folder.

Only for the tests: no test reads the real store, which holds whatever its
owner is working on. A stand-in is a folder with a sub-folder for each
project, as SPEC 6.3 has it.
"""
import os
import zipfile

from tests.projects import DEMO

DEMO_ID = "a394f448-ac2d-4cdc-9e12-52f4ee3855ab"
DEMO_NAME = "smcint-demo"
INDEX = ('<?xml version="1.0" encoding="utf-8"?>\n<sysmac schemaVersion="1">'
         '<Entity type="Solution" subtype="" id="%s" name="%s">'
         '<ChildEntities /></Entity></sysmac>')


def bare(store, id_, name):
    """A project that is nothing but its index; the folder it is in."""
    path = os.path.join(str(store), id_)
    os.makedirs(path)
    with open(os.path.join(path, id_ + ".oem"), "w",
              encoding="utf-8") as handle:
        handle.write(INDEX % (id_, name))
    return path


def unpacked(store, name=DEMO_NAME):
    """The demo laid out as one project of the store, under the name the
    IDE's list is to show; the folder it is in."""
    with zipfile.ZipFile(DEMO) as archive:
        archive.extractall(str(store))
    path = os.path.join(str(store), DEMO_ID)
    rewrite(os.path.join(path, DEMO_ID + ".oem"), lambda data: data.replace(
        b'name="%s"' % DEMO_NAME.encode(), b'name="%s"' % name.encode(), 1))
    return path


def rewrite(path, change):
    with open(path, "rb") as handle:
        data = handle.read()
    with open(path, "wb") as handle:
        handle.write(change(data))


def lock(entry, pid):
    """The file an IDE with this process id leaves in a project it has
    open (SPEC 9.1 F22)."""
    path = os.path.join(entry, "%d.applicationlock" % pid)
    open(path, "w").close()
    return path


def running(*pids):
    """An `is_ide` for which exactly these are running IDEs."""
    return lambda pid: pid in pids
