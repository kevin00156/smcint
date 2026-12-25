"""The commands on a project an IDE has open: what is asked of the IDE and
in what order, the record, and the exit codes (SPEC 4.1 to 4.3, D1, D18).

The IDE is tests/fakeide.py and the store a temporary folder; each command
is run as the command line runs it, with those for its surroundings.
"""
import json
import os
import shutil
from dataclasses import replace

import pytest

from smcint.cli import main, wiring
from smcint.ide import call
from smcint.project.container import ZipContainer
from smcint.store import entries
from tests import stores
from tests.fakeide import FakeIde, title
from tests.projects import DEMO
from tests.stores import DEMO_ID, DEMO_NAME
from tests.test_export_compare import CLAMP, edit, locate
from tests.worlds import STAMP, world

# The helper takes the file to import only at a full path on a drive
# (smcint/ide/request.py), and the fake reads a request as the helper does.
pytestmark = pytest.mark.skipif(
    os.name != "nt", reason="an import hands the helper a Windows path")

FIELDS = {"ok", "command", "elapsed_s", "messages", "error", "needs_input",
          "data"}
PROGRAM = "POUs/Programs/PRG_Demo.st"
SETTINGS = DEMO_NAME + ".smcint.json"
# The adapter itself: conftest.py puts a guard in its place for every test.
ask_the_helper = wiring.ask


class Open:
    """The demo as a store project an IDE has open, in a folder the
    commands are run from."""

    def __init__(self, tmp_path, capsys):
        self.capsys = capsys
        self.store = tmp_path / "store"
        self.entry = stores.unpacked(self.store)
        self.lock = stores.lock(self.entry, 4000)
        self.ide = FakeIde(DEMO_NAME, self.entry)
        self.world = world(self.store, ask=self.ide, ides=[4000])
        self.text = str(tmp_path / "text")

    def run(self, *argv):
        """The exit code and the JSON record of one command line."""
        code = main(list(argv) + ["--json"], self.world)
        return code, json.loads(self.capsys.readouterr().out)

    def on(self, command, *argv):
        return self.run(command, "--store", DEMO_NAME, "--sync-dir",
                        self.text, *argv)

    def exported(self):
        self.on("export")
        self.ide.asked.clear()

    def close(self):
        os.remove(self.lock)


@pytest.fixture
def demo(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return Open(tmp_path, capsys)


def test_export_has_the_ide_save_and_reads_what_it_saved(demo):
    demo.ide.unsaved.append(lambda: stores.rewrite(
        os.path.join(demo.entry, DEMO_ID + ".oem"),
        lambda data: data.replace(b'name="PRG_Demo"', b'name="PRG_Typed"')))

    code, record = demo.on("export")

    assert code == 0 and record["ok"] is True
    assert demo.ide.asked == [("save", {"project": DEMO_NAME, "pid": 4000})]
    assert os.path.exists(locate(demo.text, "POUs/Programs/PRG_Typed.st"))
    assert set(record) == FIELDS | {"ide", "notes"}
    assert record["ide"] == {"pid": 4000, "title": title(DEMO_NAME),
                             "project": DEMO_NAME}
    assert record["notes"] == []


@pytest.mark.parametrize("command", ["compare", "discover"])
def test_the_commands_that_only_read_save_first_too(demo, command):
    demo.exported()

    code, record = demo.run(command, "--store", DEMO_NAME,
                            *(["--sync-dir", demo.text]
                              if command == "compare" else []))

    assert code == 0
    assert demo.ide.operations == ["save"]
    assert record["ide"]["pid"] == 4000


def test_a_store_project_no_ide_has_open_is_read_where_it_lies(demo):
    demo.close()

    code, record = demo.on("export")

    assert code == 0 and record["data"]["files"] == 5
    assert demo.ide.asked == []
    assert set(record) == FIELDS


def test_a_stale_lock_does_not_send_a_command_to_the_ide(demo):
    surroundings = replace(demo.world, is_ide=stores.running())

    code = main(["discover", "--store", DEMO_NAME], surroundings)

    assert code == 0
    assert demo.ide.asked == []


def test_the_start_of_the_id_names_a_store_project_too(demo):
    code, record = demo.run("discover", "--store", DEMO_ID[:8])

    assert code == 0
    assert record["ide"]["project"] == DEMO_NAME


def test_a_store_name_that_fits_nothing_fails_and_names_the_store(demo):
    code, record = demo.run("discover", "--store", "Lathe")

    assert code == 1
    assert "'Lathe'" in record["error"] and DEMO_NAME in record["error"]
    assert demo.ide.asked == []


@pytest.mark.parametrize("failure, code", [
    ("timeout", 3), ("no_window", 4), ("not_elevated", 4), ("dialog", 1),
    ("failed", 1)])
def test_a_save_the_helper_fails_at_ends_the_command_by_its_kind(
        demo, failure, code):
    shown = {"title": "Options", "text": "Apply?", "buttons": ["OK"]}
    demo.ide.fail("save", failure, "it went wrong", dialog=shown)

    exit_code, record = demo.on("export")

    assert exit_code == code and record["ok"] is False
    assert record["error"] == "save in the IDE failed: it went wrong"
    assert record["data"] == {"dialog": shown}
    assert record["ide"]["title"] == title(DEMO_NAME)
    assert not os.path.exists(demo.text)


def test_a_helper_that_cannot_be_started_is_exit_four_and_says_what_to_do(
        demo, monkeypatch):
    class NotRegistered(call.Unavailable):
        def __init__(self):
            Exception.__init__(self, "run smcint setup once, elevated")
            self.reason = "no_task"

    def unavailable(operation, arguments=None, timeout=None):
        raise NotRegistered()

    monkeypatch.setattr(call, "ask", unavailable)
    demo.world = replace(demo.world, ask=ask_the_helper)

    code, record = demo.on("export")

    assert code == 4
    assert record["error"] == "run smcint setup once, elevated"
    assert record["ide"] == {"project": DEMO_NAME, "pid": 4000}


def test_the_real_surroundings_are_the_ide_s_store_unless_told_otherwise(
        monkeypatch):
    assert wiring.real().store.endswith("no-such-store")
    monkeypatch.delenv(wiring.STORE_VARIABLE)

    assert wiring.real().store == entries.DEFAULT


def test_import_without_yes_asks_for_it_and_touches_nothing(demo):
    demo.exported()
    edit(demo.text, PROGRAM, lambda text: text + "\r\n// edited")

    code, record = demo.on("import")

    assert code == 1 and record["ok"] is False
    assert record["needs_input"]["arg"] == "yes"
    assert demo.ide.asked == []
    assert set(record) == FIELDS


def test_import_sends_saves_and_reports_what_it_replaced(demo, tmp_path):
    demo.exported()
    edit(demo.text, PROGRAM, lambda text: text + "\r\n// edited")
    os.remove(locate(demo.text, CLAMP))

    code, record = demo.on("import", "-y")

    assert code == 0 and record["ok"] is True, record["error"]
    assert demo.ide.operations == ["save", "delete_units", "import_xml",
                                   "save"]
    data = record["data"]
    assert [row["unit"] for row in data["replaced"]] \
        == ["PRG_Demo", "Demo\\Math\\FC_Clamp"]
    assert data["replaced"] == data["sent"] + data["deleted"]
    assert data["left"] == []
    assert data["backup"] == str(tmp_path / ".smcint-backup" / (
        "%s.%s.smc2" % (DEMO_NAME, STAMP)))
    assert ZipContainer(data["backup"]).solution_id == DEMO_ID
    assert [note["meaning"] for note in record["notes"]] \
        == ["delete_question", "import_done"]
    assert record["ide"]["pid"] == 4000


def test_import_reads_the_store_project_s_settings_beside_the_command(
        demo, tmp_path):
    demo.exported()
    edit(demo.text, PROGRAM, lambda text: text + "\r\n// edited")
    (tmp_path / SETTINGS).write_text(json.dumps(
        {"sync_folder": "text", "backup_folder": "kept",
         "backup_retention_count": 1}))

    code, record = demo.run("import", "--store", DEMO_NAME, "-y")

    assert code == 0, record["error"]
    assert os.listdir(tmp_path / "kept") \
        == ["%s.%s.smc2" % (DEMO_NAME, STAMP)]


def test_import_keeps_no_copy_when_the_settings_say_so(demo, tmp_path):
    demo.exported()
    edit(demo.text, PROGRAM, lambda text: text + "\r\n// edited")
    (tmp_path / SETTINGS).write_text('{"safety_backup": false}')

    code, record = demo.on("import", "-y")

    assert code == 0 and record["data"]["backup"] is None
    assert not (tmp_path / ".smcint-backup").exists()


def test_import_stops_on_a_refusal_before_the_ide_is_changed(demo):
    demo.exported()
    os.makedirs(os.path.join(demo.text, "Elsewhere"))
    shutil.copyfile(locate(demo.text, PROGRAM),
                    os.path.join(demo.text, "Elsewhere", "PRG_Other.st"))

    code, record = demo.on("import", "-y")

    assert code == 1 and "PRG_Other" in record["error"]
    assert demo.ide.operations == ["save"]
    assert record["data"]["backup"] is None


@pytest.mark.parametrize("failure, code", [
    ("timeout", 3), ("no_window", 4), ("dialog", 1)])
def test_an_import_that_fails_in_the_ide_still_reports_how_far_it_came(
        demo, failure, code):
    shown = {"title": "Options", "text": "Apply?", "buttons": ["OK"]}
    demo.exported()
    edit(demo.text, PROGRAM, lambda text: text + "\r\n// edited")
    os.remove(locate(demo.text, CLAMP))
    demo.ide.fail("delete_units", failure, "it went wrong", dialog=shown,
                  data={"deleted": []})

    exit_code, record = demo.on("import", "-y")

    assert exit_code == code and record["ok"] is False
    assert record["error"] == "delete_units in the IDE failed: it went wrong"
    assert demo.ide.operations == ["save", "delete_units"]
    assert os.path.exists(record["data"]["backup"])
    assert (record["data"]["sent"], record["data"]["deleted"]) == ([], [])
    assert record["data"]["dialog"] == shown
    assert record["notes"] == []


def test_import_into_a_store_project_no_ide_has_open_writes_it_where_it_lies(
        demo, tmp_path):
    demo.exported()
    demo.close()
    edit(demo.text, PROGRAM, lambda text: text + "\r\n// edited")

    code, record = demo.on("import", "-y")

    assert code == 0 and record["ok"] is True, record["error"]
    assert demo.ide.asked == []
    assert set(record) == FIELDS
    data = record["data"]
    assert [row["unit"] for row in data["sent"]] == ["PRG_Demo"]
    assert data["sent"] == data["replaced"] and data["left"] == []
    assert data["backup"] == str(tmp_path / ".smcint-backup" / (
        "%s.%s.smc2" % (DEMO_NAME, STAMP)))
    assert demo.on("compare")[1]["data"]["changes"] == []


def test_build_reports_the_ide_s_rows_and_fails_on_an_error(demo):
    demo.exported()
    demo.ide.built.update(errors=1, rows=[
        {"description": "not declared", "program": "PRG_Demo",
         "location": "line 2, column 5", "line": 2, "column": 5}])

    code, record = demo.on("build")

    assert code == 1 and record["error"] == "the build reports 1 error(s)"
    assert demo.ide.operations == ["save", "rebuild"]
    (found,) = record["data"]["diagnostics"]
    assert (found["file"], found["column"], found["message"],
            found["source"], found["code"]) \
        == (PROGRAM, 5, "not declared", "ide", None)
    with open(locate(demo.text, PROGRAM), "rb") as handle:
        lines = handle.read().decode("utf-8").split("\r\n")
    assert lines[found["line"] - 3] == "// === IMPLEMENTATION ==="
    assert [note["meaning"] for note in record["notes"]] \
        == ["rebuild_confirmation"]


def test_a_clean_build_exits_zero_and_needs_no_sync_folder(demo):
    code, record = demo.run("build", "--store", DEMO_NAME)

    assert code == 0 and record["ok"] is True
    assert record["data"]["diagnostics"] == []


def test_a_build_that_runs_out_of_time_exits_three(demo):
    demo.ide.fail("rebuild", "timeout", "the build view did not settle")

    code, record = demo.run("build", "--store", DEMO_NAME)

    assert code == 3 and "did not settle" in record["error"]


def test_the_timeout_flag_bounds_every_step_in_the_ide(demo):
    demo.run("build", "--store", DEMO_NAME, "--timeout", "45")

    assert demo.ide.asked == [
        ("save", {"project": DEMO_NAME, "pid": 4000, "timeout": 45.0}),
        ("rebuild", {"project": DEMO_NAME, "pid": 4000, "timeout": 45.0})]


def test_a_settings_file_nobody_can_use_refuses_before_the_ide_is_asked(
        demo, tmp_path):
    (tmp_path / SETTINGS).write_text('{"debgu": true}')

    code, record = demo.on("import", "-y")

    assert code == 2 and '"debgu"' in record["error"]
    assert demo.ide.asked == []


def test_a_missing_sync_folder_is_asked_for_before_the_ide_is(demo):
    code, record = demo.run("import", "--store", DEMO_NAME, "-y")

    assert code == 1 and record["needs_input"]["arg"] == "sync-dir"
    assert SETTINGS in record["needs_input"]["question"]
    assert demo.ide.asked == []


def test_a_project_file_an_ide_holds_is_saved_through_the_window_found(
        demo, tmp_path):
    held = str(tmp_path / "Line.smc2")
    shutil.copyfile(DEMO, held)
    ide = FakeIde("Line", pid=7000)
    surroundings = world(tmp_path / "none", ask=ide, held=[held])

    code = main(["export", "--project", held, "--sync-dir", demo.text,
                 "--json"], surroundings)
    record = json.loads(demo.capsys.readouterr().out)

    assert code == 0 and record["data"]["files"] == 5
    assert ide.asked == [("find", {}),
                         ("save", {"project": "Line", "pid": 7000})]
    assert record["ide"]["pid"] == 7000


def test_a_held_project_file_no_ide_shows_is_exit_four(demo, tmp_path):
    held = str(tmp_path / "Line.smc2")
    shutil.copyfile(DEMO, held)
    surroundings = world(tmp_path / "none", ask=FakeIde("Press"),
                         held=[held])

    code = main(["discover", "--project", held, "--json"], surroundings)
    record = json.loads(demo.capsys.readouterr().out)

    assert code == 4
    assert "0 IDE windows" in record["error"]
    assert set(record) == FIELDS


def test_a_project_file_whose_copy_an_ide_has_open_is_refused(
        demo, tmp_path):
    path = str(tmp_path / (DEMO_NAME + ".smc2"))
    shutil.copyfile(DEMO, path)

    code, record = demo.run("export", "--project", path, "--sync-dir",
                            demo.text)

    assert code == 1
    assert "--store " + DEMO_NAME in record["error"]
    assert demo.ide.asked == []
    assert not os.path.exists(demo.text)


def test_a_person_reads_what_the_helper_answered(demo):
    demo.exported()
    os.remove(locate(demo.text, CLAMP))

    code = main(["import", "--store", DEMO_NAME, "--sync-dir", demo.text,
                 "-y"], demo.world)

    printed = demo.capsys.readouterr()
    assert code == 0
    assert ("in the IDE, delete_units: answered 'Yes' in the window "
            "'Sysmac Studio'") in printed.out
    assert printed.err == ""
