"""`store new`: a project made by an IDE that is started for it (SPEC 4.1,
6.5).

The command is ok only when the store then holds one new project of the
name, held by the IDE that made it, whose controller reads back as what
was asked for. Whatever it comes to, it says what became of the IDE it
started.
"""
import dataclasses
import json

import pytest

from smcint.cli import main
from smcint.ide import request
from tests import stores
from tests.stores import DEMO_ID
from tests.worlds import world

PID = 5000
LINE = "11111111-aaaa-0000-0000-000000000000"
# The demo is a project for this controller, and is what the IDE of these
# tests makes whatever it is asked for.
NEW = ["store", "new", "--store", "Press", "--device", "NX1P2-1040DT",
       "--unit-version", "1.40"]


class Maker:
    """An IDE that is started to make a project: `ask` to a command.

    Asked to make one, it puts the demo into the store under the name and
    holds it; `fails` has it stop before Create, or after it when
    `created` says so. Every request is read as the helper would read it.
    """

    def __init__(self, store, fails=None, created=False, holds=True):
        self.store = store
        self.fails = fails
        self.created = created
        self.holds = holds
        self.asked = []
        self.alive = set()

    @property
    def operations(self):
        return [operation for operation, _arguments in self.asked]

    def __call__(self, operation, arguments=None, timeout=None):
        arguments = arguments or {}
        self.asked.append((operation, arguments))
        request.parse(json.dumps({"operation": operation,
                                  "arguments": arguments}).encode())
        return getattr(self, "_" + operation)(arguments)

    def _result(self, operation, failure=None, error=None, data=None):
        return {"ok": failure is None, "operation": operation,
                "failure": failure, "error": error, "dialog": None,
                "ide": {"pid": PID, "title": "", "project": None},
                "windows": [], "notes": [], "data": data or {},
                "elapsed_s": 0.1}

    def _new_project(self, arguments):
        self.alive.add(PID)
        if self.fails:
            return self._result("new_project", "failed", self.fails,
                                {"pid": PID, "created": self.created})
        entry = stores.unpacked(self.store, arguments["name"])
        if self.holds:
            stores.lock(entry, PID)
        return self._result("new_project",
                            data={"pid": PID, "created": True})

    def _save(self, arguments):
        assert (arguments["project"], arguments["pid"]) == ("Press", PID)
        return self._result("save")

    def _find(self, _arguments):
        return self._result("find", data={"windows": [
            {"pid": PID, "title": "Sysmac Studio (64bit)", "project": None,
             "start_page": True}]})

    def _close_start_page(self, arguments):
        self.alive.discard(arguments["pid"])
        return self._result("close_start_page")


@pytest.fixture
def store(tmp_path):
    (tmp_path / "store").mkdir()
    return tmp_path / "store"


def run(capsys, store, maker, *argv):
    surroundings = dataclasses.replace(
        world(store, ask=maker), is_ide=lambda pid: pid in maker.alive)
    code = main(list(argv) + ["--json"], surroundings)
    return code, json.loads(capsys.readouterr().out)


def test_the_project_is_made_saved_and_read_back(capsys, store):
    maker = Maker(store)

    code, record = run(capsys, store, maker, *NEW)

    assert code == 0 and record["command"] == "store new"
    assert maker.asked == [
        ("new_project", {"name": "Press", "model": "NX1P2",
                         "detail": "1040DT", "version": "1.40"}),
        ("save", {"project": "Press", "pid": PID})]
    data = record["data"]
    assert (data["name"], data["id"], data["pid"]) == ("Press", DEMO_ID, PID)
    assert (data["model"], data["detail"], data["version"]) \
        == ("NX1P2", "1040DT", "1.40")
    assert record["ide"]["pid"] == PID
    assert "is left open" in record["messages"][0]["text"]


def test_a_name_the_list_has_already_starts_nothing(capsys, store):
    stores.bare(store, LINE, "Press")
    maker = Maker(store)

    code, record = run(capsys, store, maker, *NEW)

    assert code == 1 and maker.asked == []
    assert "has a project named 'Press' already (%s)" % LINE \
        in record["error"]


def test_a_form_that_did_not_take_closes_the_ide_that_was_started(
        capsys, store):
    maker = Maker(store, fails="the form did not come to say what was "
                  "asked for, so Create was not pressed")

    code, record = run(capsys, store, maker, *NEW)

    assert code == 1
    assert maker.operations == ["new_project", "find", "close_start_page"]
    assert "Create was not pressed" in record["error"]
    assert record["error"].endswith("no project was made, and the IDE that "
                                    "was started is closed again")


def test_an_ide_that_was_told_to_create_is_left_and_said_to_be(
        capsys, store):
    maker = Maker(store, fails="the IDE did not show the project",
                  created=True)

    code, record = run(capsys, store, maker, *NEW)

    assert code == 1 and maker.operations == ["new_project"]
    assert "the IDE that was started (process %d) is still open and may " \
        "show the new project, which was not saved" % PID in record["error"]


def test_a_controller_that_reads_back_as_another_is_not_ok(capsys, store):
    maker = Maker(store)

    code, record = run(capsys, store, maker, "store", "new", "--store",
                       "Press", "--device", "NX1P2-1040DT",
                       "--unit-version", "1.47")

    assert code == 1
    assert "does not read back as what was asked for" in record["error"]
    assert "'version': '1.40'" in record["error"]
    assert record["data"]["id"] == DEMO_ID
    assert "is still open on the project" in record["error"]


def test_a_project_the_ide_does_not_hold_is_not_taken_for_the_one_made(
        capsys, store):
    maker = Maker(store, holds=False)

    code, record = run(capsys, store, maker, *NEW)

    assert code == 1
    assert "the store holds 0 new projects named 'Press' that this IDE " \
        "has open" in record["error"]


@pytest.mark.parametrize("argv", [
    ["store", "new"],
    ["store", "new", "--store", "Press", "--device", "NX1P2-1040DT"],
    ["store", "new", "--store", "Press", "--unit-version", "1.40"],
    ["store", "new", "--device", "NX1P2-1040DT", "--unit-version", "1.40"],
    ["store", "new", "--store", " Press", "--device", "NX1P2-1040DT",
     "--unit-version", "1.40"],
    ["store", "new", "--store", "Press", "--device", "NX1P2",
     "--unit-version", "1.40"],
    ["store", "new", "--store", "Press", "--device", "nx1p2-1040dt",
     "--unit-version", "1.40"],
    ["store", "new", "--store", "Press", "--device", "NX1P2-1040DT",
     "--unit-version", "1.4"],
    ["store", "new", "--store", "Press", "--device", "NX1P2-1040DT",
     "--unit-version", "1.40", "--project", "P.smc2"],
])
def test_a_wrong_command_line_exits_two(capsys, argv):
    with pytest.raises(SystemExit) as stopped:
        main(argv)

    assert stopped.value.code == 2
    assert "usage: smcint" in capsys.readouterr().err
