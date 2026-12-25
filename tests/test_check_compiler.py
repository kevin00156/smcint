"""`check` with the vendor compiler itself: the compiler tier (SPEC D14).

Skipped on a machine with no Sysmac Studio, which is every machine the
public tests run on. Nothing here starts the IDE: the compiler is a
program of its own, and it is given a scratch folder to work in.

tests/test_check_run.py tries the same command with a stand-in, and so
can say nothing of whether the compiler takes the files smcint writes.
This file is where that is asked: of every fixture as it is, and of the
demo with one mistake at a time.
"""
import json
import os
from dataclasses import replace

import pytest

from smcint import installs
from smcint.check.run import check
from smcint.cli import main
from smcint.sync.export import export
from tests import worlds
from tests.projects import DEMO, every_fixture, open_project

INSTALL = next((each for each in installs.installs() if each.compiler), None)
pytestmark = pytest.mark.skipif(
    INSTALL is None, reason="no Sysmac Studio with its compiler is installed")

PROGRAM = "POUs/Programs/PRG_Demo.st"
MOTOR = "POUs/Function Blocks/FB_Motor.st"
CLAMP = "POUs/Functions/FC_Clamp.st"
LADDER = "POUs/Programs/Program0.ladder.txt"
TYPES = "Data/Data Types.st"
GLOBALS = "Data/Global Variables.st"
UNDECLARED = "A0F00100"
# The states of the demo that hold a variable named after an instruction
# (tests/fixtures/README.md). The compiler refuses the name where it is
# used, as the IDE's build refuses it.
NAMED_AFTER_AN_INSTRUCTION = ("ide-added.smc2", "ide-deleted.smc2")
# The teaching project whose third box uses a variable no table declares
# (tests/fixtures/README.md, SPEC 9.1 F111).
UNDECLARED_IN_A_BOX = "2022.09.29.題目解答1~4.smc2"


@pytest.fixture
def text(tmp_path):
    """Where the demo has been exported to."""
    export(open_project(DEMO), str(tmp_path / "text"))
    return str(tmp_path / "text")


def edit(text, path, old, new):
    full = os.path.join(text, path)
    with open(full, encoding="utf-8", newline="") as handle:
        was = handle.read()
    assert old in was
    with open(full, "w", encoding="utf-8", newline="") as handle:
        handle.write(was.replace(old, new, 1))


def line_of(text, path, word):
    with open(os.path.join(text, path), encoding="utf-8") as handle:
        return next(number for number, row in enumerate(handle, start=1)
                    if word in row)


def results(outcome):
    return {row["path"]: row["result"] for row in outcome.data["units"]}


def placed(outcome):
    return [(row["file"], row["line"], row["code"], row["source"])
            for row in outcome.data["diagnostics"]]


@every_fixture
def test_the_text_of_every_fixture_is_taken_by_the_compiler(path, tmp_path):
    export(open_project(path), str(tmp_path))

    outcome = check(open_project(path), str(tmp_path), INSTALL)

    if os.path.basename(path) in NAMED_AFTER_AN_INSTRUCTION:
        latch = "POUs/Function Blocks/FB_Latch.st"
        assert placed(outcome) == [(
            latch, line_of(str(tmp_path), latch, "Seen < Limit"),
            "A0E00107", "compiler")]
        assert outcome.data["unchecked"] == 0 and outcome.data["errors"] == 1
        return
    if os.path.basename(path) == UNDECLARED_IN_A_BOX:
        assert placed(outcome) == [(LADDER, line_of(
            str(tmp_path), LADDER, "ton第三題專用(In:=x第三題系統開始"),
            UNDECLARED, "compiler")]
        assert outcome.data["unchecked"] == 0 and outcome.data["errors"] == 1
        return
    assert outcome.ok, outcome.error
    assert set(results(outcome).values()) <= {"ok"}
    assert outcome.data["diagnostics"] == []


def test_an_undeclared_name_is_reported_on_its_line(text):
    edit(text, PROGRAM, "IF Motor1.Running THEN",
         "smcint_seeded_error := 1;\r\nIF Motor1.Running THEN")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert placed(outcome) == [(
        PROGRAM, line_of(text, PROGRAM, "smcint_seeded_error"), UNDECLARED,
        "compiler")]
    assert results(outcome) == {PROGRAM: "error", MOTOR: "ok", CLAMP: "ok",
                                LADDER: "ok"}
    assert not outcome.ok


def test_two_units_with_an_error_each_are_both_reported(text):
    edit(text, PROGRAM, "IF Motor1.Running THEN",
         "IF Motor1.Runing THEN")
    edit(text, CLAMP, "FC_Clamp := High;", "FC_Clamp := Hihg;")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert sorted(placed(outcome)) == [
        (CLAMP, line_of(text, CLAMP, "Hihg"), UNDECLARED, "compiler"),
        (PROGRAM, line_of(text, PROGRAM, "Runing"), UNDECLARED, "compiler")]
    assert results(outcome)[MOTOR] == "ok"


def test_only_the_first_error_of_a_unit_is_reported(text):
    edit(text, CLAMP, "FC_Clamp := Low;", "FC_Clamp := Lwo;")
    edit(text, CLAMP, "FC_Clamp := High;", "FC_Clamp := Hihg;")

    outcome = check(open_project(DEMO), text, INSTALL, only=["FC_Clamp"])

    assert placed(outcome) == [(CLAMP, line_of(text, CLAMP, "Lwo"),
                                UNDECLARED, "compiler")]


def test_a_removed_local_variable_fails_the_unit_that_uses_it(text):
    edit(text, MOTOR, "    LastEnable : BOOL;\r\n", "")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert placed(outcome) == [(
        MOTOR, line_of(text, MOTOR, "NOT LastEnable"), UNDECLARED,
        "compiler")]


def test_a_removed_global_variable_fails_the_unit_that_uses_it(text):
    edit(text, GLOBALS, "    g_Enable : BOOL;\r\n", "")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert placed(outcome) == [(
        PROGRAM, line_of(text, PROGRAM, "g_Enable : BOOL"), None, "smcint")]
    assert results(outcome) == {PROGRAM: "error", MOTOR: "ok", CLAMP: "ok",
                                LADDER: "ok"}


def test_an_external_variable_of_another_type_is_reported_by_smcint(text):
    edit(text, PROGRAM, "g_Speed : REAL;", "g_Speed : DINT;")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert placed(outcome) == [(
        PROGRAM, line_of(text, PROGRAM, "g_Speed : DINT"), None, "smcint")]
    assert "is declared as DINT" in outcome.data["diagnostics"][0]["message"]


def test_a_variable_of_a_type_nobody_defines_is_reported_at_the_variable(
        text):
    edit(text, MOTOR, "LastEnable : BOOL;", "LastEnable : NoSuchType;")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert placed(outcome) == [(
        MOTOR, line_of(text, MOTOR, "LastEnable :"), UNDECLARED, "compiler")]
    assert outcome.data["diagnostics"][0]["message"] == \
        "in the declaration of LastEnable"


def test_an_initial_value_of_the_wrong_type_is_reported_at_the_variable(text):
    edit(text, MOTOR, "MaxSpeed : REAL := 100.0;", "MaxSpeed : REAL := abc;")

    outcome = check(open_project(DEMO), text, INSTALL, only=["FB_Motor"])

    assert [(row[0], row[1]) for row in placed(outcome)] == [
        (MOTOR, line_of(text, MOTOR, "MaxSpeed :"))]


def test_a_member_of_a_type_nobody_defines_is_reported_in_the_data_types(
        text):
    edit(text, TYPES, "Running : BOOL;", "Running : NoSuchType;")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert placed(outcome) == [(TYPES, line_of(text, TYPES, "NoSuchType"),
                                UNDECLARED, "compiler")]
    assert set(results(outcome).values()) == {"unchecked"}


def test_a_pin_of_a_type_nobody_defines_is_that_unit_s_error(text):
    edit(text, MOTOR, "Speed : REAL; // requested", "Speed : NoSuchType; //")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert results(outcome) == {PROGRAM: "unchecked", MOTOR: "error",
                                CLAMP: "unchecked", LADDER: "unchecked"}
    assert placed(outcome) == [(MOTOR, None, UNDECLARED, "compiler")]


def test_a_new_function_can_be_called_by_a_unit_before_any_import(text):
    with open(os.path.join(text, "POUs", "Functions", "FC_Twice.st"), "w",
              encoding="utf-8", newline="") as handle:
        handle.write("FUNCTION FC_Twice : REAL\r\nVAR_INPUT\r\n"
                     "    EN : BOOL;\r\n    Value : REAL;\r\nEND_VAR\r\n"
                     "// === IMPLEMENTATION ===\r\n"
                     "FC_Twice := Value * REAL#2.0;")
    edit(text, PROGRAM, "IF Motor1.Running THEN",
         "g_Speed := FC_Twice(Value := g_Speed);\r\nIF Motor1.Running THEN")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert outcome.ok, outcome.error
    assert outcome.data["checked"] == 5


def test_an_edge_on_an_input_and_an_array_with_initial_values_compile(text):
    edit(text, MOTOR, "    Enable : BOOL; // run request",
         "    //% smcint.edge=falling\r\n    Enable : BOOL;")
    edit(text, MOTOR, "LastEnable : BOOL;",
         "LastEnable : BOOL;\r\n"
         "    Steps : ARRAY[0..3] OF UINT := [2(1), 5, 16#A];\r\n"
         "    Wait : TIME := 3s;\r\n    Label : STRING[8] := 'a;b';")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert outcome.ok, outcome.error


def test_structure_initial_values_compile_whole_nested_and_in_arrays(text):
    edit(text, MOTOR, "LastEnable : BOOL;",
         "LastEnable : BOOL;\r\n"
         "    Kept : ST_Motor := (Running := False, Speed := 1.5, "
         "Fault := True);\r\n"
         "    Pair : ARRAY[0..2] OF ST_Motor := [2((Speed := 0, "
         "Running := True, Fault := False)), (Speed := 2, Running := False, "
         "Fault := False)];")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert outcome.ok, outcome.error


def test_a_member_s_value_of_the_wrong_type_is_reported_at_the_variable(
        text):
    edit(text, MOTOR, "LastEnable : BOOL;",
         "LastEnable : BOOL;\r\n"
         "    Kept : ST_Motor := (Speed := 1.5, Running := 'no', "
         "Fault := True);")

    outcome = check(open_project(DEMO), text, INSTALL, only=["FB_Motor"])

    assert {(row[0], row[1]) for row in placed(outcome)} == {
        (MOTOR, line_of(text, MOTOR, "Kept :"))}


def test_the_unit_tried_on_another_version_s_compiler_is_one_it_takes(text):
    # No other version is installed here. What is tried is that the unit
    # smcint would try on one is taken by the compiler it was written
    # against, so that a refusal there would be the other compiler's.
    other = replace(INSTALL, version="9.9.0.0")

    outcome = check(open_project(DEMO), text, other)

    assert outcome.ok, outcome.error
    assert outcome.data["checked"] == 4


def test_the_command_reports_by_file_and_line_and_exits_one(capsys, text,
                                                           tmp_path):
    edit(text, PROGRAM, "IF Motor1.Running THEN",
         "smcint_seeded_error := 1;\r\nIF Motor1.Running THEN")

    code = main(["check", "--project", DEMO, "--sync-dir", text, "--unit",
                 "PRG_Demo", "--jobs", "2", "--json"],
                world=worlds.world(tmp_path / "store", installs=[INSTALL]))
    record = json.loads(capsys.readouterr().out)

    assert code == 1 and record["command"] == "check"
    assert record["data"]["diagnostics"] == [{
        "file": PROGRAM, "line": line_of(text, PROGRAM, "smcint_seeded"),
        "column": None, "code": UNDECLARED, "message": None,
        "source": "compiler"}]
    assert record["data"]["compiler"] == INSTALL.compiler


def test_the_command_on_the_demo_as_it_is_exits_zero(capsys, text, tmp_path):
    code = main(["check", "--project", DEMO, "--sync-dir", text, "--json"],
                world=worlds.world(tmp_path / "store", installs=[INSTALL]))
    record = json.loads(capsys.readouterr().out)

    assert code == 0 and record["ok"] is True
    assert record["data"]["checked"] == 4


FIRST_BOX_LINE = "        MC_X_Home(Axis:=X);"


def test_a_line_of_the_wrong_type_in_a_box_is_on_its_line_of_the_file(text):
    edit(text, LADDER, FIRST_BOX_LINE,
         "        iStep := TRUE;\r\n" + FIRST_BOX_LINE)

    outcome = check(open_project(DEMO), text, INSTALL)

    assert placed(outcome) == [(LADDER, line_of(text, LADDER, "iStep := TRUE"),
                                "A0220401", "compiler")]
    assert outcome.data["diagnostics"][0]["column"] is None
    assert results(outcome)[LADDER] == "error"


def test_each_box_of_a_unit_has_its_own_first_error(text):
    edit(text, LADDER, FIRST_BOX_LINE,
         "        smcint_first := 1;\r\n" + FIRST_BOX_LINE)
    edit(text, LADDER, "MC_Y_Home(Axis:=Y);",
         "smcint_second := 1;\r\n        MC_Y_Home(Axis:=Y);")

    outcome = check(open_project(DEMO), text, INSTALL)

    assert placed(outcome) == [
        (LADDER, line_of(text, LADDER, "smcint_first"), UNDECLARED,
         "compiler"),
        (LADDER, line_of(text, LADDER, "smcint_second"), UNDECLARED,
         "compiler")]
