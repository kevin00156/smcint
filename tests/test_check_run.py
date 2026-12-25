"""`check`, with a stand-in for the compiler (SPEC 6.4, D8).

What is tried here is everything around the compiler: what is asked of it
and in what order, which unit a message is laid to and on which line of
the `.st`, and what becomes of the units nobody could ask about. The
stand-in refuses a file at the line that holds a marked word, and names
the file the way the real one does: a line of an included declaration file
goes under the name of the file that includes it.

tests/test_check_compiler.py asks the real compiler the same questions.
"""
import json
import os
import re

import pytest

from smcint.check import compiler, located
from smcint.check.run import NoCompiler, check
from smcint.check.text import Piece
from smcint.cli import main
from smcint.installs import Install
from smcint.sync import folder, reading
from smcint.sync.errors import SyncError
from smcint.sync.export import export
from tests import stores, worlds
from tests.projects import DEMO, open_project

PROGRAM = "POUs/Programs/PRG_Demo.st"
MOTOR = "POUs/Function Blocks/FB_Motor.st"
CLAMP = "POUs/Functions/FC_Clamp.st"
LADDER = "POUs/Programs/Program0.ladder.txt"
TYPES = "Data/Data Types.st"
GLOBALS = "Data/Global Variables.st"
MARK = "NoSuchThing"
CODE = "A0F00100"
INCLUDED = re.compile(r"\{(?:INCLUDE|IMPORT)<(\w+\.cxi[lf]2)>\}")


class StandIn:
    """Refuses a file at the line holding `MARK`; `asked` are the files
    it was given."""

    def __init__(self, refuses=lambda name: False):
        self.asked = []
        self.refuses = refuses

    def __call__(self, _compiler, folder, name, timeout=None):
        self.asked.append(name)
        if self.refuses(name):
            raise compiler.CompilerFailed("stand-in refuses " + name)
        with open(os.path.join(folder, name), encoding="utf-8",
                  newline="") as handle:
            text = handle.read()
        found = _marked(name, text)
        for included in INCLUDED.findall(text):
            with open(os.path.join(folder, included), encoding="utf-8",
                      newline="") as handle:
                found.extend(_marked(
                    included if name.endswith(".cxif2") else name,
                    handle.read()))
        return found


def _marked(name, text):
    return [compiler.Message(name, number, CODE)
            for number, row in enumerate(text.split("\r\n"), start=1)
            if MARK in row]


@pytest.fixture(autouse=True)
def scratch_under_the_test_s_own_folder(tmp_path, monkeypatch):
    """A scratch folder a test asks to keep is not left in the machine's
    temporary folder."""
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))


@pytest.fixture
def install(tmp_path):
    """An install that has the demo controller's library, as a folder of
    empty files, and no compiler but the stand-in."""
    folder = tmp_path / "install" / "builder2" / "CxIF" / "NX1P" / "1.40"
    folder.mkdir(parents=True)
    (folder / "libNXPOU_kaizen.cxip").write_bytes(b"")
    return Install(str(tmp_path / "install"), "1.63.0.1", None, "nexcc")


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


def run(text, install, stand_in=None, **options):
    stand_in = stand_in or StandIn()
    outcome = check(open_project(DEMO), text, install,
                    compile_file=stand_in, **options)
    return outcome, stand_in


def results(outcome):
    return {row["path"]: row["result"] for row in outcome.data["units"]}


def reasons(outcome):
    return {row["path"]: row["reason"] for row in outcome.data["units"]}


def test_every_unit_is_compiled_after_the_types_and_the_pins(text, install):
    outcome, stand_in = run(text, install)

    assert outcome.ok and outcome.error is None
    assert stand_in.asked[:2] == ["Types.cxif2", "Units.cxif2"]
    assert sorted(stand_in.asked[2:]) == [
        "POU_0001_001.cxil2", "POU_0002_001.cxil2", "POU_0003_001.cxil2",
        "POU_0004_001.cxil2", "POU_0004_002.cxil2", "POU_0004_003.cxil2"]
    assert results(outcome) == {PROGRAM: "ok", MOTOR: "ok", CLAMP: "ok",
                                LADDER: "ok"}
    assert outcome.data["checked"] == 4
    assert outcome.data["diagnostics"] == []
    assert outcome.data["not_synced"] == [
        {"unit": "Program0", "kind": "program", "reason": "ladder"}]


def test_a_pass_says_whose_word_it_is(text, install):
    outcome, _ = run(text, install)

    assert not any("has not been seen" in message["text"]
                   for message in outcome.messages)

    assert any("vendor compiler" in message["text"]
               and "`build`" in message["text"]
               for message in outcome.messages)


def test_nothing_is_left_behind_unless_asked(text, install, tmp_path):
    outcome, _ = run(text, install)
    assert not [name for name in os.listdir(tmp_path)
                if name.startswith("smcint-check-")]
    assert "scratch" not in outcome.data

    kept, _ = run(text, install, keep=True)

    assert sorted(os.listdir(kept.data["scratch"]))[:5] == [
        "LV_0001.cxil2", "LV_0002.cxil2", "LV_0003.cxil2", "LV_0004.cxil2",
        "POU_0001_001.cxil2"]
    with open(os.path.join(kept.data["scratch"], "manifest.txt")) as handle:
        assert handle.read().splitlines()[0] == "0001 " + PROGRAM


def test_the_library_is_imported_from_where_the_install_has_it(text,
                                                               install):
    outcome, _ = run(text, install, keep=True)

    with open(os.path.join(outcome.data["scratch"], "Types.cxif2"),
              encoding="utf-8", newline="") as handle:
        head = handle.read().split("\r\n")[:2]
    assert head == ["{SET<OUTPUT-CXIP-FILE=Types.cxip>}", "{IMPORT<%s>}"
                    % os.path.join(install.path, "builder2", "CxIF", "NX1P",
                                   "1.40", "libNXPOU_kaizen.cxip")]


def test_an_error_in_a_body_is_on_its_line_of_the_file(text, install):
    edit(text, PROGRAM, "IF Motor1.Running THEN",
         "%s := 1;\r\nIF Motor1.Running THEN" % MARK)

    outcome, _ = run(text, install)

    assert not outcome.ok and "PRG_Demo" in outcome.error
    assert results(outcome) == {PROGRAM: "error", MOTOR: "ok", CLAMP: "ok",
                                LADDER: "ok"}
    assert outcome.data["diagnostics"] == [{
        "file": PROGRAM, "line": line_of(text, PROGRAM, MARK),
        "column": None, "code": CODE, "message": None,
        "source": "compiler"}]


def test_an_error_in_each_of_two_units_is_two_diagnostics(text, install):
    edit(text, PROGRAM, "IF Motor1.Running THEN", MARK + ";\r\nIF TRUE THEN")
    edit(text, CLAMP, "ELSE", "ELSIF %s THEN\r\nELSE" % MARK)

    outcome, _ = run(text, install)

    assert {(row["file"], row["line"]) for row in
            outcome.data["diagnostics"]} == {
        (PROGRAM, line_of(text, PROGRAM, MARK)),
        (CLAMP, line_of(text, CLAMP, MARK))}
    assert outcome.data["errors"] == 2 and outcome.data["checked"] == 2
    assert any("first error" in message["text"]
               for message in outcome.messages)


def test_a_line_of_the_declarations_is_never_taken_for_a_line_of_the_body(
        text, install):
    # The declaration file's line number is all the compiler gives, under
    # the body file's name. The body has more lines than that number.
    edit(text, MOTOR, "LastEnable : BOOL;", "LastEnable : %s;" % MARK)

    outcome, _ = run(text, install)

    assert outcome.data["diagnostics"] == [{
        "file": MOTOR, "line": line_of(text, MOTOR, "LastEnable :"),
        "column": None, "code": CODE,
        "message": "in the declaration of LastEnable", "source": "compiler"}]
    assert results(outcome)[MOTOR] == "error"


def test_a_removed_local_variable_fails_the_unit_that_uses_it(text, install):
    # The stand-in cannot know the variable is gone; that the unit is
    # compiled against a declaration file without it is what is pinned.
    edit(text, MOTOR, "    LastEnable : BOOL;\r\n", "")

    outcome, _ = run(text, install, keep=True)

    with open(os.path.join(outcome.data["scratch"], "LV_0003.cxil2"),
              encoding="utf-8") as handle:
        assert "LastEnable" not in handle.read()


def test_an_external_variable_of_another_type_is_smcint_s_to_report(
        text, install):
    edit(text, PROGRAM, "g_Speed : REAL;", "g_Speed : DINT;")

    outcome, stand_in = run(text, install)

    assert results(outcome)[PROGRAM] == "error"
    assert outcome.data["diagnostics"] == [{
        "file": PROGRAM, "line": line_of(text, PROGRAM, "g_Speed : DINT"),
        "column": None, "code": None, "source": "smcint",
        "message": "VAR_EXTERNAL g_Speed is declared as DINT, and the "
                   "global variable is a REAL"}]
    assert len([name for name in stand_in.asked
                if name.startswith("POU_")]) == 2 + 3


@pytest.mark.parametrize("name, why", [
    ("Step", "is a keyword of its ST"), ("on", "is a keyword of its ST"),
    ("P_Flag", "begins with P_"), ("Flag_", "ends with an underscore"),
    ("Last__Enable", "holds two underscores together")])
def test_a_variable_named_as_the_ide_does_not_take_is_not_compiled(
        text, install, name, why):
    edit(text, MOTOR, "    LastEnable : BOOL;", "    %s : BOOL;" % name)

    outcome, stand_in = run(text, install)

    assert results(outcome)[MOTOR] == "error"
    assert outcome.data["diagnostics"] == [{
        "file": MOTOR, "line": line_of(text, MOTOR, "%s : BOOL" % name),
        "column": None, "code": None, "source": "smcint",
        "message": "the IDE does not take a variable named %s: it %s"
                   % (name, why)}]
    assert len([asked for asked in stand_in.asked
                if asked.startswith("POU_")]) == 2 + 3


def test_a_unit_named_with_p_and_an_underscore_is_not_compiled(text,
                                                                install):
    edit(text, PROGRAM, "PROGRAM PRG_Demo", "PROGRAM P_Demo")
    os.rename(os.path.join(text, PROGRAM),
              os.path.join(text, "POUs/Programs/P_Demo.st"))

    outcome, _ = run(text, install)

    assert results(outcome)["POUs/Programs/P_Demo.st"] == "error"
    assert outcome.data["diagnostics"] == [{
        "file": "POUs/Programs/P_Demo.st", "line": line_of(
            text, "POUs/Programs/P_Demo.st", "PROGRAM P_Demo"),
        "column": None, "code": None, "source": "smcint",
        "message": "the IDE does not take a unit named P_Demo: it begins "
                   "with P_"}]


def test_rst_is_no_keyword_of_the_ide(text, install):
    edit(text, MOTOR, "    LastEnable : BOOL;", "    rst : BOOL;")

    outcome, _ = run(text, install)

    assert results(outcome)[MOTOR] == "ok"


def test_a_removed_global_variable_fails_the_unit_that_uses_it(text,
                                                               install):
    edit(text, GLOBALS, "    g_Enable : BOOL;\r\n", "")

    outcome, _ = run(text, install)

    assert results(outcome) == {PROGRAM: "error", MOTOR: "ok", CLAMP: "ok",
                                LADDER: "ok"}
    assert [row["message"] for row in outcome.data["diagnostics"]] == [
        "VAR_EXTERNAL g_Enable names no global variable"]


def test_an_external_variable_that_differs_in_constant_is_reported(
        text, install):
    edit(text, GLOBALS, "    g_Enable : BOOL;\r\n", "")
    edit(text, GLOBALS, "c_Version : UINT := 1;",
         "c_Version : UINT := 1;\r\n    g_Enable : BOOL := TRUE;")

    outcome, _ = run(text, install)

    assert [row["message"] for row in outcome.data["diagnostics"]] == [
        "VAR_EXTERNAL g_Enable is not CONSTANT, and the global variable is "
        "CONSTANT"]


def test_a_name_the_controller_defines_is_left_to_the_compiler(text,
                                                               install):
    edit(text, PROGRAM, "g_Speed : REAL;",
         "g_Speed : REAL;\r\n    _CurrentTime : DATE_AND_TIME;")

    outcome, _ = run(text, install)

    assert outcome.ok and results(outcome)[PROGRAM] == "ok"
    assert any("_CurrentTime" in message["text"]
               for message in outcome.messages)


def test_a_program_that_does_not_read_is_unchecked_and_the_rest_is_checked(
        text, install):
    edit(text, PROGRAM, "PROGRAM PRG_Demo", "PROGRAMME PRG_Demo")

    outcome, _ = run(text, install)

    assert not outcome.ok and "not checked: PRG_Demo" in outcome.error
    assert results(outcome) == {PROGRAM: "unchecked", MOTOR: "ok",
                                CLAMP: "ok", LADDER: "ok"}
    assert outcome.data["diagnostics"][0]["source"] == "smcint"
    assert outcome.data["diagnostics"][0]["file"] == PROGRAM
    assert outcome.data["diagnostics"][0]["line"] == 2


def test_a_function_that_does_not_read_leaves_every_unit_unchecked(
        text, install):
    edit(text, CLAMP, "FUNCTION FC_Clamp : REAL", "FUNCTION FC_Clamp")

    outcome, stand_in = run(text, install)

    assert set(results(outcome).values()) == {"unchecked"}
    assert len(results(outcome)) == 4 and stand_in.asked == []
    reasons = {row["path"]: row["reason"] for row in outcome.data["units"]}
    assert reasons[CLAMP].startswith("line 2: a FUNCTION names its return")
    assert "FC_Clamp.st does not read" in reasons[PROGRAM]


def test_global_variables_that_do_not_read_leave_their_users_unchecked(
        text, install):
    edit(text, GLOBALS, "END_VAR", "END")

    outcome, _ = run(text, install)

    assert results(outcome) == {PROGRAM: "unchecked", MOTOR: "ok",
                                CLAMP: "ok", LADDER: "unchecked"}
    assert not outcome.ok and "%s does not read" % GLOBALS in outcome.error


def test_data_types_that_do_not_compile_are_reported_in_their_file(
        text, install):
    edit(text, TYPES, "Running : BOOL;", "Running : %s;" % MARK)

    outcome, stand_in = run(text, install)

    assert stand_in.asked == ["Types.cxif2"]
    assert set(results(outcome).values()) == {"unchecked"}
    assert outcome.data["diagnostics"] == [{
        "file": TYPES, "line": line_of(text, TYPES, MARK), "column": None,
        "code": CODE, "message": None, "source": "compiler"}]
    assert "the data types do not compile" in outcome.error


def test_pins_that_do_not_compile_are_that_unit_s_error(text, install):
    edit(text, MOTOR, "Speed : REAL; // requested", "Speed : %s; //" % MARK)

    outcome, stand_in = run(text, install)

    assert stand_in.asked == ["Types.cxif2", "Units.cxif2"]
    assert results(outcome) == {PROGRAM: "unchecked", MOTOR: "error",
                                CLAMP: "unchecked", LADDER: "unchecked"}
    assert outcome.data["diagnostics"][0]["file"] == MOTOR
    assert "pins of FB_Motor" in outcome.data["diagnostics"][0]["message"]


def test_an_initial_value_in_a_form_not_seen_is_that_unit_unchecked(
        text, install):
    edit(text, MOTOR, "LastEnable : BOOL;",
         "LastEnable : BOOL;\r\n    Kept : ST_Motor := (Speed := 1.0);")

    outcome, _ = run(text, install)

    assert results(outcome) == {PROGRAM: "ok", MOTOR: "unchecked",
                                CLAMP: "ok", LADDER: "ok"}
    assert "initial value" in outcome.data["units"][2]["reason"]
    assert not outcome.ok


def test_a_structure_s_whole_initial_value_is_written_and_compiled(
        text, install):
    edit(text, MOTOR, "LastEnable : BOOL;",
         "LastEnable : BOOL;\r\n    Kept : ST_Motor := (Speed := 1.0, "
         "Running := True, Fault := False);")

    outcome, stand_in = run(text, install)

    assert results(outcome) == {PROGRAM: "ok", MOTOR: "ok", CLAMP: "ok",
                                LADDER: "ok"}
    assert "POU_0003_001.cxil2" in stand_in.asked


def test_an_install_without_the_controller_s_library_checks_nothing(
        text, tmp_path):
    bare = Install(str(tmp_path / "nowhere"), "1.63.0.1", None, "nexcc")

    outcome, stand_in = run(text, bare)

    assert set(results(outcome).values()) == {"unchecked"}
    assert stand_in.asked == [] and not outcome.ok


def test_a_library_found_by_the_rule_is_named_as_such(text, install,
                                                      monkeypatch):
    monkeypatch.setattr("smcint.check.library.FAMILIES", {})

    outcome, _ = run(text, install)

    assert outcome.ok
    assert any(message["level"] == "warning" and "NX1P2" in message["text"]
               and "has not been seen" in message["text"]
               for message in outcome.messages)


def test_only_the_units_named_are_compiled(text, install):
    outcome, stand_in = run(text, install, only=["fb_motor", "PRG_Demo"])

    assert results(outcome) == {PROGRAM: "ok", MOTOR: "ok"}
    assert len(stand_in.asked) == 4


def test_a_name_that_is_no_unit_s_is_refused(text, install):
    with pytest.raises(SyncError, match="FB_Moter.*the units are: "
                                        "Demo.Drive.FB_Motor"):
        run(text, install, only=["FB_Moter"])


def test_a_folder_with_no_text_is_refused(tmp_path, install):
    with pytest.raises(SyncError, match="nothing to check"):
        run(str(tmp_path), install)


def test_a_file_in_no_place_of_the_tree_is_named_and_not_checked(text,
                                                                 install):
    with open(os.path.join(text, "Stray.st"), "w") as handle:
        handle.write("PROGRAM Stray\n// === IMPLEMENTATION ===\n")

    outcome, _ = run(text, install)

    assert outcome.ok and len(outcome.data["units"]) == 4
    assert any("Stray.st" in message["text"] and message["level"] == "warning"
               for message in outcome.messages)


def test_a_new_unit_file_is_checked_and_called_by_the_others(text, install):
    with open(os.path.join(text, "POUs", "Functions", "FC_New.st"), "w",
              encoding="utf-8") as handle:
        handle.write("FUNCTION FC_New : BOOL\nVAR_INPUT\n    EN : BOOL;\n"
                     "    A : BOOL;\nEND_VAR\n// === IMPLEMENTATION ===\n"
                     "FC_New := A;\n")

    outcome, _ = run(text, install, keep=True)

    assert results(outcome)["POUs/Functions/FC_New.st"] == "ok"
    with open(os.path.join(outcome.data["scratch"], "Units.cxif2")) as handle:
        assert handle.read().count("{IMPORT<Pins_") == 3


def test_a_compiler_that_does_not_answer_leaves_the_unit_unchecked(
        text, install):
    def out_of_time(_compiler, _folder, name, timeout=None):
        if name == "POU_0001_001.cxil2":
            raise compiler.TimedOut("no answer for " + name)
        return []

    outcome, _ = run(text, install, out_of_time)

    assert results(outcome) == {PROGRAM: "unchecked", MOTOR: "ok",
                                CLAMP: "ok", LADDER: "ok"}
    assert outcome.failure == "timeout"


def test_another_version_s_compiler_is_first_tried_on_a_unit_of_smcint_s(
        text, install):
    other = Install(install.path, "1.70.0.5", None, "nexcc")

    outcome, stand_in = run(text, other)

    assert outcome.ok
    assert stand_in.asked[:3] == ["SelfTypes.cxif2", "Self.cxil2",
                                  "Types.cxif2"]


def test_another_version_s_compiler_that_fails_that_unit_is_no_compiler(
        text, install):
    other = Install(install.path, "1.70.0.5", None, "nexcc")

    with pytest.raises(NoCompiler, match="version 1.70.0.5.*stand-in"):
        run(text, other, StandIn(refuses=lambda name: name == "Self.cxil2"))


def test_a_compiler_that_cannot_be_started_is_no_compiler_and_no_version_s(
        text, install):
    unread = Install(install.path, None, None, "nexcc")

    def missing(_compiler, _folder, _name, timeout=None):
        raise compiler.NotStarted("the compiler nexcc could not be started: "
                                  "not found")

    with pytest.raises(NoCompiler) as raised:
        run(text, unread, missing)

    assert str(raised.value) == ("the compiler nexcc could not be started: "
                                 "not found")


def test_an_install_whose_version_is_not_read_is_not_called_version_none(
        text, install):
    unread = Install(install.path, None, None, "nexcc")

    with pytest.raises(NoCompiler, match="of a version smcint cannot read"):
        run(text, unread, StandIn(refuses=lambda name: name == "Self.cxil2"))


def test_a_line_past_the_body_s_end_is_its_last_line():
    piece = Piece("A := 1;\n(* open", 3, 4)

    assert located.piece_line(piece, 2) == 4
    assert located.piece_line(piece, 9) == 4


def test_a_type_s_member_is_found_under_its_own_type():
    text = ("TYPE A :\nSTRUCT\n    x : INT;\nEND_STRUCT\nEND_TYPE\n\n"
            "TYPE B : // two\nSTRUCT\n    x : INT;\nEND_STRUCT\nEND_TYPE\n")

    assert located.type_line(text, "B") == 7
    assert located.type_line(text, "B", "x") == 9
    assert located.type_line(text, "B", "y") == 7
    assert located.type_line(text, "C") is None


def command(capsys, *argv, installs=(), tmp_path=None):
    code = main(list(argv) + ["--json"],
                world=worlds.world(tmp_path / "store", installs=installs))
    return code, json.loads(capsys.readouterr().out)


def test_the_command_without_a_compiler_exits_four(capsys, text, tmp_path):
    code, record = command(capsys, "check", "--project", DEMO, "--sync-dir",
                           text, tmp_path=tmp_path)

    assert code == 4 and record["ok"] is False
    assert "none installed" in record["error"]

    code, record = command(
        capsys, "check", "--project", DEMO, "--sync-dir", text,
        tmp_path=tmp_path, installs=[Install("C:\\S", "1.63.0.1",
                                             "C:\\S\\SysmacStudio.exe",
                                             None)])

    assert code == 4 and "C:\\S" in record["error"]


def test_the_command_refuses_a_file_whose_copy_an_ide_works_on(
        capsys, text, tmp_path):
    # It asks nothing of that IDE: the world's `ask` fails the test.
    project = tmp_path / "Line.smc2"
    project.write_bytes(open(DEMO, "rb").read())
    stores.lock(stores.unpacked(tmp_path / "store", "Line"), 4242)

    code = main(["check", "--project", str(project), "--sync-dir", text,
                 "--json"], world=worlds.world(
                     tmp_path / "store", ides=[4242],
                     installs=[Install("C:\\S", "1.63.0.1", None, "nexcc")]))
    record = json.loads(capsys.readouterr().out)

    assert code == 1 and "--store Line" in record["error"]


def test_the_command_asks_where_the_text_lives(capsys, tmp_path):
    project = tmp_path / "demo.smc2"
    project.write_bytes(open(DEMO, "rb").read())

    code, record = command(capsys, "check", "--project", str(project),
                           tmp_path=tmp_path)

    assert code == 1 and record["needs_input"]["arg"] == "sync-dir"


# A line of the demo's ladder program, in the first of its three boxes.
BOX_LINE = "        MC_X_Home(Axis:=X);"


def test_a_ladder_unit_s_boxes_are_each_compiled_on_their_own(text, install):
    outcome, stand_in = run(text, install, only=["Program0"])

    assert sorted(stand_in.asked[2:]) == [
        "POU_0001_001.cxil2", "POU_0001_002.cxil2", "POU_0001_003.cxil2"]
    assert results(outcome) == {LADDER: "ok"}
    reason = reasons(outcome)[LADDER]
    assert "3 inline box(es)" in reason and "rungs" in reason


def test_an_error_in_a_box_is_on_its_line_of_the_ladder_file(text, install):
    edit(text, LADDER, BOX_LINE, "        %s := 1;\r\n%s" % (MARK, BOX_LINE))

    outcome, _ = run(text, install)

    assert not outcome.ok and "Program0" in outcome.error
    assert results(outcome)[LADDER] == "error"
    assert outcome.data["diagnostics"] == [{
        "file": LADDER, "line": line_of(text, LADDER, MARK),
        "column": None, "code": CODE, "message": None,
        "source": "compiler"}]


def test_an_error_in_a_ladder_unit_s_declaration_is_said_once(text, install):
    edit(text, LADDER, "iStep : INT;", "iStep : %s;" % MARK)

    outcome, _ = run(text, install)

    assert outcome.data["diagnostics"] == [{
        "file": LADDER, "line": line_of(text, LADDER, "iStep : " + MARK),
        "column": None, "code": CODE, "message": "in the declaration of iStep",
        "source": "compiler"}]


def test_an_external_variable_of_a_ladder_unit_is_checked_by_smcint(
        text, install):
    edit(text, LADDER, "HD_X_Pos : LREAL;", "HD_X_Pos : DINT;")

    outcome, _ = run(text, install)

    assert results(outcome)[LADDER] == "error"
    assert [(row["file"], row["line"], row["source"])
            for row in outcome.data["diagnostics"]] == [
        (LADDER, line_of(text, LADDER, "HD_X_Pos : DINT"), "smcint")]


def test_a_ladder_file_changed_outside_its_boxes_is_unchecked_at_the_line(
        text, install):
    edit(text, LADDER, "RUNG 1", "RUNG 7")

    outcome, stand_in = run(text, install)

    assert results(outcome)[LADDER] == "unchecked"
    assert not any(name.startswith("POU_0004") for name in stand_in.asked)
    line = line_of(text, LADDER, "RUNG 7")
    reason = reasons(outcome)[LADDER]
    assert reason.startswith("line %d: the file differs" % line)
    assert [(row["file"], row["line"], row["source"])
            for row in outcome.data["diagnostics"]] == [
        (LADDER, line, "smcint")]


def test_a_stale_ladder_file_says_to_export_again(text, install):
    edit(text, LADDER, "RUNG 1", "RUNG 7")
    cache = folder.read_cache(text)
    cache[LADDER] = folder.digest(folder.read_bytes(text, LADDER))
    folder.write_cache(text, cache)

    outcome, _ = run(text, install)

    assert results(outcome)[LADDER] == "unchecked"
    assert "export again" in reasons(outcome)[LADDER]


def test_a_ladder_file_that_is_gone_is_no_unit_to_check(text, install):
    os.remove(os.path.join(text, LADDER))

    outcome, _ = run(text, install)

    assert outcome.ok and LADDER not in results(outcome)


def test_a_ladder_unit_whose_boxes_cannot_be_read_is_unchecked_not_wrong(
        text, install, monkeypatch):
    def unread(*_):
        raise reading.Unreadable("section Section0 is in the XML form")
    monkeypatch.setattr("smcint.sync.ladderboxes._Boxes", unread)

    outcome, stand_in = run(text, install)

    assert results(outcome)[LADDER] == "unchecked"
    assert "XML form" in reasons(outcome)[LADDER]
    assert outcome.data["diagnostics"] == []
    assert not any(name.startswith("POU_0004") for name in stand_in.asked)
    assert results(outcome)[PROGRAM] == "ok"

