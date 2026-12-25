"""verify: import, export, compare, check, and ok only if all four are
(SPEC 4.1).

The first three run for real on a project file no IDE has open. The check
is a stand-in here, since asking the compiler is tests/test_check_compiler.py's
to do: what is held is the order, that a step that is not ok is the last
one taken, and that the record says how far the run came.
"""
import dataclasses
import json
import os
import shutil

import pytest

import smcint.cli as cli
from smcint.installs import Install
from smcint.sync.export import export
from smcint.sync.outcome import INFO, Outcome
from tests import worlds
from tests.projects import DEMO, open_project
from tests.stores import DEMO_NAME
from tests.test_cli_open import Open
from tests.test_export_compare import edit

PROGRAM = "POUs/Programs/PRG_Demo.st"
COMPILER = Install("C:\\S", "1.63.0.1", None, "nexcc")


class Line:
    """The demo as a project file nobody has open, and its text."""

    def __init__(self, tmp_path, capsys, monkeypatch):
        self.capsys = capsys
        self.file = str(tmp_path / "Line.smc2")
        shutil.copyfile(DEMO, self.file)
        self.text = str(tmp_path / "text")
        export(open_project(self.file), self.text)
        os.makedirs(tmp_path / "store")
        self.world = worlds.world(tmp_path / "store", installs=[COMPILER])
        self.checked = []
        self.check = Outcome({"errors": 0})
        monkeypatch.setitem(cli.COMMANDS, "check", self._check)

    def _check(self, run):
        self.checked.append(run.ns.unit)
        self.check.say(INFO, "ok is the vendor compiler taking the text")
        return self.check

    def verify(self, *argv):
        code = cli.main(["verify", "--project", self.file, "--sync-dir",
                         self.text, "--json", *argv], world=self.world)
        return code, json.loads(self.capsys.readouterr().out)


@pytest.fixture
def line(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return Line(tmp_path, capsys, monkeypatch)


def names(steps):
    return [step["step"] for step in steps]


def edited(line):
    edit(line.text, PROGRAM, lambda text: text + "\r\n// edited")


def test_without_yes_it_asks_and_does_nothing(line):
    edited(line)
    stamp = os.stat(line.file).st_mtime_ns

    code, record = line.verify()

    assert code == 1 and record["needs_input"]["arg"] == "yes"
    assert os.stat(line.file).st_mtime_ns == stamp and line.checked == []


def test_without_a_compiler_nothing_is_imported(line):
    edited(line)
    stamp = os.stat(line.file).st_mtime_ns
    line.world = worlds.world(os.path.dirname(line.file) + "/store")

    code, record = line.verify("-y")

    assert code == 4 and "none installed" in record["error"]
    assert os.stat(line.file).st_mtime_ns == stamp and line.checked == []


def test_a_step_that_stops_after_the_import_is_in_the_record(
        line, monkeypatch):
    edited(line)

    def no_compiler(run):
        raise cli.Stop("the compiler has gone", code=cli.EXIT_NO_IDE)

    monkeypatch.setitem(cli.COMMANDS, "check", no_compiler)

    code, record = line.verify("-y")

    assert code == 4 and record["error"] == "check: the compiler has gone"
    assert names(record["data"]["steps"]) == ["import", "export", "compare",
                                              "check"]
    assert [step["ok"] for step in record["data"]["steps"]] \
        == [True, True, True, False]


def test_through_an_open_ide_the_steps_are_the_same_and_it_is_named(
        tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    demo = Open(tmp_path, capsys)
    demo.world = dataclasses.replace(demo.world, installs=lambda: [COMPILER])
    demo.exported()
    edit(demo.text, PROGRAM, lambda text: text + "\r\n// edited")
    monkeypatch.setitem(cli.COMMANDS, "check",
                        lambda run: Outcome({"errors": 0}))

    code, record = demo.on("verify", "-y")

    assert code == 0, record["error"]
    assert names(record["data"]["steps"]) == ["import", "export", "compare",
                                              "check"]
    assert demo.ide.operations == ["save", "import_xml", "save", "save",
                                   "save"]
    assert record["ide"]["project"] == DEMO_NAME


def test_the_four_steps_run_in_order_and_all_being_ok_is_ok(line):
    edited(line)

    code, record = line.verify("-y")

    assert code == 0 and record["ok"] is True, record["error"]
    steps = record["data"]["steps"]
    assert names(steps) == ["import", "export", "compare", "check"]
    assert all(step["ok"] and step["error"] is None for step in steps)
    assert [row["unit"] for row in steps[0]["data"]["sent"]] == ["PRG_Demo"]
    assert steps[2]["data"]["changes"] == []
    assert line.checked == [[]]


def test_every_message_says_which_step_it_is_of(line):
    code, record = line.verify("-y")

    assert code == 0
    assert {"level": "info", "text": "check: ok is the vendor compiler "
            "taking the text"} in record["messages"]


def test_a_check_that_is_not_ok_makes_the_run_not_ok_after_the_import(line):
    edited(line)
    line.check.fail("1 unit(s) have an error: PRG_Demo")

    code, record = line.verify("-y")

    assert code == 1 and record["ok"] is False
    assert record["error"] == "check: 1 unit(s) have an error: PRG_Demo"
    steps = record["data"]["steps"]
    assert [step["ok"] for step in steps] == [True, True, True, False]
    assert steps[3] == {"step": "check", "ok": False, "data": {"errors": 0},
                        "error": "1 unit(s) have an error: PRG_Demo"}


def test_an_import_that_refuses_is_the_last_step_taken(line):
    os.makedirs(os.path.join(line.text, "Elsewhere"))
    with open(os.path.join(line.text, "Elsewhere", "Stray.st"), "w") as file:
        file.write("PROGRAM Stray\r\n// === IMPLEMENTATION ===\r\n")

    code, record = line.verify("-y")

    assert code == 1 and names(record["data"]["steps"]) == ["import"]
    assert record["error"].startswith("import: ")
    assert line.checked == []


def test_a_step_that_cannot_run_is_recorded_like_one_that_failed(line):
    shutil.rmtree(os.path.join(line.text, "POUs"))
    shutil.rmtree(os.path.join(line.text, "Data"))

    code, record = line.verify("-y")

    assert code == 1
    assert record["data"]["steps"][0]["ok"] is False
    assert "holds no .st file" in record["error"]


def test_a_compare_that_still_finds_a_difference_stops_before_the_check(
        line, monkeypatch):
    found = Outcome({"changes": [{"unit": "PRG_Demo", "state": "differs"}]})
    monkeypatch.setitem(cli.COMMANDS, "compare", lambda run: found)

    code, record = line.verify("-y")

    assert code == 1 and names(record["data"]["steps"]) == [
        "import", "export", "compare"]
    assert "project and text differ in PRG_Demo (differs)" in record["error"]
    assert line.checked == []
