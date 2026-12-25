"""Which programs a task runs: read back from the tasks' file, compared,
and written into a project no IDE has open (SPEC 4.4, 6.1).

The demo's PrimaryTask runs its ladder program Program0, and PRG_Demo is
run by no task.
"""
import os
import re

import pytest

from smcint.project import tasks
from smcint.reach import where
from smcint.sync import taskruns
from smcint.sync.compare import compare
from smcint.sync.errors import TextError
from smcint.sync.plan import plan
from tests.test_direct_kinds import NEW_PROGRAM, write
from tests.test_export_compare import edit, locate
from tests.test_import_direct import Closed
from tests.test_import_open import Open

TASKS = taskruns.TASKS
_RUNS = re.compile(r"    RUNS\r\n(?:        \S+\r\n)*")


def runs(*names):
    """A change of the text: PrimaryTask runs these, whatever it ran."""
    return lambda text: _RUNS.sub(
        lambda _match: "    RUNS\r\n" + "".join(
            "        %s\r\n" % name for name in names), text, count=1)


@pytest.fixture(params=[where.FILE, where.STORE])
def demo(request, tmp_path):
    return Closed(tmp_path, request.param)


def held(demo):
    return taskruns.held(demo.place.project())["PrimaryTask"]


def test_the_file_says_the_runs_and_reads_back_as_them(demo):
    text = open(locate(demo.text, TASKS), encoding="utf-8").read()

    assert text.startswith(taskruns.HEADER + "\n")
    assert "IniFileTrackingId" not in text
    assert taskruns.parse(text) == {"PrimaryTask": ("Program0",)}
    assert held(demo).runs == ("Program0",)


def test_compare_names_the_task_and_both_lists(demo):
    edit(demo.text, TASKS, runs("Program0", "PRG_Demo"))

    outcome = compare(demo.place.project(), demo.text)

    assert [(row["unit"], row["kind"], row["state"])
            for row in outcome.data["changes"]] \
        == [("PrimaryTask", "task", "differs")]
    assert outcome.data["parameters"] == [{
        "path": TASKS, "parameter": "PrimaryTask/RUNS",
        "project": "Program0", "text": "Program0, PRG_Demo"}]


def test_a_program_put_into_a_task_runs_after_the_ones_before(demo):
    edit(demo.text, TASKS, runs("Program0", "PRG_Demo"))

    outcome = demo.run()

    assert outcome.ok, outcome.error
    task = held(demo)
    assert task.problem is None
    assert task.runs == ("Program0", "PRG_Demo")
    project = demo.place.project()
    program = next(entity for entity in project.top.walk()
                   if entity.name == "PRG_Demo" and entity.type == "Program")
    assert [each.id for each in tasks.running(project, program)] \
        == [task.entity.id]
    assert compare(project, demo.text).data["changes"] == []
    assert any("not yet been seen" in message["text"]
               for message in outcome.messages)


def test_a_task_runs_them_in_the_order_the_file_gives(demo):
    edit(demo.text, TASKS, runs("PRG_Demo", "Program0"))

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert held(demo).runs == ("PRG_Demo", "Program0")
    data = demo.place.project().payload(held(demo).entity).decode("utf-8-sig")
    assert re.findall(r'ProgramName="(\w+)"[^>]*SequenceNumber="(\d)"',
                      data) == [("PRG_Demo", "1"), ("Program0", "2")]


def test_a_new_program_can_be_run_by_a_task_in_the_same_import(demo):
    write(demo.text, "POUs/Programs/PRG_New.st", NEW_PROGRAM)
    edit(demo.text, TASKS, runs("Program0", "PRG_New"))

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert held(demo).runs == ("Program0", "PRG_New")
    assert not any("no task runs it" in message["text"]
                   for message in outcome.messages)


def test_a_program_taken_out_of_its_task_and_deleted_goes_from_both(demo):
    edit(demo.text, TASKS, runs("PRG_Demo"))
    assert demo.run().ok
    edit(demo.text, TASKS, runs("Program0"))
    os.remove(locate(demo.text, "POUs/Programs/PRG_Demo.st"))

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert held(demo).runs == ("Program0",)
    assert [row["unit"] for row in outcome.data["deleted"]] == ["PRG_Demo"]


@pytest.mark.parametrize("change, why", [
    (runs("Program0", "PRG_Nothing"), "PRG_Nothing is no program"),
    (runs("Program0", "Program0"), "names Program0 twice"),
    (runs(), "it would run no program"),
    (lambda text: text.replace("TASK PrimaryTask", "TASK OtherTask"),
     "no task named OtherTask"),
])
def test_what_no_task_can_run_is_refused_and_nothing_is_written(
        demo, change, why):
    edit(demo.text, TASKS, change)
    before = demo.entries()

    outcome = demo.run()

    assert not outcome.ok
    assert why in outcome.error
    assert demo.entries() == before


def test_a_program_still_listed_is_not_deleted(demo):
    edit(demo.text, TASKS, runs("Program0", "PRG_Demo"))
    assert demo.run().ok
    os.remove(locate(demo.text, "POUs/Programs/PRG_Demo.st"))
    before = demo.entries()

    outcome = demo.run()

    assert not outcome.ok
    assert "the task PrimaryTask runs PRG_Demo" in outcome.error
    assert demo.entries() == before


def test_a_file_of_an_older_export_leaves_every_task_alone(demo):
    edit(demo.text, TASKS, lambda text: runs("Program0", "PRG_Demo")(
        text).replace(taskruns.HEADER,
                      "// Written by smcint export for reading only: no "
                      "command reads this file back."))
    before = demo.entries()

    outcome = demo.run()

    assert outcome.ok
    assert demo.entries() == before
    assert any("export again" in message["text"]
               for message in outcome.messages)


def test_a_file_that_opens_with_another_line_is_not_read_and_says_so(demo):
    edit(demo.text, TASKS, lambda text: "// a note of my own\r\n" + runs(
        "Program0", "PRG_Demo")(text))
    before = demo.entries()

    outcome = demo.run()

    assert demo.entries() == before
    assert any("does not open with the line an export writes first"
               in message["text"] for message in outcome.messages)
    assert any("does not open with the line" in message["text"]
               for message in compare(demo.place.project(),
                                      demo.text).messages)


def test_a_task_written_wrongly_does_not_pass_for_its_names_alone(
        demo, monkeypatch):
    """The names and their order read back right from a task whose rows
    name no program by its id."""
    real = taskruns.written

    def with_no_ids(*arguments):
        payload, edits, entries = real(*arguments)
        return re.sub(rb'IniFileTrackingId="\w+"',
                      b'IniFileTrackingId="' + b"0" * 32 + b'"',
                      payload), edits, entries
    monkeypatch.setattr(taskruns, "written", with_no_ids)
    edit(demo.text, TASKS, runs("Program0", "PRG_Demo"))
    before = demo.entries()

    outcome = demo.run()

    assert not outcome.ok
    assert "a task smcint wrote does not hold its programs as a task does " \
        "(PrimaryTask: it names Program0 by an id" in outcome.error
    if demo.place.kind == where.FILE:
        assert demo.entries() == before


def test_no_tasks_file_leaves_every_task_alone(demo):
    os.remove(locate(demo.text, TASKS))
    before = demo.entries()

    outcome = demo.run()

    assert outcome.ok
    assert demo.entries() == before


def test_a_runs_line_that_is_a_value_does_not_read():
    with pytest.raises(TextError):
        taskruns.parse(taskruns.HEADER + "\nTASK T\n    RUNS\n"
                       "        P = 1\n")


def test_an_open_ide_takes_a_deleted_program_out_of_its_task_itself(
        tmp_path):
    """The plan through an IDE lets the list go that lacks only the
    program the import deletes; one that still names it is refused before
    the IDE is asked for anything (SPEC 9.1 F48)."""
    closed = Closed(tmp_path, where.STORE)
    edit(closed.text, TASKS, runs("Program0", "PRG_Demo"))
    assert closed.run().ok
    os.remove(locate(closed.text, "POUs/Programs/PRG_Demo.st"))

    still_named = plan(closed.place.project(), closed.text)
    edit(closed.text, TASKS, runs("Program0"))
    taken_out = plan(closed.place.project(), closed.text)

    assert not still_named.outcome.ok
    assert "PRG_Demo is deleted by this import, its file being gone: take " \
        "it out of the task's RUNS as well" in still_named.outcome.error
    assert taken_out.outcome.ok, taken_out.outcome.error
    assert [row["unit"] for row in taken_out.outcome.data["delete"]] \
        == ["PRG_Demo"]


def test_an_open_ide_is_refused_a_change_of_runs(tmp_path):
    demo = Open(tmp_path)
    edit(demo.text, TASKS, runs("Program0", "PRG_Demo"))

    outcome = demo.run()

    assert not outcome.ok
    assert "which programs a task runs while Sysmac Studio has the " \
        "project open" in outcome.error
    assert demo.ide.operations == ["save"]


def test_a_new_program_that_is_refused_is_run_by_no_task(demo):
    write(demo.text, "POUs/Programs/PRG_New.st",
          NEW_PROGRAM.replace("PROGRAM PRG_New", "PROGRAM PRG_Other"))
    edit(demo.text, TASKS, runs("Program0", "PRG_New"))
    before = demo.entries()

    outcome = demo.run()

    assert not outcome.ok
    assert demo.entries() == before
