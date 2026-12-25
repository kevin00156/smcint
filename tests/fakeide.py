"""An IDE that is not there, for the commands that go through one.

It is what `ask` is to a command (smcint/reach/helper.py): an operation
and its arguments in, the helper's result out. Every request is first read
as the helper would read it, so a command that sends what the helper
refuses fails here as it would there.

The fake has a project open in a store folder, and keeps the difference a
real one keeps: what it was told to import or delete is in its memory, and
reaches the folder only when it is told to save. Of an imported file it
takes the Structured Text bodies and nothing else, which is as much of an
IDE as the tests need and leaves a declaration that was sent standing as
it was: a way to see what a command makes of an import that did not take.
"""
import json
import os
import xml.etree.ElementTree as ET

from smcint.ide import request
from smcint.ide.errors import BadRequest
from smcint.project import body, datatypes, units
from smcint.project.container import DirContainer
from smcint.project.index import Project
from smcint.sync.content import qualified
from smcint.sync.plan import tree_label
from tests.iecxml import Source

PID = 4000
DEVICE = "new_Controller_0"
OK_BOX = {"title": "Sysmac Studio", "buttons": ["OK"], "answer": "OK"}
YES_NO = {"title": "Sysmac Studio", "buttons": ["Yes", "No"],
          "answer": "Yes"}


def title(project):
    return "%s - %s - Sysmac Studio (64bit)" % (project, DEVICE)


def window(project, pid=PID):
    """A main window as `find` lists it."""
    return {"pid": pid, "title": title(project), "project": project,
            "start_page": False}


class FakeIde:
    def __init__(self, project, entry=None, pid=PID):
        self.project = project
        self.pid = pid
        self.entry = entry
        self.asked = []
        self.windows = [window(project, pid)]
        self.unsaved = []
        self.failing = {}
        self.built = {"errors": 0, "warnings": 0, "rows": [],
                      "complete": True, "seconds": 21.0,
                      "check": {"errors": 0, "warnings": 0, "rows": [],
                                "complete": True}}
        self.seen = {}
        self.sizing = {"resumed": False, "skipped": False, "output": {}}
        self.closed = False
        self.keeps_lock = False
        self.takes_lock = True
        self.on_sizing = None
        self.on_units = None
        self.on_board = None
        self.on_close = None

    @property
    def operations(self):
        return [operation for operation, _arguments in self.asked]

    def fail(self, operation, failure, error, after=0, **more):
        """This operation ends this way and does nothing, once it has been
        asked for `after` times."""
        self.failing[operation] = (after, dict(more, failure=failure,
                                               error=error))

    def __call__(self, operation, arguments=None, timeout=None):
        arguments = arguments or {}
        self.asked.append((operation, arguments))
        try:
            request.parse(json.dumps({"operation": operation,
                                      "arguments": arguments}).encode())
        except BadRequest as exc:
            return self._result(operation, failure=exc.failure,
                                error=str(exc))
        if operation != request.FIND and (
                arguments["project"], arguments.get("pid")) \
                != (self.project, self.pid):
            return self._result(
                operation, failure="no_window",
                error="0 IDE windows show the project %r in process %r"
                % (arguments["project"], arguments.get("pid")))
        if self.closed and operation not in (request.FIND,
                                             request.OPEN_LISTED):
            return self._result(
                operation, failure="no_window",
                error="the IDE window shows its start page")
        after, refusal = self.failing.get(operation, (0, None))
        if refusal and self.operations.count(operation) > after:
            return self._result(operation, **refusal)
        return self._result(operation, **getattr(self, "_" + operation)(
            arguments))

    def _result(self, operation, failure=None, error=None, dialog=None,
                data=None, windows=(), notes=()):
        return {"ok": failure is None, "operation": operation,
                "failure": failure, "error": error, "dialog": dialog,
                "ide": {"pid": self.pid, "title": title(self.project),
                        "project": self.project},
                "windows": list(windows), "notes": list(notes),
                "data": data or {}, "elapsed_s": 0.1}

    def _find(self, _arguments):
        return {"data": {"windows": self.windows}}

    def _save(self, _arguments):
        for change in self.unsaved:
            change()
        self.unsaved = []
        return {}

    def _rebuild(self, _arguments):
        notes = [] if self.built["complete"] else [
            "the build view shows fewer rows than it counts; the rows it "
            "has not made are missing"]
        return {"data": dict(self.built), "notes": notes, "windows": [
            dict(YES_NO, meaning="rebuild_confirmation", text="Rebuild?")]}

    def _import_xml(self, arguments):
        path = arguments["path"]
        with open(path, "rb") as handle:
            self.seen[path] = handle.read()
        for unit in Source(path).units:
            self.unsaved.append(lambda unit=unit: self._write_body(unit))
        return {"data": {"overwrote": True}, "windows": [
            dict(OK_BOX, meaning="progress", answer=None, text=""),
            dict(OK_BOX, meaning="import_done", text="Imported.")]}

    def _import_sizing(self, arguments):
        """What the file adds the fake does not make; a test that wants it
        made hands in `on_sizing`, which is done when the IDE saves."""
        path = arguments["path"]
        with open(path, "rb") as handle:
            self.seen[path] = handle.read()
        if self.on_sizing is not None:
            self.unsaved.append(self.on_sizing)
        return {"data": dict(self.sizing), "windows": [
            dict(YES_NO, meaning="sizing_confirmation", text="Import?"),
            dict(OK_BOX, meaning="sizing_done", text="Imported.")]}

    def _add_rack_units(self, arguments):
        """The units the fake does not make either; a test that wants
        them made hands in `on_units`, done when the IDE saves. It says
        what an IDE says it named and numbered them."""
        models = arguments["models"]
        if self.on_units is not None:
            self.unsaved.append(lambda: self.on_units(models))
        return {"data": {"added": [
            {"model": model, "name": "N%d" % number, "number": str(number)}
            for number, model in enumerate(models, 1)]}}

    def _set_option_board(self, arguments):
        slot, board = arguments["slot"], arguments["board"]
        if self.on_board is not None:
            self.unsaved.append(lambda: self.on_board(slot, board))
        return {"data": {"offered": ["未安裝", board[:-2]],
                         "was": ["未安裝"], "now": board[:-2]}}

    def _close_project(self, _arguments):
        """The IDE lets go of the project, unless told to keep its lock. A
        test that wants it to write the project as it closes hands in
        `on_close`."""
        self.closed = True
        if self.on_close is not None:
            self.on_close()
        lock = os.path.join(self.entry, "%d.applicationlock" % self.pid)
        if not self.keeps_lock and os.path.exists(lock):
            os.remove(lock)
        return {}

    def _open_listed(self, arguments):
        if not self.closed:
            return {"failure": "no_window",
                    "error": "no IDE window of the process shows its start "
                    "page"}
        self.closed = False
        if self.takes_lock:
            open(os.path.join(self.entry, "%d.applicationlock" % self.pid),
                 "w").close()
        return {}

    def _delete_units(self, arguments):
        labels = arguments["labels"]
        self.unsaved.extend(lambda label=label: self._drop(label)
                            for label in labels)
        return {"data": {"deleted": list(labels)}, "windows": [
            dict(YES_NO, meaning="delete_question",
                 text="Delete the following?\n" + label)
            for label in labels]}

    def _delete_types(self, arguments):
        names = arguments["names"]
        self.unsaved.extend(lambda name=name: self._drop_type(name)
                            for name in names)
        return {"data": {"deleted": list(names)}}

    def _drop_type(self, name):
        """Take the data type of this name out of its payload."""
        project = Project(DirContainer(self.entry))
        for root in units.program_roots(project.top):
            for entity in root.data_types:
                path = os.path.join(self.entry, entity.id + ".xml")
                with open(path, "rb") as handle:
                    original = handle.read()
                nodes = datatypes.decode(original)
                for node in nodes:
                    node.children[:] = [child for child in node.children
                                        if child.get("Name") != name]
                with open(path, "wb") as handle:
                    handle.write(datatypes.encode(nodes, original))

    def _write_body(self, said):
        """Put a unit's body where the store folder keeps it. A unit the
        project does not have is not made: the fake creates nothing."""
        project = Project(DirContainer(self.entry))
        wanted = qualified(said.namespace, said.name)
        for unit in _units(project):
            if qualified(unit.namespace, unit.name) == wanted:
                path = os.path.join(self.entry, unit.bodies[0].id + ".xml")
                with open(path, "rb") as handle:
                    original = handle.read()
                with open(path, "wb") as handle:
                    handle.write(body.splice(
                        said.body.replace("\n", "\r\n"), original))

    def _drop(self, label):
        """Take the unit with this tree label out of the index."""
        path = os.path.join(self.entry,
                            os.path.basename(self.entry) + ".oem")
        tree = ET.parse(path)
        for holder in tree.iter("ChildEntities"):
            for node in list(holder):
                if node.get("type") in units.KINDS and tree_label(
                        node.get("name"), node.get("namespace")) == label:
                    holder.remove(node)
        tree.write(path, encoding="utf-8", xml_declaration=True)


def _units(project):
    return [unit for root in units.program_roots(project.top)
            for unit in root.units]
