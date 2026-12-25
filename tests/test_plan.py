"""The plan of an import through an open IDE (SPEC D11, 6.1).

What is sent, what is deleted and what is refused, and the one file that does
the sending. The file must hold exactly what differs, whole (SPEC 9.1 F31:
the import leaves alone what its file does not name), and the plan must act
on exactly the states `compare` reports.
"""
import os
import shutil

import pytest

from smcint.sync import compare as states
from smcint.sync.compare import compare
from smcint.sync.errors import SyncError
from smcint.sync.export import export
from smcint.sync.plan import plan, tree_label
from smcint.sync.snapshot import Snapshot
from tests import built, xmltree
from tests.built import entity, program_root, unit
from tests.projects import DEMO, every_fixture, open_project
from tests.test_direct_kinds import run_by_a_task
from tests.test_export_compare import CLAMP, GLOBALS, MOTOR, TYPES, edit, \
    locate
from tests.whole import tree

PROGRAM = "POUs/Programs/PRG_Demo.st"
NEW_BLOCK = "POUs/Function Blocks/FB_New.st"
NEW_TEXT = ("FUNCTION_BLOCK FB_New\r\nVAR_INPUT\r\n    Go : BOOL;\r\n"
            "END_VAR\r\n// === IMPLEMENTATION ===\r\nGo := Go;")
MODE_LINE = "    g_Mode : E_Mode; // selected mode\r\n"
MOTOR_LINE = "    g_Motor : ST_Motor;\r\n"


@pytest.fixture
def demo(tmp_path):
    """The demo project, exported; the project and where its text is."""
    project = open_project(DEMO)
    export(project, str(tmp_path))
    return project, str(tmp_path)


def write(sync_dir, path, text):
    os.makedirs(os.path.dirname(locate(sync_dir, path)), exist_ok=True)
    with open(locate(sync_dir, path), "wb") as handle:
        handle.write(text.encode("utf-8"))


def two_global_variables_swapped(text):
    return text.replace(MODE_LINE + MOTOR_LINE, MOTOR_LINE + MODE_LINE)


def rows(listed, *keys):
    return [tuple(row[key] for key in keys) for row in listed]


def sent_tree(made):
    return xmltree.parse(made.xml)


def exported(*units, data=(), tmp_path):
    project = built.project(program_root("Device", "C", units, data))
    export(project, str(tmp_path))
    return project, str(tmp_path)


@every_fixture
def test_an_export_nobody_edited_plans_nothing(path, tmp_path):
    project = open_project(path)
    export(project, str(tmp_path))

    made = plan(project, str(tmp_path))

    assert made.outcome.ok
    assert (made.outcome.data["send"], made.outcome.data["delete"],
            made.outcome.data["refused"]) == ([], [], [])
    assert made.xml is None
    assert made.outcome.data["not_synced"] \
        == compare(project, str(tmp_path)).data["not_synced"]


def test_an_edited_unit_is_sent_whole_and_nothing_else_is(demo):
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text.replace(
        "MaxSpeed : REAL := 100.0;", "MaxSpeed : REAL := 80.0;")
        + "\r\nStarts := 0;")

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert made.outcome.data["send"] == [
        {"unit": "Demo\\Drive\\FB_Motor", "kind": "function_block",
         "path": MOTOR, "state": states.DIFFERS,
         "parts": ["declaration", "body"]}]
    assert made.outcome.data["delete"] == []
    root = sent_tree(made)
    assert list(xmltree.declared(root)) \
        == [("FunctionBlock", "Demo\\Drive\\FB_Motor")]
    assert xmltree.global_variables(root) == []

    def with_the_edits_undone(node):
        if node.tag == "SimpleValue" and node.get("value") == "80.0":
            return xmltree.replace(node, attributes=(("value", "100.0"),))
        if node.tag == "ST":
            return xmltree.replace(
                node, text=node.text.removesuffix("\nStarts := 0;"))
        return node

    block = xmltree.declared(root)["FunctionBlock", "Demo\\Drive\\FB_Motor"]
    assert block.find("MainBody/BodyContent/ST").text.endswith(
        "Data.Running := Running;\nStarts := 0;")
    assert block != xmltree.rewrite(block, with_the_edits_undone)
    assert xmltree.rewrite(block, with_the_edits_undone) == xmltree.declared(
        tree(project))["FunctionBlock", "Demo\\Drive\\FB_Motor"]


def test_two_edited_units_share_the_one_file(demo):
    project, sync_dir = demo
    edit(sync_dir, PROGRAM, lambda text: text + "\r\n計數 := 0;")
    edit(sync_dir, CLAMP, lambda text: text.replace(
        "Low : REAL;", "Low : REAL; // lower limit"))

    made = plan(project, sync_dir)

    assert rows(made.outcome.data["send"], "path", "parts") == [
        (PROGRAM, ["body"]), (CLAMP, ["declaration"])]
    assert list(xmltree.declared(sent_tree(made))) == [
        ("Program", "PRG_Demo"), ("Function", "Demo\\Math\\FC_Clamp")]


def test_a_new_file_is_a_unit_to_add(demo):
    project, sync_dir = demo
    write(sync_dir, NEW_BLOCK, NEW_TEXT)

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert made.outcome.data["send"] == [
        {"unit": "FB_New", "kind": "function_block", "path": NEW_BLOCK,
         "state": states.ONLY_ON_DISK, "parts": ["declaration", "body"]}]
    (block,) = xmltree.declared(sent_tree(made)).values()
    assert [child.tag for child in block.children] \
        == ["Parameters", "MainBody"]


def test_a_deleted_file_is_a_unit_to_delete_under_its_tree_label(demo):
    project, sync_dir = demo
    os.remove(locate(sync_dir, MOTOR))
    os.remove(locate(sync_dir, PROGRAM))

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert made.outcome.data["delete"] == [
        {"unit": "PRG_Demo", "kind": "program", "path": PROGRAM,
         "state": states.ONLY_IN_PROJECT, "label": "PRG_Demo"},
        {"unit": "Demo\\Drive\\FB_Motor", "kind": "function_block",
         "path": MOTOR, "state": states.ONLY_IN_PROJECT,
         "label": "FB_Motor {Demo\\Drive}"}]
    assert made.outcome.data["send"] == []
    assert made.xml is None


def test_the_tree_label_is_the_name_the_ide_wrote_into_the_index():
    """The IDE stores what its tree shows (SPEC 9.1 F24) beside each unit;
    the label is made from the name and the namespace and has to match."""
    project = open_project(DEMO)
    shown = {node.id: node.attributes.get("DN")
             for node in project.top.walk()}
    synced = [item for item in Snapshot(project).items
              if item.kind in ("program", "function_block", "function")]

    assert len(synced) == 3
    for item in synced:
        assert tree_label(item.content.name, item.content.namespace) \
            == shown[item.sources[0]]


def test_one_edited_global_variable_is_the_only_one_sent(demo):
    project, sync_dir = demo
    edit(sync_dir, GLOBALS, lambda text: text.replace(
        "g_Speed : REAL := 50.0;", "g_Speed : REAL := 60.0;"))

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert made.outcome.data["send"] == [
        {"unit": "g_Speed", "kind": "global_variable", "path": GLOBALS,
         "state": states.DIFFERS}]
    root = sent_tree(made)
    assert xmltree.declared(root) == {}
    ((attributes, variable),) = xmltree.global_variables(root)
    assert attributes == ()
    assert variable.find("InitialValue/SimpleValue").get("value") == "60.0"
    assert variable.find("Documentation").text == "speed request"


def test_global_variables_are_added_and_deleted_by_name(demo):
    project, sync_dir = demo
    edit(sync_dir, GLOBALS, lambda text: text.replace(
        "    g_Enable : BOOL;\r\n", "") + (
        "VAR_GLOBAL RETAIN\r\n    g_New AT %D200 : INT;\r\nEND_VAR\r\n"))

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert rows(made.outcome.data["send"], "unit", "kind", "state") == [
        ("g_New", "global_variable", states.ONLY_ON_DISK)]
    assert made.outcome.data["delete"] == [
        {"unit": "g_Enable", "kind": "global_variable", "path": GLOBALS,
         "state": states.ONLY_IN_PROJECT}]
    ((attributes, variable),) = xmltree.global_variables(sent_tree(made))
    assert attributes == (("retain", "true"),)
    assert variable.find("Address").get("address") == "%D200"


def test_one_edited_data_type_is_sent_whole_and_the_others_are_not(demo):
    project, sync_dir = demo
    edit(sync_dir, TYPES, lambda text: text.replace(
        "    Fault := 2\r\n", "    Fault := 2,\r\n    Held := 3\r\n"))

    made = plan(project, sync_dir)

    assert made.outcome.data["send"] == [
        {"unit": "E_Mode", "kind": "data_type", "path": TYPES,
         "state": states.DIFFERS}]
    (mode,) = xmltree.declared(sent_tree(made)).values()
    assert [node.get("name") for node
            in mode.find("UserDefinedTypeSpec").all("Enumerator")] \
        == ["Idle", "Run", "Fault", "Held"]
    assert mode.find("Documentation").text == "operating mode"


def test_a_data_type_whose_text_is_gone_is_one_to_delete(demo):
    project, sync_dir = demo
    edit(sync_dir, TYPES, lambda text: text[:text.index("TYPE U_Word")])

    made = plan(project, sync_dir)

    assert made.outcome.data["delete"] == [
        {"unit": "U_Word", "kind": "data_type", "path": TYPES,
         "state": states.ONLY_IN_PROJECT}]
    assert made.xml is None


def test_what_git_does_to_line_ends_plans_nothing(demo):
    project, sync_dir = demo
    for path in (MOTOR, GLOBALS, TYPES):
        edit(sync_dir, path, lambda text: text.replace("\r\n", "\n"))

    made = plan(project, sync_dir)

    assert (made.outcome.data["send"], made.xml) == ([], None)


def test_a_unit_moved_to_another_namespace_is_one_sent_and_one_deleted(demo):
    project, sync_dir = demo
    edit(sync_dir, CLAMP, lambda text: text.replace(
        "smcint.namespace=Demo\\Math", "smcint.namespace=Demo\\Limits"))

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert rows(made.outcome.data["send"], "unit", "state") == [
        ("Demo\\Limits\\FC_Clamp", states.DIFFERS)]
    assert rows(made.outcome.data["delete"], "unit", "label", "state") == [
        ("Demo\\Math\\FC_Clamp", "FC_Clamp {Demo\\Math}", states.DIFFERS)]
    assert list(xmltree.declared(sent_tree(made))) \
        == [("Function", "Demo\\Limits\\FC_Clamp")]


def without(line):
    return lambda text: text.replace(line, "")


def test_a_unit_that_loses_a_variable_is_deleted_and_sent_anew(demo):
    """The IDE's import keeps a variable its file no longer declares."""
    project, sync_dir = demo
    edit(sync_dir, MOTOR, without("    LastEnable : BOOL;\r\n"))

    made = plan(project, sync_dir)

    assert made.outcome.ok and made.outcome.messages == []
    assert rows(made.outcome.data["send"], "unit", "state") == [
        ("Demo\\Drive\\FB_Motor", states.DIFFERS)]
    assert rows(made.outcome.data["delete"], "unit", "label", "state") == [
        ("Demo\\Drive\\FB_Motor", "FB_Motor {Demo\\Drive}", states.DIFFERS)]


def test_a_unit_that_gains_or_changes_a_variable_is_only_sent(demo):
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text.replace(
        "    LastEnable : BOOL;\r\n",
        "    LastEnable : BOOL := TRUE;\r\n    Added : INT;\r\n"))

    made = plan(project, sync_dir)

    assert rows(made.outcome.data["send"], "unit") == [
        ("Demo\\Drive\\FB_Motor",)]
    assert made.outcome.data["delete"] == []


def test_a_program_no_task_runs_that_loses_a_variable_is_made_anew_too(demo):
    project, sync_dir = demo
    edit(sync_dir, PROGRAM, without("    \u8a08\u6578 : DINT; // \u904b\u8f49\u4e2d\u7684\u6383\u63cf\u6b21\u6578\r\n"))

    made = plan(project, sync_dir)

    assert rows(made.outcome.data["delete"], "unit", "state") == [
        ("PRG_Demo", states.DIFFERS)]


def test_a_program_a_task_runs_keeps_the_variable_and_the_plan_says_so(
        tmp_path):
    """Deleting it would take it out of its task (SPEC 9.1 F48)."""
    path = str(tmp_path / "Line.smc2")
    shutil.copyfile(DEMO, path)
    run_by_a_task(path)
    project, sync_dir = open_project(path), str(tmp_path / "text")
    export(project, sync_dir)
    edit(sync_dir, PROGRAM, without("    \u8a08\u6578 : DINT; // \u904b\u8f49\u4e2d\u7684\u6383\u63cf\u6b21\u6578\r\n"))

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert rows(made.outcome.data["send"], "unit") == [("PRG_Demo",)]
    assert made.outcome.data["delete"] == []
    (message,) = made.outcome.messages
    assert message["level"] == "warning"
    assert "PRG_Demo still declares \u8a08\u6578" in message["text"]
    assert "the task PrimaryTask runs it" in message["text"]


@pytest.mark.parametrize("path, change, unit", [
    (MOTOR, lambda text: text.replace("FUNCTION_BLOCK FB_Motor",
                                      "FUNCTION_BLOCK fb_motor"),
     "Demo\\Drive\\fb_motor"),
    (CLAMP, lambda text: text.replace("smcint.namespace=Demo\\Math",
                                      "smcint.namespace=demo\\MATH"),
     "demo\\MATH\\FC_Clamp"),
    (GLOBALS, lambda text: text.replace("g_Speed :", "G_SPEED :"),
     "G_SPEED"),
    (TYPES, lambda text: text.replace("TYPE ST_Motor", "TYPE st_motor"),
     "st_motor")])
def test_a_name_only_spelt_in_another_case_is_the_same_thing_changed(
        demo, path, change, unit):
    """Sent, and not also deleted: a deletion under the old spelling would
    take away what was just sent."""
    project, sync_dir = demo
    edit(sync_dir, path, change)

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert rows(made.outcome.data["send"], "unit", "state") \
        == [(unit, states.DIFFERS)]
    assert made.outcome.data["delete"] == []


def changed_everywhere(sync_dir):
    edit(sync_dir, MOTOR, lambda text: text + "\r\nStarts := 0;")
    os.remove(locate(sync_dir, PROGRAM))
    write(sync_dir, NEW_BLOCK, NEW_TEXT)
    edit(sync_dir, GLOBALS, lambda text: text.replace("50.0", "60.0"))
    edit(sync_dir, TYPES, lambda text: text.replace("Fault := 2",
                                                    "Fault := 3"))


def added_removed_and_moved(sync_dir):
    edit(sync_dir, CLAMP, lambda text: text.replace(
        "smcint.namespace=Demo\\Math", "smcint.namespace=Demo\\Limits"))
    edit(sync_dir, GLOBALS, lambda text: text.replace(MOTOR_LINE, "") + (
        "VAR_GLOBAL\r\n    g_New : INT;\r\nEND_VAR\r\n"))
    edit(sync_dir, TYPES, lambda text: text[:text.index("TYPE U_Word")])
    os.remove(locate(sync_dir, MOTOR))


def refused_everywhere(sync_dir):
    write(sync_dir, "POUs/Programs/Program0.st",
          "PROGRAM Program0\r\n// === IMPLEMENTATION ===\r\n")
    write(sync_dir, "Notes/Idea.st", "not a unit")
    edit(sync_dir, MOTOR, lambda text: text.replace(
        "FUNCTION_BLOCK FB_Motor", "FUNCTION_BLOCK FB_Engine"))
    edit(sync_dir, CLAMP, lambda text: text.replace("    EN : BOOL;\r\n",
                                                    "    EN : INT;\r\n"))
    edit(sync_dir, GLOBALS, two_global_variables_swapped)
    edit(sync_dir, TYPES, lambda text: text + text)


@pytest.mark.parametrize("change", [
    changed_everywhere, added_removed_and_moved, refused_everywhere])
def test_the_plan_acts_on_every_pair_compare_reports_and_on_no_other(
        demo, change):
    """A pair that differs or is only on disk is sent or refused, one only
    in the project is deleted, and one that is the same is not touched.

    A unit that differs can also be deleted, when the text has moved it. A
    listing file is one pair to `compare` and many names to the plan, so
    there the rows are of its names and only the path can be matched.
    """
    project, sync_dir = demo
    change(sync_dir)

    reported = compare(project, sync_dir).data["changes"]
    data = plan(project, sync_dir).outcome.data

    def acted(path):
        return {action for action in ("send", "delete", "refused")
                if any(row["path"] == path for row in data[action])}

    assert len(reported) >= 4
    assert {row["path"] for action in ("send", "delete", "refused")
            for row in data[action]} == {row["path"] for row in reported}
    for row in reported:
        if row["path"] in (GLOBALS, TYPES):
            continue
        if row["state"] == states.ONLY_IN_PROJECT:
            assert acted(row["path"]) == {"delete"}
        else:
            assert acted(row["path"]) & {"send", "refused"}
            assert {found["state"] for action in ("send", "refused")
                    for found in data[action]
                    if found["path"] == row["path"]} == {row["state"]}


def test_a_new_unit_named_like_one_that_is_not_synced_is_refused(demo):
    """Program0 is a ladder program: it has no file to be missing, and a
    file of its name must not be a way to overwrite it (SPEC D3)."""
    project, sync_dir = demo
    write(sync_dir, "POUs/Programs/Program0.st",
          "PROGRAM Program0\r\n// === IMPLEMENTATION ===\r\n")

    made = plan(project, sync_dir)

    assert not made.outcome.ok
    assert "Program0: the project has a unit of that name that is not " \
        "synced (ladder)" in made.outcome.error
    assert rows(made.outcome.data["refused"], "unit", "state") \
        == [("Program0", states.ONLY_ON_DISK)]
    assert (made.outcome.data["send"], made.xml) == ([], None)


def test_a_file_that_declares_another_unit_than_its_name_is_refused(demo):
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text.replace(
        "FUNCTION_BLOCK FB_Motor", "FUNCTION FB_Motor : BOOL"))
    write(sync_dir, NEW_BLOCK, NEW_TEXT.replace("FB_New", "FB_Other"))

    made = plan(project, sync_dir)

    assert not made.outcome.ok
    assert rows(made.outcome.data["refused"], "path", "reason") == [
        (MOTOR, "the file declares FUNCTION FB_Motor, and its name and "
                "folder are those of FUNCTION_BLOCK FB_Motor"),
        (NEW_BLOCK, "the file declares FUNCTION_BLOCK FB_Other, and its "
                    "name and folder are those of FUNCTION_BLOCK FB_New")]
    assert (made.outcome.data["delete"], made.xml) == ([], None)


def test_a_file_outside_the_folders_of_the_tree_is_refused(demo):
    project, sync_dir = demo
    write(sync_dir, "Notes/Idea.st", "not a unit")

    made = plan(project, sync_dir)

    assert rows(made.outcome.data["refused"], "path", "kind", "reason") == [
        ("Notes/Idea.st", None, "it is not in a folder of the text tree")]
    assert not made.outcome.ok


def test_an_order_the_ide_would_not_keep_plans_nothing(demo):
    """Internal and global variables and data types have no place the IDE
    can be told, so the text moving one is not a change to send."""
    project, sync_dir = demo
    edit(sync_dir, GLOBALS, two_global_variables_swapped)
    edit(sync_dir, MOTOR, lambda text: text.replace(
        "    StartTimer : TON;\r\n    LastEnable : BOOL;\r\n",
        "    LastEnable : BOOL;\r\n    StartTimer : TON;\r\n"))
    edit(sync_dir, TYPES, lambda text: (
        text[text.index("TYPE U_Word"):] + "\r\n"
        + text[:text.index("TYPE U_Word")]))

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert (made.outcome.data["send"], made.outcome.data["delete"],
            made.outcome.data["refused"], made.xml) == ([], [], [], None)


def test_a_global_variable_put_in_the_middle_is_the_only_thing_sent(demo):
    project, sync_dir = demo
    edit(sync_dir, GLOBALS, lambda text: text.replace(
        MOTOR_LINE, MOTOR_LINE + "    g_Between : INT := 3;\r\n"))

    reported = compare(project, sync_dir).data["changes"]
    made = plan(project, sync_dir)

    assert rows(reported, "path", "state") == [(GLOBALS, states.DIFFERS)]
    assert made.outcome.ok
    assert made.outcome.data["send"] == [
        {"unit": "g_Between", "kind": "global_variable", "path": GLOBALS,
         "state": states.ONLY_ON_DISK}]
    assert made.outcome.data["delete"] == []
    assert [variable.get("name") for _attributes, variable
            in xmltree.global_variables(sent_tree(made))] == ["g_Between"]


def test_two_pins_the_text_has_swapped_are_a_unit_to_send(demo):
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text.replace(
        "    Running : BOOL;\r\n    Actual : REAL;\r\n",
        "    Actual : REAL;\r\n    Running : BOOL;\r\n"))

    made = plan(project, sync_dir)

    assert rows(made.outcome.data["send"], "path", "parts") \
        == [(MOTOR, ["declaration"])]
    (block,) = xmltree.declared(sent_tree(made)).values()
    assert [(pin.get("name"), pin.get(xmltree.ORDER))
            for pin in block.find("Parameters/OutputVars").children] \
        == [("Actual", "2"), ("Running", "3")]


TWICE = "POUs/Functions/FC_Twice.st"
TWICE_TEXT = ("FUNCTION FC_Twice : REAL\r\nVAR_INPUT\r\n%s"
              "END_VAR\r\n// === IMPLEMENTATION ===\r\n"
              "FC_Twice := Value * REAL#2.0;")
ENABLE_LINE = "    EN : BOOL;\r\n"
VALUE_LINE = "    Value : REAL;\r\n"
NO_ENABLE = ("the first input of a function is EN : BOOL, which the IDE adds "
             "by itself to one without; add the line 'EN : BOOL;' to a "
             "VAR_INPUT section, ahead of every other input")


def test_a_new_function_that_starts_with_the_enable_input_is_sent_whole(demo):
    """ENO is the author's to declare or not: the IDE adds none."""
    project, sync_dir = demo
    write(sync_dir, TWICE, TWICE_TEXT % (ENABLE_LINE + VALUE_LINE))

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert rows(made.outcome.data["send"], "unit", "kind", "state") == [
        ("FC_Twice", "function", states.ONLY_ON_DISK)]
    (twice,) = xmltree.declared(sent_tree(made)).values()
    assert [child.tag for child in twice.children] \
        == ["ResultType", "Parameters", "MainBody"]
    (inputs,) = twice.find("Parameters").children
    assert inputs.tag == "InputVars"
    assert [(pin.get("name"), pin.get(xmltree.ORDER),
             pin.find("Type/TypeName").text) for pin in inputs.children] \
        == [("EN", "0", "BOOL"), ("Value", "1", "REAL")]
    assert twice.find("MainBody/BodyContent/ST").text \
        == "FC_Twice := Value * REAL#2.0;"


@pytest.mark.parametrize("inputs", [
    VALUE_LINE, VALUE_LINE + ENABLE_LINE, "    EN : INT;\r\n" + VALUE_LINE,
    ""], ids=["none", "not the first", "not a BOOL", "no inputs at all"])
def test_a_function_that_does_not_start_with_the_enable_input_is_refused(
        demo, inputs):
    """The IDE would add it, and the unit would then never compare the same
    as its file. The file has to say it; nothing of the unit is sent."""
    project, sync_dir = demo
    write(sync_dir, TWICE, TWICE_TEXT % inputs)
    edit(sync_dir, MOTOR, lambda text: text + "\r\nStarts := 0;")

    made = plan(project, sync_dir)

    assert not made.outcome.ok
    assert made.outcome.data["refused"] == [
        {"unit": "FC_Twice", "kind": "function", "path": TWICE,
         "state": states.ONLY_ON_DISK, "parts": ["declaration", "body"],
         "reason": NO_ENABLE}]
    assert "FC_Twice: " + NO_ENABLE in made.outcome.error
    assert rows(made.outcome.data["send"], "path") == [(MOTOR,)]
    assert list(xmltree.declared(sent_tree(made))) \
        == [("FunctionBlock", "Demo\\Drive\\FB_Motor")]


ENABLE_OUT_BLOCK = "VAR_OUTPUT\r\n    ENO : BOOL;\r\nEND_VAR\r\n"
ENABLE_OUT_ELSEWHERE = (
    "where a function declares ENO it is ENO : BOOL and its second pin, "
    "which is where the IDE puts it; move it to a VAR_OUTPUT section "
    "straight after the VAR_INPUT section that holds EN")


def function_text(*sections):
    return ("FUNCTION FC_Twice : REAL\r\n" + "".join(sections)
            + "// === IMPLEMENTATION ===\r\nFC_Twice := Value * REAL#2.0;")


def inputs_block(*lines):
    return "VAR_INPUT\r\n" + "".join(lines) + "END_VAR\r\n"


def test_a_function_with_the_enable_output_as_its_second_pin_is_sent(demo):
    project, sync_dir = demo
    write(sync_dir, TWICE, function_text(
        inputs_block(ENABLE_LINE), ENABLE_OUT_BLOCK, inputs_block(VALUE_LINE)))

    made = plan(project, sync_dir)

    assert made.outcome.ok
    assert rows(made.outcome.data["send"], "unit") == [("FC_Twice",)]


@pytest.mark.parametrize("sections", [
    (inputs_block(ENABLE_LINE, VALUE_LINE), ENABLE_OUT_BLOCK),
    (inputs_block(ENABLE_LINE), ENABLE_OUT_BLOCK.replace("BOOL", "INT"),
     inputs_block(VALUE_LINE))], ids=["after the inputs", "not a BOOL"])
def test_a_function_with_the_enable_output_elsewhere_is_refused(
        demo, sections):
    """The IDE would move it, and pin order is compared."""
    project, sync_dir = demo
    write(sync_dir, TWICE, function_text(*sections))

    made = plan(project, sync_dir)

    assert not made.outcome.ok
    assert rows(made.outcome.data["refused"], "unit", "reason") == [
        ("FC_Twice", ENABLE_OUT_ELSEWHERE)]
    assert made.xml is None


def test_a_function_of_the_project_that_loses_its_enable_input_is_refused(
        demo):
    project, sync_dir = demo
    edit(sync_dir, CLAMP, lambda text: text.replace(
        "VAR_INPUT\r\n" + ENABLE_LINE + "END_VAR\r\n", ""))

    made = plan(project, sync_dir)

    assert rows(made.outcome.data["refused"], "path", "state", "reason") \
        == [(CLAMP, states.DIFFERS, NO_ENABLE)]
    assert (made.outcome.data["send"], made.xml) == ([], None)


def test_a_name_declared_twice_is_refused_and_nothing_of_the_file_sent(demo):
    project, sync_dir = demo
    edit(sync_dir, GLOBALS, lambda text: text.replace(
        MOTOR_LINE, MOTOR_LINE + "    G_MOTOR : ST_Motor;\r\n"
    ).replace("50.0", "60.0"))

    made = plan(project, sync_dir)

    assert not made.outcome.ok
    assert rows(made.outcome.data["refused"], "unit", "state", "reason") == [
        ("Global Variables", states.DIFFERS,
         "it declares G_MOTOR more than once")]
    assert (made.outcome.data["send"], made.outcome.data["delete"],
            made.xml) == ([], [], None)


def test_types_the_project_could_not_be_read_for_are_not_overwritten(
        tmp_path):
    """A type with no text form takes `Data Types.st` out of the sync, so
    the project's types have no file to be missing or to be replaced by."""
    alias = '\r\n    <DataType Name="Alias" BaseType="INT" />'
    project = built.project(program_root(
        "Device", "C", [unit("Program", "Main")],
        data=[entity("DataType", "", "t", payload=built.TYPES % alias)]))
    assert not export(project, str(tmp_path)).ok
    write(str(tmp_path), TYPES,
          "TYPE Alias :\r\nSTRUCT\r\n    X : INT;\r\nEND_STRUCT\r\nEND_TYPE")

    made = plan(project, str(tmp_path))

    assert rows(made.outcome.data["refused"], "unit", "kind", "state") == [
        ("Data Types", "data_types", states.ONLY_ON_DISK)]
    assert "the project's own are not synced (unknown_kind)" \
        in made.outcome.error
    assert (made.outcome.data["send"], made.xml) == ([], None)


def test_a_unit_the_file_cannot_say_is_refused_and_the_rest_is_sent(demo):
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text.replace(
        "    Running : BOOL;", "    //% smcint.edge=rising\r\n"
        "    Running : BOOL;"))
    edit(sync_dir, CLAMP, lambda text: text + "\r\n")

    made = plan(project, sync_dir)

    assert not made.outcome.ok
    assert "Demo\\Drive\\FB_Motor: the variable Running has the edge " \
        "rising" in made.outcome.error
    assert rows(made.outcome.data["refused"], "path") == [(MOTOR,)]
    assert rows(made.outcome.data["send"], "path") == [(CLAMP,)]
    assert list(xmltree.declared(sent_tree(made))) \
        == [("Function", "Demo\\Math\\FC_Clamp")]


def test_a_file_that_does_not_parse_refuses_the_whole_plan(demo):
    project, sync_dir = demo
    edit(sync_dir, MOTOR, lambda text: text.replace("LastEnable : BOOL;",
                                                    "LastEnable BOOL"))

    with pytest.raises(SyncError, match="FB_Motor.st line 6: expected ':'"):
        plan(project, sync_dir)


def test_a_new_file_that_does_not_parse_refuses_it_too(demo):
    project, sync_dir = demo
    write(sync_dir, NEW_BLOCK, "FUNCTION_BLOCK FB_New\r\n")

    with pytest.raises(SyncError, match="FB_New.st line 2: there is no"):
        plan(project, sync_dir)


def test_a_folder_with_no_text_is_not_the_answer_delete_everything(tmp_path):
    with pytest.raises(SyncError, match="holds no .st file"):
        plan(open_project(DEMO), str(tmp_path))
    with pytest.raises(SyncError, match="holds no .st file"):
        plan(open_project(DEMO), str(tmp_path / "nowhere"))


def test_what_the_project_keeps_goes_into_the_file_of_an_edited_unit(
        tmp_path):
    project, sync_dir = exported(unit("FunctionBlock", "FB", [
        'D=ST\tN=Axis\tG=VAR\tEC=<ECs><EC EK="Speed" C="rpm" /></ECs>',
        'D=ST\tN=Spare\tG=VAR\tEC=<ECs><EC EK="Speed" C="unused" /></ECs>'],
        "Axis.Speed := 0;", comment="one axis", author="kc"),
        tmp_path=tmp_path)
    edit(sync_dir, "POUs/Function Blocks/FB.st", lambda text: text.replace(
        "Spare : ST;", "Reserve : ST;") + "\r\n")

    made = plan(project, sync_dir)

    (block,) = xmltree.declared(sent_tree(made)).values()
    assert block.find("Documentation").text == "one axis"
    assert block.find("AddData/Data/smcext:PouInfo").get("author") == "kc"
    axis, reserve = block.find("Vars").children
    assert axis.find("AddData/Data/smcext:VariableComment/"
                     "smcext:ElementComment/smcext:Text").text == "rpm"
    assert [child.tag for child in reserve.children] == ["Type"]


def test_what_the_project_keeps_of_a_type_and_a_global_variable_goes_too(
        tmp_path):
    types = """
    <DataType Name="ST_Word" BaseType="STRUCT" OffsetType="CJ">
      <DataType Name="Low" BaseType="BOOL" OffsetChannel="0" OffsetBit="3" />
      <DataType Name="High" BaseType="BOOL" OffsetChannel="0" OffsetBit="4" />
    </DataType>"""
    project, sync_dir = exported(data=[
        entity("DataType", "", "t", payload=built.TYPES % types),
        entity("Variables", "Global", "g", payload=built.table(
            'D=ST_Word\tN=g_Word\tG=VAR_GLOBAL\tEC=<ECs>'
            '<EC EK="Low" C="ready" /></ECs>'))], tmp_path=tmp_path)
    edit(sync_dir, TYPES, lambda text: text.replace(
        "High : BOOL;", "High : BOOL; // done"))
    edit(sync_dir, GLOBALS, lambda text: text.replace(
        "g_Word : ST_Word;", "g_Word : ST_Word; // status"))

    made = plan(project, sync_dir)

    root = sent_tree(made)
    (word,) = xmltree.declared(root).values()
    spec = word.find("UserDefinedTypeSpec")
    assert [member.find("Address").get("address")
            for member in spec.all("Member")] == ["0.3", "0.4"]
    assert spec.find(
        "AddData/Data/smcext:StructTypeSpecAdditionalProperties"
    ).get("offsetType") == "CJ"
    ((_attributes, variable),) = xmltree.global_variables(root)
    assert variable.find("Documentation").text == "status"
    assert variable.find("AddData/Data/smcext:VariableComment/"
                         "smcext:ElementComment").get("element") == "Low"


def test_an_address_an_edge_and_publication_written_in_the_text_are_sent(
        tmp_path):
    project, sync_dir = exported(
        unit("FunctionBlock", "FB", ["D=BOOL\tN=Go\tOrd=0\tG=VAR_INPUT",
                                     "D=BOOL\tN=Lamp\tG=VAR"]),
        data=[entity("Variables", "Global", "g", payload=built.table(
            "D=INT\tN=g_Count\tG=VAR_GLOBAL"))], tmp_path=tmp_path)
    edit(sync_dir, "POUs/Function Blocks/FB.st", lambda text: text.replace(
        "    Go : BOOL;", "    //% smcint.edge=rising\r\n    Go : BOOL;"
    ).replace("Lamp : BOOL;", "Lamp AT %W0.01 : BOOL;"))
    edit(sync_dir, GLOBALS, lambda text: text.replace(
        "    g_Count", "    //% smcint.publish=input\r\n    g_Count"))

    made = plan(project, sync_dir)

    assert made.outcome.ok
    root = sent_tree(made)
    (block,) = xmltree.declared(root).values()
    assert block.find("Parameters/InputVars/Variable").get("edgeDetection") \
        == "rising"
    assert block.find("Vars/Variable/Address").attributes \
        == (("address", "%W0.01"),)
    ((_attributes, count),) = xmltree.global_variables(root)
    assert count.find(
        "AddData/Data/smcext:GlobalVariableAdditionalProperties"
    ).attributes == (("networkPublish", "Input"),)
