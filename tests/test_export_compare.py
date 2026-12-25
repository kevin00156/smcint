"""`compare` after `export` finds nothing, and finds exactly what was edited.

The first half is SPEC 8.3 from the read side: what export writes, compare
reads as the project it came from, for every fixture. The second half is that
a difference is reported for the unit that has it, for the half that has it,
and for nothing else (SPEC 6.1).
"""
import os

import pytest

from smcint.sync import compare as states
from smcint.sync.compare import compare
from smcint.sync.export import export
from tests.projects import DEMO, every_fixture, open_project

MOTOR = "POUs/Function Blocks/FB_Motor.st"
CLAMP = "POUs/Functions/FC_Clamp.st"
GLOBALS = "Data/Global Variables.st"
TYPES = "Data/Data Types.st"


def locate(sync_dir, path):
    return os.path.join(sync_dir, *path.split("/"))


def edit(sync_dir, path, change):
    """Rewrite one exported file through a function of its text."""
    with open(locate(sync_dir, path), "rb") as handle:
        text = handle.read().decode("utf-8")
    changed = change(text)
    assert changed != text
    with open(locate(sync_dir, path), "wb") as handle:
        handle.write(changed.encode("utf-8"))


@pytest.fixture
def demo(tmp_path):
    """The demo project, exported; the project and where its text is."""
    project = open_project(DEMO)
    export(project, str(tmp_path))
    return project, str(tmp_path)


@every_fixture
def test_export_then_compare_reports_no_difference(path, tmp_path):
    project = open_project(path)

    exported = export(project, str(tmp_path))
    outcome = compare(project, str(tmp_path))

    assert exported.ok and outcome.ok
    assert outcome.data["changes"] == []
    assert outcome.data["same"] \
        == exported.data["files"] + exported.data["settings"]
    assert exported.data["files"] > 0
    assert (outcome.data["differs"], outcome.data["only_on_disk"],
            outcome.data["only_in_project"]) == (0, 0, 0)


@every_fixture
def test_every_ladder_unit_is_named_by_both_commands(path, tmp_path):
    project = open_project(path)

    exported = export(project, str(tmp_path))
    outcome = compare(project, str(tmp_path))

    assert exported.data["not_synced"] == outcome.data["not_synced"]
    assert {row["reason"] for row in exported.data["not_synced"]} == {"ladder"}


@every_fixture
def test_a_second_export_writes_nothing(path, tmp_path):
    project = open_project(path)
    export(project, str(tmp_path))

    again = export(project, str(tmp_path))

    assert again.data["written"] == 0
    assert again.data["files"] > 0


def test_an_edited_body_is_that_unit_and_its_body_only(demo):
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text + "\r\nStarts := 0;")

    outcome = compare(project, sync_dir)

    assert outcome.ok
    assert outcome.data["changes"] == [
        {"unit": "Demo\\Drive\\FB_Motor", "kind": "function_block",
         "path": MOTOR, "state": states.DIFFERS, "parts": ["body"]}]
    assert outcome.data["differs"] == 1
    assert outcome.data["same"] == 11


def test_an_edited_declaration_is_the_declaration_only(demo):
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text.replace(
        "MaxSpeed : REAL := 100.0;", "MaxSpeed : REAL := 80.0;"))

    (change,) = compare(project, sync_dir).data["changes"]

    assert (change["path"], change["parts"]) == (MOTOR, ["declaration"])


def test_an_edit_to_both_halves_names_both(demo):
    project, sync_dir = demo
    edit(sync_dir, CLAMP, lambda text: text.replace(
        "Low : REAL;", "Low : REAL; // lower limit") + "\r\n")

    (change,) = compare(project, sync_dir).data["changes"]

    assert (change["path"], change["parts"]) \
        == (CLAMP, ["declaration", "body"])


def test_reformatting_a_declaration_is_not_a_difference(demo):
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text.replace(
        "    Speed : REAL; // requested speed",
        "\tSpeed   :   REAL;        // requested speed").replace(
        "\r\nVAR_OUTPUT", "\r\n\r\nVAR_OUTPUT"))

    assert compare(project, sync_dir).data["changes"] == []


def test_where_a_variable_that_is_not_a_pin_stands_is_not_a_difference(demo):
    """The IDE puts an internal, external or global variable where it sees
    fit and cannot be told otherwise, and likewise a data type among the
    others. A place in the text is nothing the project could be held to."""
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text.replace(
        "    LastEnable : BOOL;\r\n", "").replace(
        "VAR_INPUT\r\n",
        "VAR\r\n    LastEnable : BOOL;\r\nEND_VAR\r\nVAR_INPUT\r\n"))
    edit(sync_dir, GLOBALS, lambda text: text.replace(
        "    g_Motor : ST_Motor;\r\n    g_Enable : BOOL;\r\n",
        "    g_Enable : BOOL;\r\n    g_Motor : ST_Motor;\r\n"))
    edit(sync_dir, TYPES, lambda text: (
        text[text.index("TYPE U_Word"):] + "\r\n"
        + text[:text.index("TYPE U_Word")]))

    assert compare(project, sync_dir).data["changes"] == []


@pytest.mark.parametrize("path, change", [
    (MOTOR, lambda text: text.replace(
        "    Enable : BOOL; // run request\r\n"
        "    Speed : REAL; // requested speed\r\n",
        "    Speed : REAL; // requested speed\r\n"
        "    Enable : BOOL; // run request\r\n")),
    (CLAMP, lambda text: text.replace(
        "VAR_OUTPUT\r\n    ENO : BOOL;\r\nEND_VAR\r\n", "").replace(
        "// === IMPL",
        "VAR_OUTPUT\r\n    ENO : BOOL;\r\nEND_VAR\r\n// === IMPL")),
    (TYPES, lambda text: text.replace(
        "    Running : BOOL;\r\n    Fault : BOOL;\r\n",
        "    Fault : BOOL;\r\n    Running : BOOL;\r\n")),
    (TYPES, lambda text: text.replace(
        "    Idle := 0,\r\n    Run := 1,\r\n",
        "    Run := 1,\r\n    Idle := 0,\r\n")),
], ids=["two inputs", "an output among the inputs", "two members",
        "two enumerators"])
def test_the_order_of_pins_and_of_members_is_a_difference(demo, path, change):
    """These orders mean something: where a pin is drawn on the block, how
    a structure lies in memory."""
    project, sync_dir = demo
    edit(sync_dir, path, change)

    (found,) = compare(project, sync_dir).data["changes"]

    assert (found["path"], found["state"], found["parts"]) \
        == (path, states.DIFFERS, ["declaration"])


def test_line_ends_rewritten_by_git_are_not_a_difference(demo):
    project, sync_dir = demo
    for path in (MOTOR, GLOBALS, TYPES):
        edit(sync_dir, path, lambda text: text.replace("\r\n", "\n"))

    assert compare(project, sync_dir).data["changes"] == []


def test_an_edited_global_variable_is_the_global_file(demo):
    project, sync_dir = demo
    edit(sync_dir, GLOBALS, lambda text: text.replace(
        "g_Speed : REAL := 50.0;", "g_Speed : REAL := 60.0;"))

    (change,) = compare(project, sync_dir).data["changes"]

    assert change == {"unit": "Global Variables", "kind": "global_variables",
                      "path": GLOBALS, "state": states.DIFFERS,
                      "parts": ["declaration"]}


def test_an_edited_data_type_is_the_data_type_file(demo):
    project, sync_dir = demo
    edit(sync_dir, TYPES, lambda text: text.replace("Fault := 2",
                                                    "Fault := 3"))

    (change,) = compare(project, sync_dir).data["changes"]

    assert (change["path"], change["state"]) == (TYPES, states.DIFFERS)


def test_a_missing_file_is_a_unit_only_in_the_project(demo):
    project, sync_dir = demo
    os.remove(locate(sync_dir, CLAMP))

    outcome = compare(project, sync_dir)

    assert outcome.data["changes"] == [
        {"unit": "Demo\\Math\\FC_Clamp", "kind": "function", "path": CLAMP,
         "state": states.ONLY_IN_PROJECT}]
    assert outcome.data["only_in_project"] == 1


def test_a_new_file_is_a_unit_only_on_disk(demo):
    project, sync_dir = demo
    new = "POUs/Function Blocks/FB_New.st"
    with open(locate(sync_dir, new), "w", encoding="utf-8") as handle:
        handle.write("FUNCTION_BLOCK FB_New\n// === IMPLEMENTATION ===\n")

    outcome = compare(project, sync_dir)

    assert outcome.ok
    assert outcome.data["changes"] == [
        {"unit": "FB_New", "kind": "function_block", "path": new,
         "state": states.ONLY_ON_DISK}]


def test_a_file_whose_name_differs_only_by_case_is_the_same_file(demo):
    project, sync_dir = demo
    os.rename(locate(sync_dir, CLAMP),
              locate(sync_dir, "POUs/Functions/fc_clamp.st"))

    assert compare(project, sync_dir).data["changes"] == []


def test_a_file_that_does_not_parse_makes_the_run_not_ok(demo):
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text.replace("LastEnable : BOOL;",
                                                    "LastEnable BOOL"))

    outcome = compare(project, sync_dir)

    assert not outcome.ok
    assert MOTOR in outcome.error and "line 6" in outcome.error
    assert outcome.data["unreadable"] == [
        {"path": MOTOR, "line": 6, "problem": "expected ':' after the name"}]
    assert outcome.data["same"] == 11


def test_a_folder_that_is_not_there_holds_no_files(tmp_path):
    outcome = compare(open_project(DEMO), str(tmp_path / "nowhere"))

    assert outcome.data["only_in_project"] == 5
    assert outcome.data["same"] == 0
