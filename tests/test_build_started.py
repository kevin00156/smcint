"""build, on a project no IDE has open (SPEC 4.1, smcint/reach/started.py).

An IDE is started on a copy, rebuilds, and is closed again. What is held
here: the project itself is never what the IDE is given, the IDE is closed
whatever the build came to, and of the store only the entry this run made
is taken away.
"""
import dataclasses
import json
import os
import shutil
import zipfile

import pytest

from smcint.cli import main
from smcint.ide import request
from smcint.reach import started
from tests import stores
from tests.projects import DEMO
from tests.stores import DEMO_ID, DEMO_NAME
from tests.worlds import world

# The helper takes a project only at a full path on a drive
# (smcint/ide/request.py), and the fake reads a request as the helper does.
pytestmark = pytest.mark.skipif(
    os.name != "nt", reason="a build hands the helper a Windows path")

PID = 5000
NEW_ID = "11111111-2222-3333-4444-555555555555"
CHECKED = {"errors": 0, "warnings": 0, "rows": [], "complete": True}
CLEAN = {"errors": 0, "warnings": 0, "rows": [], "complete": True,
         "seconds": 21.0, "check": CHECKED}
ONE_ERROR = {"errors": 1, "warnings": 0, "complete": True, "seconds": 21.0,
             "rows": [{"program": "PRG_Demo", "description": "undefined",
                       "location": "line 3, column 1", "line": 3,
                       "column": 1}], "check": CHECKED}


class StartedIde:
    """The helper and an IDE that is not running until it is started.

    Started on a project file, it does what an IDE keeping its projects in
    its store does: makes an entry named after the file and holds it.
    `keeps_in_store=False` is the IDE that manages projects in their files
    and makes none.
    """

    def __init__(self, store, keeps_in_store=True):
        self.store = str(store)
        self.keeps_in_store = keeps_in_store
        self.asked = []
        self.running = set()
        self.failing = {}
        self.built = dict(CLEAN)
        self.given = None
        self.lock = None
        self.start_page = False

    @property
    def operations(self):
        return [operation for operation, _arguments in self.asked]

    def __call__(self, operation, arguments=None, timeout=None):
        arguments = dict(arguments or {})
        self.asked.append((operation, arguments))
        request.parse(json.dumps({"operation": operation,
                                  "arguments": arguments}).encode())
        if operation == "open" and getattr(self, "_stuck", None):
            return self._stuck(arguments)
        if operation in self.failing:
            return self._result(operation, **self.failing[operation])
        return self._result(operation,
                            data=getattr(self, "_" + operation)(arguments))

    def _result(self, operation, failure=None, error=None, dialog=None,
                data=None):
        return {"ok": failure is None, "operation": operation,
                "failure": failure, "error": error, "dialog": dialog,
                "ide": None, "windows": [], "notes": [], "data": data or {},
                "elapsed_s": 0.1}

    def _open(self, arguments):
        path = arguments["path"]
        name = os.path.splitext(os.path.basename(path))[0]
        with zipfile.ZipFile(path) as archive:
            self.given = {"path": path, "names": archive.namelist()}
        if self.keeps_in_store:
            self.lock = stores.lock(stores.bare(self.store, NEW_ID, name),
                                    PID)
        self.running.add(PID)
        return {"pid": PID, "project": name}

    def stuck_opening(self, dies=False):
        """Have `open` start the IDE and then fail: the IDE made its entry
        and never showed the project. With `dies` its process has ended by
        the time the helper answers."""
        def fail(arguments):
            self._open(arguments)
            if dies:
                self.running.discard(PID)
            return self._result(
                "open", failure="timeout", data={"pid": PID},
                error="no IDE window showed a project within 300 s")
        self._stuck = fail

    def _rebuild(self, arguments):
        assert arguments["pid"] == PID
        return dict(self.built)

    def _find(self, _arguments):
        if PID not in self.running:
            return {"windows": []}
        return {"windows": [{"pid": PID, "start_page": self.start_page,
                             "project": None if self.start_page else "x",
                             "title": "Sysmac Studio (64bit)"}]}

    def _close_start_page(self, arguments):
        assert arguments == {"pid": PID}
        return self._closed()

    def _close(self, arguments):
        assert (arguments["pid"], arguments["unsaved"]) == (PID, "discard")
        return self._closed()

    def _closed(self):
        if self.lock:
            os.remove(self.lock)
            beside = os.path.join(os.path.dirname(self.store), "History")
            os.makedirs(beside, exist_ok=True)
            open(os.path.join(beside, NEW_ID + "3D.xml"), "w").close()
        self.running.discard(PID)
        return {}


class Closed:
    """The demo as a store project and as a project file, neither open,
    in a folder the commands are run from."""

    def __init__(self, tmp_path, capsys, keeps_in_store=True):
        self.capsys = capsys
        self.store = tmp_path / "store"
        self.entry = stores.unpacked(self.store)
        self.file = str(tmp_path / "Line.smc2")
        shutil.copyfile(DEMO, self.file)
        self.ide = StartedIde(self.store, keeps_in_store)
        self.world = dataclasses.replace(
            world(self.store, ask=self.ide),
            is_ide=lambda pid: pid in self.ide.running)

    def build(self, *where):
        code = main(["build", *(where or ("--store", DEMO_NAME)), "--json"],
                    self.world)
        return code, json.loads(self.capsys.readouterr().out)

    def entries(self):
        return sorted(os.listdir(self.store))


@pytest.fixture
def demo(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return Closed(tmp_path, capsys)


def test_a_store_project_nobody_has_open_is_built_in_an_ide_started_for_it(
        demo):
    code, record = demo.build()

    assert code == 0 and record["ok"] is True, record["error"]
    assert demo.ide.operations == ["open", "rebuild", "find", "close"]
    assert record["data"]["errors"] == 0
    copy = record["ide"]["project"]
    assert copy.startswith("smcint-build-") and record["ide"]["pid"] == PID
    assert [message["level"] for message in record["messages"]] == ["info"]
    assert DEMO_NAME in record["messages"][0]["text"] \
        and copy in record["messages"][0]["text"]


def test_what_the_ide_is_given_is_a_copy_under_a_name_of_its_own(demo):
    demo.build()

    given = demo.ide.given
    assert os.path.basename(given["path"]).startswith("smcint-build-")
    assert DEMO_ID + "/" + DEMO_ID + ".oem" in given["names"]
    assert not os.path.exists(os.path.dirname(given["path"]))


def test_the_entry_the_ide_made_of_the_copy_is_gone_and_no_other(demo):
    stores.bare(demo.store, "99999999-0000-0000-0000-000000000000",
                "smcint-build-aaaaaaaa")
    before = demo.entries()

    demo.build()

    assert demo.entries() == before and demo.ide.running == set()


def test_what_the_ide_kept_beside_its_store_of_the_copy_goes_too(
        demo, tmp_path):
    beside = tmp_path / "History"
    beside.mkdir()
    (beside / (DEMO_ID + "3D.xml")).write_bytes(b"the user's")
    (beside / DEMO_ID).mkdir()

    demo.build()

    assert sorted(os.listdir(beside)) == [DEMO_ID, DEMO_ID + "3D.xml"]


def test_a_project_file_is_built_the_same_way_and_is_not_touched(demo):
    stamp = os.stat(demo.file).st_mtime_ns
    before = demo.entries()

    code, record = demo.build("--project", demo.file)

    assert code == 0 and demo.ide.operations == ["open", "rebuild", "find", "close"]
    assert demo.ide.given["path"] != demo.file
    assert os.stat(demo.file).st_mtime_ns == stamp
    assert "Line" in record["messages"][0]["text"]
    assert demo.entries() == before


def test_an_ide_that_manages_projects_in_their_files_leaves_no_entry(
        tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    demo = Closed(tmp_path, capsys, keeps_in_store=False)
    before = demo.entries()

    code, _record = demo.build()

    assert code == 0 and demo.entries() == before


def test_an_error_of_the_build_is_reported_in_the_file_of_the_text(demo):
    demo.ide.built = dict(ONE_ERROR)

    code, record = demo.build()

    assert code == 1 and record["error"] == "the build reports 1 error(s)"
    (diagnostic,) = record["data"]["diagnostics"]
    assert diagnostic["file"] == "POUs/Programs/PRG_Demo.st"
    assert diagnostic["line"] > 3
    assert demo.ide.operations == ["open", "rebuild", "find", "close"]


def test_a_build_that_fails_in_the_ide_still_has_the_ide_closed(demo):
    demo.ide.failing["rebuild"] = {"failure": "timeout",
                                   "error": "the build did not settle"}
    before = demo.entries()

    code, record = demo.build()

    assert code == 3 and "rebuild in the IDE failed" in record["error"]
    assert demo.ide.operations == ["open", "rebuild", "find", "close"]
    assert demo.entries() == before
    assert record["ide"]["project"].startswith("smcint-build-")


def test_an_ide_that_does_not_close_is_named_with_the_entry_it_keeps(demo):
    demo.ide.failing["close"] = {
        "failure": "dialog", "error": "a window was not expected",
        "dialog": {"title": "x", "text": "y", "buttons": ["OK"]}}

    code, record = demo.build()

    assert code == 0 and record["ok"] is True
    warnings = [message["text"] for message in record["messages"]
                if message["level"] == "warning"]
    assert len(warnings) == 3
    assert "closing the IDE that was started failed" in warnings[0]
    assert "(process %d) is still open on the copy" % PID in warnings[1]
    assert NEW_ID in warnings[2] and NEW_ID in demo.entries()


def test_an_ide_left_on_its_start_page_is_closed_by_its_process(demo):
    def rebuild_and_leave_the_project(arguments):
        demo.ide.start_page = True
        return dict(CLEAN)
    demo.ide._rebuild = rebuild_and_leave_the_project
    before = demo.entries()

    code, record = demo.build()

    assert code == 0 and record["ok"] is True
    assert demo.ide.operations == ["open", "rebuild", "find",
                                   "close_start_page"]
    assert PID not in demo.ide.running and demo.entries() == before
    assert not [message for message in record["messages"]
                if message["level"] == "warning"]


def test_a_build_that_fails_says_what_of_the_ide_is_still_there(demo):
    dialog = {"title": "x", "text": "y", "buttons": ["OK"]}
    demo.ide.failing["rebuild"] = {
        "failure": "failed", "dialog": dialog,
        "error": "Project > Rebuild Controller is disabled"}
    demo.ide.failing["close"] = {"failure": "dialog", "dialog": dialog,
                                 "error": "a window was not expected"}

    code, record = demo.build()

    assert code != 0 and record["ok"] is False
    assert "rebuild in the IDE failed" in record["error"]
    assert "closing the IDE that was started failed" in record["error"]
    assert "(process %d) is still open on the copy" % PID in record["error"]
    assert NEW_ID in record["error"] and NEW_ID in demo.entries()
    assert record["data"] == {"dialog": dialog}


def test_an_ide_that_does_not_start_ends_the_command_there(demo):
    demo.ide.failing["open"] = {"failure": "timeout",
                                "error": "no IDE window showed a project"}
    before = demo.entries()

    code, record = demo.build()

    assert code == 3 and "open in the IDE failed" in record["error"]
    assert demo.ide.operations == ["open"]
    assert demo.entries() == before


def test_an_ide_that_started_and_never_showed_the_copy_is_named(demo):
    demo.ide.stuck_opening()

    code, record = demo.build()

    assert code == 3 and demo.ide.operations == ["open"]
    assert "open in the IDE failed" in record["error"]
    assert "(process %d) is still open on the copy smcint-build-" % PID \
        in record["error"]
    assert "still in the IDE's store as smcint-build-" in record["error"]
    assert NEW_ID in demo.entries()


def test_an_ide_that_started_and_died_leaves_no_entry_behind(demo):
    before = demo.entries()
    demo.ide.stuck_opening(dies=True)

    code, record = demo.build()

    assert code == 3
    assert record["error"].endswith("within 300 s")
    assert demo.entries() == before


def test_a_window_that_is_not_the_copy_s_is_never_worked_in(demo):
    def another(arguments):
        return {"pid": 4242, "project": "Line"}

    demo.ide._open = another

    code, record = demo.build()

    assert code == 1 and demo.ide.operations == ["open"]
    assert "shows Line and not the copy smcint-build-" in record["error"]


def test_the_name_of_a_copy_is_one_the_helper_closes_without_saving():
    assert request.COPY.fullmatch(started.PREFIX + "0a1b2c3d")
    assert request.DISCARD == started.DISCARD


def test_with_no_helper_to_ask_the_build_is_exit_four(
        tmp_path, capsys, monkeypatch):
    from smcint.reach.errors import NoIde
    monkeypatch.chdir(tmp_path)
    demo = Closed(tmp_path, capsys)

    def nobody(operation, arguments=None, timeout=None):
        raise NoIde("the task smcint-helper is not registered; run "
                    "`smcint setup`")

    demo.world = dataclasses.replace(demo.world, ask=nobody)

    code, record = demo.build()

    assert code == 4 and "smcint setup" in record["error"]
