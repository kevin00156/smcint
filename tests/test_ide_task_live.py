"""The task tier: the helper reached as a command reaches it, through the
scheduled task, from a session that is not elevated (SPEC D10, D14).

It is skipped unless asked for. From an ordinary prompt in an interactive
session:

    smcint setup
    set SMCINT_TASK_TESTS=1
    python -m pytest tests/test_ide_task_live.py -v -s

`smcint setup` has to have been run for the code of this checkout: a helper
of another version refuses, and every test here then fails saying so.

It works on the project the IDE tier works on (tests/test_ide_live.py) and
by that tier's rules: a copy of the demo fixture named `smcint-helper-test`,
every request naming that project and its process, an IDE that already shows
it used and one started on a fresh copy otherwise, which adds an entry to the
IDE's store (SPEC 9.1 F3) that nothing here removes.

Not being elevated, this tier cannot close the IDE. It leaves it open and
says which one; the IDE tier, run afterwards, uses that IDE and closes it.

The tests are steps of one session and run in the order they are written.
"""
import glob
import json
import os
import shutil
import subprocess
import tempfile
import time

import pytest

from tests.projects import DEMO, open_project
from tests.test_ide_live import CLAMP, EXE, NAME, OPENS_WITHIN_S, OURS, \
    STORE, UNITS
from tests.whole import whole

pytestmark = pytest.mark.skipif(
    os.environ.get("SMCINT_TASK_TESTS") != "1",
    reason="the task tier wants SMCINT_TASK_TESTS=1")

MOTOR = "FB_Motor {Demo\\Drive}"
TIMINGS = []


class Session:
    def __init__(self, scratch):
        from smcint.ide import call
        self.call = call
        self.scratch = scratch
        self.project = None
        self.pid = None

    def ask(self, operation, **arguments):
        """One operation through the task; the helper's result."""
        started = time.monotonic()
        result = self.call.ask(operation, arguments)
        TIMINGS.append((operation, result["elapsed_s"],
                        time.monotonic() - started))
        return result

    def do(self, operation, **arguments):
        """An operation on the scratch project that has to work."""
        result = self.ask(operation, project=self.project, pid=self.pid,
                          **arguments)
        assert result["ok"], result
        return result

    def windows(self):
        return [window for window in self.ask("find")["data"]["windows"]
                if OURS.match(window["project"] or "")]

    def labels(self):
        return [item["path"][-1] for item in self.do("tree")["data"]["items"]]

    def index(self):
        """The index file of the store entry the IDE holds (SPEC 9.1
        F22), or None for an IDE that keeps the project in its file."""
        found = glob.glob(os.path.join(STORE, "*", "%d.applicationlock"
                                       % self.pid))
        if len(found) != 1:
            return None
        return glob.glob(os.path.join(os.path.dirname(found[0]), "*.oem"))[0]


def _started(session):
    copy = os.path.join(session.scratch, NAME + ".smc2")
    shutil.copyfile(DEMO, copy)
    subprocess.Popen([EXE, copy])
    deadline = time.monotonic() + OPENS_WITHIN_S
    while not session.windows():
        assert time.monotonic() < deadline, "the IDE did not open the copy"
        time.sleep(3)
    return session.windows()


def _loaded(session):
    deadline = time.monotonic() + OPENS_WITHIN_S
    seen = []
    while len(seen) < 3 or len(set(seen[-3:])) != 1 or not seen[-1]:
        assert time.monotonic() < deadline, "the project did not load"
        time.sleep(3)
        result = session.ask("tree", project=session.project,
                             pid=session.pid)
        seen.append(len(result["data"].get("items", ())))


@pytest.fixture(scope="module")
def ide():
    scratch = os.environ.get("SMCINT_IDE_SCRATCH") \
        or tempfile.mkdtemp(prefix="smcint-task-")
    session = Session(scratch)
    found = session.windows() or _started(session)
    assert len(found) == 1, found
    session.project, session.pid = found[0]["project"], found[0]["pid"]
    _loaded(session)
    yield session
    print("\ntask tier: project %s, process %d, left open; index %s"
          % (session.project, session.pid, session.index()))
    for operation, helper_s, whole_s in TIMINGS:
        print("  %-12s helper %5.1f s, with the task %5.1f s"
              % (operation, helper_s, whole_s))


def test_find_through_the_task_sees_the_ide_and_its_project(ide):
    result = ide.ask("find")

    assert result["ok"] and result["code"]
    assert [(window["pid"], window["start_page"])
            for window in result["data"]["windows"]
            if window["project"] == ide.project] == [(ide.pid, False)]


def test_the_whole_demo_is_imported_over_whatever_was_there(ide):
    path = os.path.join(ide.scratch, "whole.xml")
    with open(path, "wb") as handle:
        handle.write(whole(open_project(DEMO)))

    result = ide.do("import_xml", path=path)

    assert [window["meaning"] for window in result["windows"]][-1] \
        == "import_done"
    assert all(label in ide.labels() for label in UNITS)


def test_a_save_moves_the_index_only_when_there_is_something_to_save(ide):
    """What a command can wait for after a save, and what it cannot."""
    index = ide.index()
    if index is None:
        pytest.skip("this IDE keeps the project in its file, not the store")
    before = os.path.getmtime(index)

    ide.do("save")
    changed = os.path.getmtime(index)
    ide.do("save")

    assert changed > before
    assert os.path.getmtime(index) == changed


def test_a_unit_is_deleted_by_a_helper_the_task_started(ide):
    """The tree has to hold the keyboard focus for Edit > Delete to act
    (SPEC 9.1 F25), and this helper has no console and no window."""
    result = ide.do("delete_units", labels=[CLAMP])

    assert result["data"] == {"deleted": [CLAMP]}
    assert [window["meaning"] for window in result["windows"]] \
        == ["delete_question"]
    assert CLAMP not in ide.labels()


def test_a_request_left_longer_than_the_bound_is_not_carried_out(ide):
    from smcint.ide import exchange, scheduler, taskxml, version
    ident = "5ca1ab1e" * 4
    folder = exchange.folder()
    request = os.path.join(folder, exchange.REQUEST)
    answer = os.path.join(folder, exchange.result_name(ident))
    with open(request, "wb") as handle:
        handle.write(exchange.written(
            ident, version.of(), "delete_units",
            {"project": ide.project, "pid": ide.pid, "labels": [MOTOR]}))
    then = time.time() - exchange.MAX_AGE_S - 5
    os.utime(request, (then, then))

    try:
        scheduler.run(taskxml.NAME)
        deadline = time.monotonic() + exchange.MAX_AGE_S
        result = None
        while result is None:
            assert time.monotonic() < deadline, "no helper answered"
            time.sleep(0.5)
            try:
                with open(answer, encoding="utf-8") as handle:
                    result = json.load(handle)
            except (OSError, ValueError):
                pass
    finally:
        os.remove(request)
        if os.path.exists(answer):
            os.remove(answer)

    assert (result["ok"], result["failure"]) == (False, "request")
    assert "given up waiting" in result["error"]
    assert result["windows"] == []
    assert MOTOR in ide.labels()


def test_the_demo_is_put_back_and_saved(ide):
    ide.do("import_xml", path=os.path.join(ide.scratch, "whole.xml"))
    ide.do("save")

    assert all(label in ide.labels() for label in UNITS)
