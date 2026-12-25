"""delete: a ladder unit named on the command line goes, and nothing else
does (SPEC 4.1, 6.1).

The demo's ladder program `Program0` is run by `PrimaryTask`, as the one of
a new project is. So a test that deletes it first has the task run the
demo's ST program instead, by the tasks' file and an import, which is what
an engineer does in a new project.
"""
import os
import shutil

import pytest

from smcint.cli import main
from smcint.project.container import open_container
from smcint.reach import backup, where
from smcint.reach.deleting import delete_directly, delete_through
from smcint.reach.direct import import_directly
from smcint.reach.helper import Helper
from smcint.reach.where import Ide
from smcint.sync import deleting
from smcint.sync.discover import discover
from smcint.sync.export import export
from tests import built, stores
from tests.built import entity, program_root, unit
from tests.fakeide import FakeIde
from tests.projects import DEMO
from tests.stores import DEMO_NAME
from tests.test_export_compare import edit
from tests.worlds import STAMP, world

LADDER = "Program0"
TASKS = "Configurations/Tasks.txt"


def run_the_st_program_instead(text):
    edit(text, TASKS, lambda tasks: tasks.replace(
        "    RUNS\r\n        Program0\r\n", "    RUNS\r\n        PRG_Demo\r\n"))


def tree(folder):
    found = {}
    for here, _dirs, files in os.walk(folder):
        for name in files:
            path = os.path.join(here, name)
            with open(path, "rb") as handle:
                found[os.path.relpath(path, folder)] = handle.read()
    return found


class Closed:
    """The demo where no IDE has it, as a project file or a store project,
    and its text."""

    def __init__(self, tmp_path, kind):
        self.tmp = tmp_path
        self.store = tmp_path / "store"
        self.store.mkdir()
        self.world = world(self.store)
        if kind == where.STORE:
            self.path = stores.unpacked(self.store)
            self.place = where.place(None, DEMO_NAME, self.world)
        else:
            self.path = str(tmp_path / "Line.smc2")
            shutil.copyfile(DEMO, self.path)
            self.place = where.place(self.path, None, self.world)
        self.text = str(tmp_path / "text")
        self.kept = str(tmp_path / "kept")
        export(self.place.project(), self.text)

    def keep_copy(self):
        return backup.keep(self.place, self.kept, 10, STAMP)

    def delete(self, *names):
        return delete_directly(self.place, list(names), self.keep_copy,
                               self.world)

    def free_the_ladder_program(self):
        run_the_st_program_instead(self.text)
        assert import_directly(self.place, self.text, None, self.world).ok

    def entries(self):
        container = open_container(self.path)
        return {name: container.read(name) for name in container.names()}


@pytest.fixture(params=[where.FILE, where.STORE])
def demo(request, tmp_path):
    return Closed(tmp_path, request.param)


def test_a_ladder_program_a_task_runs_is_refused_and_nothing_is_written(demo):
    before = demo.entries()

    outcome = demo.delete(LADDER)

    assert not outcome.ok
    assert "PrimaryTask runs it" in outcome.error
    assert "RUNS in Configurations/Tasks.txt" in outcome.error
    assert outcome.data["delete"] == [] and outcome.data["deleted"] == []
    assert outcome.data["backup"] is None
    assert demo.entries() == before


def test_a_ladder_program_no_task_runs_goes_and_nothing_else_does(demo):
    demo.free_the_ladder_program()
    exported = str(demo.tmp / "before")
    export(demo.place.project(), exported)

    outcome = demo.delete(LADDER)

    assert outcome.ok, outcome.error
    assert [row["unit"] for row in outcome.data["deleted"]] == [LADDER]
    assert outcome.data["backup"] and os.path.exists(outcome.data["backup"])
    units = [row["unit"] for row in discover(demo.place.project())
             .data["units"]]
    assert LADDER not in units and "PRG_Demo" in units
    after = str(demo.tmp / "after")
    export(demo.place.project(), after)
    was, now = tree(exported), tree(after)
    gone = {path for path in was if LADDER in path} | {"sync_cache.json"}
    assert not any(LADDER in path for path in now)
    assert {path: data for path, data in was.items() if path not in gone} \
        == {path: data for path, data in now.items() if path not in gone}


def test_a_delete_that_reads_back_wrong_says_what_became_of_the_project(
        demo, monkeypatch):
    demo.free_the_ladder_program()
    before = demo.entries()
    monkeypatch.setattr(deleting, "left", lambda *_: ["PRG_Demo changed"])

    outcome = demo.delete(LADDER)

    assert not outcome.ok
    assert "is not what it was less the units named: PRG_Demo changed" \
        in outcome.error
    assert outcome.data["deleted"] == []
    what = "file" if demo.place.kind == where.FILE else "store project"
    assert "left as it was" in outcome.error and what in outcome.error
    assert demo.entries() == before


@pytest.mark.parametrize("name, said", [
    ("PRG_Demo", "has the file POUs/Programs/PRG_Demo.st: delete the file "
                 "and import"),
    ("Nothing", "the project has no unit of that name")])
def test_a_unit_that_is_not_a_ladder_one_is_refused(demo, name, said):
    demo.free_the_ladder_program()
    before = demo.entries()

    outcome = demo.delete(LADDER, name)

    assert not outcome.ok
    assert said in outcome.error
    assert outcome.data["delete"] == [] and outcome.data["backup"] is None
    assert demo.entries() == before


def test_a_protected_unit_and_a_library_s_are_refused_by_reason():
    project = built.project(program_root("Controller", "c", units=[
        unit("Program", "Locked", body=built.PROTECTED),
        unit("Program", "Rungs", body_subtype="Ladder", body="<x/>"),
        entity("ReferredLibraries", "Nex", "r", children=[
            program_root("Library", "Lib", units=[
                unit("Function", "FromLib", text="x")])])]))

    made = deleting.plan(project, ["Locked", "FromLib", "Rungs"])

    reasons = {row["unit"]: row["reason"]
               for row in made.outcome.data["refused"]}
    assert "being protected" in reasons["Locked"]
    assert "being library" in reasons["FromLib"]
    assert "Rungs" not in reasons
    assert made.changes == {} and made.outcome.data["delete"] == []


def test_left_names_what_a_delete_did_not_do():
    project = built.project(program_root("Controller", "c", units=[
        unit("Program", "Rungs", body_subtype="Ladder", body="<x/>"),
        unit("Program", "Kept", text="x := 1;")]))
    changed = built.project(program_root("Controller", "c", units=[
        unit("Program", "Rungs", body_subtype="Ladder", body="<x/>"),
        unit("Program", "Kept", text="x := 2;")]))

    assert deleting.left(deleting.units(project), changed, ["Rungs"]) == [
        "Rungs is still there", "Kept changed"]


def test_an_open_ide_deletes_in_its_tree_and_saves(tmp_path):
    entry = stores.unpacked(tmp_path / "store")
    closed = world(tmp_path / "store")
    place = where.place(None, DEMO_NAME, closed)
    text = str(tmp_path / "text")
    export(place.project(), text)
    run_the_st_program_instead(text)
    assert import_directly(place, text, None, closed).ok
    stores.lock(entry, 4000)
    opened = world(tmp_path / "store", ides=[4000])
    place = where.place(None, DEMO_NAME, opened)
    ide = FakeIde(DEMO_NAME, entry)
    kept = str(tmp_path / "kept")

    outcome = delete_through(
        place, [LADDER], Helper(ide, Ide(4000, DEMO_NAME)),
        lambda: backup.keep(place, kept, 10, STAMP), opened)

    assert outcome.ok, outcome.error
    assert ide.operations == ["save", "delete_units", "save"]
    assert [row["label"] for row in outcome.data["deleted"]] == [LADDER]
    assert outcome.data["backup"]
    assert LADDER not in [row["unit"] for row in
                          discover(place.project()).data["units"]]


def test_an_open_ide_s_delete_that_reads_back_wrong_is_said_to_be_saved(
        tmp_path, monkeypatch):
    entry = stores.unpacked(tmp_path / "store")
    closed = world(tmp_path / "store")
    place = where.place(None, DEMO_NAME, closed)
    text = str(tmp_path / "text")
    export(place.project(), text)
    run_the_st_program_instead(text)
    assert import_directly(place, text, None, closed).ok
    stores.lock(entry, 4000)
    opened = world(tmp_path / "store", ides=[4000])
    place = where.place(None, DEMO_NAME, opened)
    kept = str(tmp_path / "kept")
    monkeypatch.setattr(deleting, "left", lambda *_: ["PRG_Demo changed"])

    outcome = delete_through(
        place, [LADDER], Helper(FakeIde(DEMO_NAME, entry),
                                Ide(4000, DEMO_NAME)),
        lambda: backup.keep(place, kept, 10, STAMP), opened)

    assert not outcome.ok
    assert "PRG_Demo changed; Sysmac Studio has saved the project so. The " \
        "copy made before the delete, %s, is the project as it was" \
        % outcome.data["backup"] in outcome.error


def test_an_open_ide_is_asked_nothing_but_a_save_when_it_is_refused(
        tmp_path):
    entry = stores.unpacked(tmp_path / "store")
    stores.lock(entry, 4000)
    opened = world(tmp_path / "store", ides=[4000])
    place = where.place(None, DEMO_NAME, opened)
    ide = FakeIde(DEMO_NAME, entry)

    outcome = delete_through(place, [LADDER],
                             Helper(ide, Ide(4000, DEMO_NAME)), None, opened)

    assert not outcome.ok and "PrimaryTask runs it" in outcome.error
    assert ide.operations == ["save"]


def test_the_command_wants_a_yes_and_a_unit(tmp_path, capsys):
    path = str(tmp_path / "Line.smc2")
    shutil.copyfile(DEMO, path)

    assert main(["delete", "--project", path, "--unit", LADDER]) != 0
    assert "go ahead?" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["delete", "--project", path, "-y"])
