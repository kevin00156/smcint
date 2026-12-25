"""The IDE tier: each helper operation against a real Sysmac Studio (SPEC
D14).

It is skipped unless asked for, and unless elevated, because the IDE is
(SPEC 9.1 F5). From an elevated prompt in an interactive session:

    set SMCINT_IDE_TESTS=1
    python -m pytest tests/test_ide_live.py -v -s

Run this file alone that way, not the whole of `tests`: the other tests
keep their temporary folders under pytest's own, and what an elevated run
leaves there stops the next ordinary run.

It works on one project only, a copy of the demo fixture that it names
`smcint-helper-test`, and on no other window: every request names that
project, and the helper touches nothing else. An IDE that already shows
that project is used; otherwise one is started on a fresh copy. Either is
saved and closed at the end.

A start by path makes the IDE add an entry to its store (SPEC 9.1 F3),
named after the file, with `_1`, `_2` and so on once the name is taken.
This tier removes none of them and names the one it worked on when it is
done. `SMCINT_IDE_KEEP=1` leaves the IDE open, for the next run to use
without adding another.

`SMCINT_IDE_SCRATCH` is the folder for the copy and the request files (a
temporary one when unset); `SMCINT_IDE_EXE` is the IDE to start.

The tests are steps of one session and run in the order they are written.
The first import sends the whole demo, so that the project is the demo
whatever an earlier run left in it.
"""
import ctypes
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

import pytest

from smcint.project.container import open_container
from smcint.project.index import Project
from smcint.sync.compare import compare
from smcint.sync.export import export
from smcint.sync.plan import plan
from tests.projects import DEMO, open_project
from tests.test_export_compare import edit
from tests.whole import whole

NAME = "smcint-helper-test"
OURS = re.compile(re.escape(NAME) + r"(_\d+)?$")
EXE = os.environ.get(
    "SMCINT_IDE_EXE",
    r"C:\Program Files\OMRON\Sysmac Studio\SysmacStudio.exe")
STORE = r"C:\OMRON\Data\Solution"
PROGRAM = "POUs/Programs/PRG_Demo.st"
CLAMP = "FC_Clamp {Demo\\Math}"
UNITS = ["PRG_Demo", CLAMP, "FB_Motor {Demo\\Drive}"]
LADDER = "Program0"
SEED = "smcint_seeded_error := 1;"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

OPENS_WITHIN_S = 300
CLOSES_WITHIN_S = 30
WM_CLOSE = 0x0010


def _elevated():
    return os.name == "nt" and bool(ctypes.windll.shell32.IsUserAnAdmin())


pytestmark = [
    pytest.mark.skipif(os.environ.get("SMCINT_IDE_TESTS") != "1",
                       reason="the IDE tier wants SMCINT_IDE_TESTS=1"),
    pytest.mark.skipif(not _elevated(),
                       reason="the IDE tier needs an elevated session"),
]

TIMINGS = []


class Session:
    """The scratch folder and the IDE on the scratch project."""

    def __init__(self, scratch):
        self.scratch = scratch
        self.asked = 0
        self.project = None
        self.pid = None

    def ask(self, operation, **arguments):
        """One helper run through its entry point; exit code and result."""
        self.asked += 1
        stem = os.path.join(self.scratch,
                            "%02d-%s" % (self.asked, operation))
        with open(stem + ".request.json", "w", encoding="utf-8") as handle:
            json.dump({"operation": operation, "arguments": arguments},
                      handle)
        done = subprocess.run(
            [sys.executable, "-m", "smcint.ide", stem + ".request.json",
             stem + ".result.json"], cwd=REPO, capture_output=True, text=True)
        with open(stem + ".result.json", encoding="utf-8") as handle:
            result = json.load(handle)
        TIMINGS.append((operation, result["elapsed_s"], done.returncode))
        return done.returncode, result

    def do(self, operation, **arguments):
        """A helper run on the scratch project that has to work."""
        code, result = self.ask(operation, project=self.project,
                                **arguments)
        assert (code, result["error"]) == (0, None), result
        return result

    def windows(self):
        """The IDE windows that show the scratch project."""
        _code, result = self.ask("find")
        return [window for window in result["data"]["windows"]
                if OURS.match(window["project"] or "")]

    def labels(self):
        return [item["path"][-1] for item in self.do("tree")["data"]["items"]]

    def store_entry(self):
        """The store folder the IDE holds, by its lock file (SPEC 9.1 F22);
        None for an IDE that keeps the project in its file instead."""
        locks = glob.glob(os.path.join(STORE, "*",
                                       "%d.applicationlock" % self.pid))
        return os.path.dirname(locks[0]) if len(locks) == 1 else None

    def text(self, change):
        """The demo's text with one file changed; its folder and the XML
        that sends the change."""
        folder = os.path.join(self.scratch, "text-%02d" % self.asked)
        shutil.rmtree(folder, ignore_errors=True)
        project = open_project(DEMO)
        export(project, folder)
        edit(folder, PROGRAM, change)
        made = plan(project, folder)
        assert made.outcome.ok and made.xml
        path = os.path.join(self.scratch, "import-%02d.xml" % self.asked)
        with open(path, "wb") as handle:
            handle.write(made.xml)
        return folder, path


def _started(session):
    """Start the IDE on a fresh copy of the demo; the windows showing it."""
    copy = os.path.join(session.scratch, NAME + ".smc2")
    shutil.copyfile(DEMO, copy)
    subprocess.Popen([EXE, copy])
    deadline = time.monotonic() + OPENS_WITHIN_S
    while not session.windows():
        assert time.monotonic() < deadline, "the IDE did not open the copy"
        time.sleep(3)
    return session.windows()


def _loaded(session):
    """Wait until the project tree has stopped growing.

    The window and its menus are there long before the project is, and a
    command sent during the load is lost.
    """
    deadline = time.monotonic() + OPENS_WITHIN_S
    seen = []
    while len(seen) < 3 or len(set(seen[-3:])) != 1 or not seen[-1]:
        assert time.monotonic() < deadline, "the project did not load"
        time.sleep(3)
        code, result = session.ask("tree", project=session.project)
        seen.append(len(result["data"].get("items", ())) if code == 0 else 0)


def _closed(session):
    """Close the IDE on the scratch project: ask, wait, then end it."""
    session.do("save")
    for hwnd in _main_windows(session.pid):
        ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    deadline = time.monotonic() + CLOSES_WITHIN_S
    while _alive(session.pid) and time.monotonic() < deadline:
        time.sleep(1)
    if _alive(session.pid):
        subprocess.run(["taskkill", "/PID", str(session.pid), "/F"],
                       capture_output=True)


def _main_windows(pid):
    from smcint.ide.desktop import Desktop
    return [main.hwnd for main in Desktop().main_windows()
            if main.pid == pid]


def _alive(pid):
    listed = subprocess.run(
        ["tasklist", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH"],
        capture_output=True, text=True).stdout
    return '"%d"' % pid in listed


@pytest.fixture(scope="module")
def ide():
    # Not pytest's own temporary folder: what an elevated run makes there,
    # the next run that is not elevated cannot clear away, and fails on.
    scratch = os.environ.get("SMCINT_IDE_SCRATCH") \
        or tempfile.mkdtemp(prefix="smcint-ide-")
    scratch = os.path.join(scratch, time.strftime("run-%H%M%S"))
    os.makedirs(scratch)
    session = Session(scratch)
    found = session.windows() or _started(session)
    assert len(found) == 1, found
    session.project, session.pid = found[0]["project"], found[0]["pid"]
    _loaded(session)
    yield session
    print("\nIDE tier: project %s, process %d, store entry %s, requests "
          "in %s" % (session.project, session.pid, session.store_entry(),
                     scratch))
    for operation, seconds, code in TIMINGS:
        print("  %-12s %6.1f s  exit %d" % (operation, seconds, code))
    if os.environ.get("SMCINT_IDE_KEEP") != "1":
        _closed(session)


def test_find_sees_the_ide_and_the_project_it_has_open(ide):
    code, result = ide.ask("find")

    assert code == 0
    assert [(window["pid"], window["start_page"])
            for window in result["data"]["windows"]
            if window["project"] == ide.project] == [(ide.pid, False)]


def test_a_project_no_ide_has_open_is_refused_and_nothing_is_touched(ide):
    code, result = ide.ask("save", project="smcint-no-such-project")

    assert code == 4
    assert result["failure"] == "no_window"
    assert ide.project in result["error"]


def test_the_whole_demo_is_imported_over_whatever_was_there(ide):
    path = os.path.join(ide.scratch, "whole.xml")
    with open(path, "wb") as handle:
        handle.write(whole(open_project(DEMO)))

    result = ide.do("import_xml", path=path)

    assert [window["meaning"] for window in result["windows"]][-1] \
        == "import_done"
    assert result["windows"][-1]["answer"]


def test_the_tree_lists_the_demo_s_units_by_their_labels(ide):
    items = ide.do("tree")["data"]["items"]
    labels = [item["path"][-1] for item in items]

    assert len(items) > 30
    assert all(label in labels for label in UNITS)
    assert all(label == label.strip() for label in labels)
    # The folder's label is the display language's ("POU" in Japanese).
    folders = {item["path"][1] for item in items
               if item["path"][-1] in UNITS}
    assert len(folders) == 1


def test_save_is_over_when_the_store_holds_the_project(ide):
    before = time.time()

    ide.do("save")

    entry = ide.store_entry()
    if entry is None:
        pytest.skip("this IDE keeps the project in its file, not the store")
    index = glob.glob(os.path.join(entry, "*.oem"))
    assert len(index) == 1 and os.path.getmtime(index[0]) >= before - 1


def test_an_edited_text_is_imported_and_is_what_the_ide_then_saves(ide):
    marker = "// smcint helper tier %d" % time.time()
    folder, path = ide.text(lambda text: text + "\r\n" + marker)

    result = ide.do("import_xml", path=path)
    ide.do("save")

    meanings = [window["meaning"] for window in result["windows"]]
    assert result["data"] == {"overwrote": True}
    assert "compare_window" in meanings and meanings[-1] == "import_done"
    entry = ide.store_entry()
    if entry is None:
        pytest.skip("this IDE keeps the project in its file, not the store")
    outcome = compare(Project(open_container(entry)), folder)
    assert outcome.data["changes"] == [], outcome.data["changes"]


def test_a_rebuild_of_the_demo_reports_nothing(ide):
    data = ide.do("rebuild")["data"]

    assert (data["errors"], data["warnings"], data["rows"]) == (0, 0, [])
    assert data["seconds"] >= 20


def test_a_seeded_error_is_reported_in_its_unit_on_its_line(ide):
    folder, path = ide.text(lambda text: text + "\r\n" + SEED)
    with open(os.path.join(folder, *PROGRAM.split("/")), "rb") as handle:
        body = handle.read().decode("utf-8").split(
            "// === IMPLEMENTATION ===\r\n")[1]
    line = body.split("\r\n").index(SEED) + 1

    imported = ide.do("import_xml", path=path)
    data = ide.do("rebuild")["data"]

    assert imported["data"] == {"overwrote": True}
    assert (data["errors"], data["complete"]) == (1, True)
    assert [(row["program"], row["line"], row["column"])
            for row in data["rows"]] == [("PRG_Demo", line, 1)]
    assert "smcint_seeded_error" in data["rows"][0]["description"]


def test_a_unit_in_a_namespace_is_deleted_and_leaves_the_tree(ide):
    assert CLAMP in ide.labels()

    result = ide.do("delete_units", labels=[CLAMP])

    assert result["data"] == {"deleted": [CLAMP]}
    assert [(window["meaning"], window["answer"] == window["buttons"][0])
            for window in result["windows"]] == [("delete_question", True)]
    assert CLAMP in result["windows"][0]["text"]
    labels = ide.labels()
    assert CLAMP not in labels
    assert all(label in labels for label in UNITS if label != CLAMP)


def test_a_unit_that_is_gone_cannot_be_deleted_again(ide):
    code, result = ide.ask("delete_units", project=ide.project,
                           labels=[CLAMP])

    assert code == 1
    assert result["data"] == {"deleted": []}
    assert result["windows"] == []


def test_an_axis_is_not_a_unit_and_is_not_deleted(ide):
    axis = next(label for label in ide.labels() if label.startswith("X ("))

    code, result = ide.ask("delete_units", project=ide.project,
                           labels=[axis])

    assert code == 1
    assert "0 units" in result["error"]
    assert result["windows"] == []
    assert axis in ide.labels()


def test_the_demo_is_put_back_and_saved(ide):
    path = os.path.join(ide.scratch, "whole.xml")

    ide.do("import_xml", path=path)
    ide.do("save")

    assert all(label in ide.labels() for label in UNITS)


def test_a_program_a_task_runs_is_deleted_from_both_its_places(ide):
    """The last step: the demo's text cannot put a ladder program back."""
    if LADDER not in ide.labels():
        pytest.skip("an earlier run on this IDE has deleted it")
    assert ide.labels().count(LADDER) == 2

    result = ide.do("delete_units", labels=[LADDER])

    assert result["data"] == {"deleted": [LADDER]}
    assert [window["meaning"] for window in result["windows"]] \
        == ["delete_question"]
    assert LADDER not in ide.labels()
    ide.do("save")
