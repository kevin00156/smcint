"""The command line: the record of SPEC 4.3 and the exit codes of SPEC 4.2.

Both are what an agent reads instead of prose, and both are defined to match
cdsint (SPEC D12), so they are pinned here field by field.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

import smcint
from smcint.cli import main
from tests.projects import DEMO, ROOT

FIELDS = {"ok", "command", "elapsed_s", "messages", "error", "needs_input",
          "data"}
MOTOR = os.path.join("POUs", "Function Blocks", "FB_Motor.st")


def run(capsys, *argv):
    """The exit code, the JSON record and stderr of one command line."""
    code = main(list(argv) + ["--json"])
    printed = capsys.readouterr()
    return code, json.loads(printed.out), printed.err


@pytest.fixture
def sync_dir(tmp_path, capsys):
    """Where the demo has been exported to."""
    main(["export", "--project", DEMO, "--sync-dir", str(tmp_path)])
    capsys.readouterr()
    return str(tmp_path)


def test_version_says_which_smcint_and_on_what(capsys):
    code, record, _err = run(capsys, "version")

    assert code == 0
    assert set(record) == FIELDS
    assert record["ok"] is True and record["command"] == "version"
    assert record["data"]["version"] == smcint.__version__
    assert set(record["data"]) == {"version", "python", "os"}


def test_export_answers_with_the_record(capsys, tmp_path):
    code, record, err = run(capsys, "export", "--project", DEMO,
                            "--sync-dir", str(tmp_path))

    assert code == 0 and err == ""
    assert set(record) == FIELDS
    assert record["ok"] is True and record["command"] == "export"
    assert record["error"] is None and record["needs_input"] is None
    assert isinstance(record["elapsed_s"], float)
    assert record["messages"] == []
    assert record["data"]["files"] == 5
    assert record["data"]["not_synced"] == [
        {"unit": name, "kind": "program", "reason": "ladder"}
        for name in ("Program0",)]


def test_compare_after_export_is_clean(capsys, sync_dir):
    code, record, _err = run(capsys, "compare", "--project", DEMO,
                             "--sync-dir", sync_dir)

    assert code == 0
    assert record["data"]["changes"] == []
    assert record["data"]["same"] == 12


def test_a_difference_is_an_answer_and_not_a_failure(capsys, sync_dir):
    with open(os.path.join(sync_dir, MOTOR), "ab") as handle:
        handle.write(b"\r\nStarts := 0;")

    code, record, _err = run(capsys, "compare", "--project", DEMO,
                             "--sync-dir", sync_dir)

    assert code == 0 and record["ok"] is True
    assert [(row["unit"], row["state"], row["parts"])
            for row in record["data"]["changes"]] \
        == [("Demo\\Drive\\FB_Motor", "differs", ["body"])]


def test_a_file_that_does_not_parse_fails_the_command(capsys, sync_dir):
    with open(os.path.join(sync_dir, MOTOR), "wb") as handle:
        handle.write(b"FUNCTION_BLOCK FB_Motor\r\n")

    code, record, _err = run(capsys, "compare", "--project", DEMO,
                             "--sync-dir", sync_dir)

    assert code == 1 and record["ok"] is False
    assert "FB_Motor.st" in record["error"]
    assert record["data"]["same"] == 11


def test_import_writes_a_project_file_no_ide_has_open(capsys, tmp_path):
    project = str(tmp_path / "Line.smc2")
    shutil.copyfile(DEMO, project)
    text = str(tmp_path / "text")
    run(capsys, "export", "--project", project, "--sync-dir", text)
    with open(os.path.join(text, MOTOR), "ab") as handle:
        handle.write(b"\r\nStarts := 0;")

    code, record, err = run(capsys, "import", "--project", project,
                            "--sync-dir", text, "-y")

    assert code == 0 and err == "", record["error"]
    assert set(record) == FIELDS
    data = record["data"]
    assert [row["unit"] for row in data["sent"]] == ["Demo\\Drive\\FB_Motor"]
    assert data["replaced"] == data["sent"] and data["left"] == []
    assert os.path.dirname(data["backup"]) \
        == str(tmp_path / ".smcint-backup")
    assert run(capsys, "compare", "--project", project, "--sync-dir",
               text)[1]["data"]["changes"] == []


def test_import_without_a_yes_writes_nothing(capsys, tmp_path, sync_dir):
    project = str(tmp_path / "Line.smc2")
    shutil.copyfile(DEMO, project)
    with open(os.path.join(sync_dir, MOTOR), "ab") as handle:
        handle.write(b"\r\nStarts := 0;")

    code, record, _err = run(capsys, "import", "--project", project,
                             "--sync-dir", sync_dir)

    assert code == 1 and record["needs_input"]["arg"] == "yes"
    with open(project, "rb") as written, open(DEMO, "rb") as source:
        assert written.read() == source.read()


def test_discover_needs_no_sync_folder(capsys):
    code, record, _err = run(capsys, "discover", "--project", DEMO)

    assert code == 0
    assert len(record["data"]["units"]) == 6
    assert record["data"]["total"] > 100


def test_a_project_that_is_not_there_fails_by_name(capsys, tmp_path):
    missing = str(tmp_path / "Line.smc2")

    code, record, _err = run(capsys, "discover", "--project", missing)

    assert code == 1
    assert record["ok"] is False and record["data"] is None
    assert missing in record["error"]


def test_a_file_that_is_not_a_project_fails(capsys, tmp_path):
    path = tmp_path / "Line.smc2"
    path.write_bytes(b"not a project")

    code, record, _err = run(capsys, "export", "--project", str(path),
                             "--sync-dir", str(tmp_path / "text"))

    assert code == 1
    assert "cannot read" in record["error"]
    assert not (tmp_path / "text").exists()


def test_a_folder_is_not_a_project_file(capsys, tmp_path):
    code, record, _err = run(capsys, "discover", "--project", str(tmp_path))

    assert code == 1
    assert "project file" in record["error"]


@pytest.mark.parametrize("argv", [
    [], ["frobnicate"], ["export", "--project"],
    ["export", "--project", DEMO, "--store", "Line"],
    ["discover", "--project", DEMO, "--sync-dir", "text"],
    ["open", "--project", DEMO],
    ["verify", "--project", DEMO, "--unit", "PRG_Demo"],
    ["check", "--project", DEMO, "--jobs", "0"],
    ["check", "--project", DEMO, "--unit"],
    ["discover", "--store"],
    ["build", "--project", DEMO, "--timeout", "0"],
    ["build", "--project", DEMO, "--timeout", "soon"],
    ["store"], ["store", "list", "--store", "Line"],
    ["store", "pull", "--store", "Line"],
])
def test_a_wrong_command_line_exits_two(capsys, argv):
    with pytest.raises(SystemExit) as stopped:
        main(argv)

    assert stopped.value.code == 2
    assert "usage: smcint" in capsys.readouterr().err


def test_without_json_a_person_gets_a_summary(capsys, tmp_path):
    code = main(["export", "--project", DEMO, "--sync-dir", str(tmp_path)])

    printed = capsys.readouterr()
    assert code == 0
    assert "files                5" in printed.out
    assert "Program0  program  ladder" in printed.out
    assert printed.err == ""


def test_without_json_an_error_goes_to_stderr(capsys, tmp_path):
    code = main(["discover", "--project", str(tmp_path / "Line.smc2")])

    printed = capsys.readouterr()
    assert code == 1
    assert printed.err.startswith("error: ")
    assert printed.out == ""


def test_a_missing_answer_is_asked_for_with_its_flag(capsys, tmp_path):
    code = main(["compare", "--project", DEMO, "--settings",
                 str(tmp_path / "none.json")])

    printed = capsys.readouterr()
    assert code == 1
    assert printed.err.startswith("needs input: ")
    assert "(answer with --sync-dir)" in printed.err


def test_names_outside_ascii_survive_a_console_that_has_none():
    """The record is printed as UTF-8 whatever the console's code page is."""
    done = subprocess.run(
        [sys.executable, "-m", "smcint", "discover", "--json", "--project",
         DEMO], capture_output=True,
        cwd=os.path.dirname(os.path.dirname(ROOT)),
        env=dict(os.environ, PYTHONIOENCODING="ascii"))

    printed = done.stdout.decode("utf-8")
    assert done.returncode == 0, done.stderr
    assert json.loads(printed)["ok"] is True
    assert not printed.isascii()
