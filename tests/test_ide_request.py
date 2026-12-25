"""The request the IDE helper reads (SPEC 6.5, D17).

The helper runs elevated on what a file says, so the file can only name an
operation of the fixed list and give it the arguments listed for it. What
is not listed refuses the whole request.
"""
import json

import pytest

from smcint.ide import request
from smcint.ide.errors import BadRequest


def said(operation, **arguments):
    return json.dumps({"operation": operation,
                       "arguments": arguments}).encode("utf-8")


def refusal(data):
    with pytest.raises(BadRequest) as caught:
        request.parse(data)
    return str(caught.value)


def test_the_operations_are_the_sixteen_of_the_spec_and_no_other():
    assert set(request.SHAPES) == {"find", "save", "rebuild", "import_xml",
                                   "import_sizing", "tree", "delete_units",
                                   "open", "close", "delete_types",
                                   "close_project", "open_listed",
                                   "close_start_page", "new_project",
                                   "add_rack_units", "set_option_board"}


NEW = {"name": "Press", "model": "NX1P2", "detail": "1040DT",
       "version": "1.40"}


def test_new_project_takes_a_name_and_a_controller_and_no_window():
    assert request.parse(said("new_project", **NEW)).arguments == NEW
    assert request.parse(said("new_project", **dict(NEW, name="壓合機 1"))) \
        .arguments["name"] == "壓合機 1"
    assert "project" in refusal(said("new_project", project="Line", **NEW))
    for missing in NEW:
        assert missing in refusal(said("new_project", **{
            key: value for key, value in NEW.items() if key != missing}))


def test_rack_units_are_named_by_their_models_in_the_order_they_go_in():
    asked = request.parse(said("add_rack_units", project="Line", pid=7,
                               models=["NX-OC4633", "NX-OC4633"]))

    assert asked.arguments["models"] == ["NX-OC4633", "NX-OC4633"]
    for models in ([], "NX-OC4633", ["nx-oc4633"], ["NX OC4633"], [7],
                   ["NX-OC4633\n"], ["-NX"], ["NX-" + "A" * 40]):
        assert "models of add_rack_units" in refusal(
            said("add_rack_units", project="Line", models=models))
    assert "project" in refusal(said("add_rack_units",
                                     models=["NX-OC4633"]))


def test_an_option_board_is_named_by_its_slot_and_as_a_project_names_it():
    asked = request.parse(said("set_option_board", project="Line", slot=1,
                               board="NX1W-MAB22110"))

    assert asked.arguments == {"project": "Line", "slot": 1,
                               "board": "NX1W-MAB22110"}
    for slot in (0, 3, "1", 1.0, True):
        assert "slot of set_option_board" in refusal(said(
            "set_option_board", project="Line", slot=slot,
            board="NX1W-MAB22110"))
    for board in ("", "未安裝", "NX1W MAB221", 7, "NX1W-" + "A" * 40):
        assert "board of set_option_board" in refusal(said(
            "set_option_board", project="Line", slot=1, board=board))


@pytest.mark.parametrize("argument, value", [
    ("name", ""), ("name", " Press"), ("name", "Press\n2"), ("name", 3),
    ("model", "nx1p2"), ("model", "NX1P2 "), ("model", "NX-1"), ("model", ""),
    ("detail", "1040dt"), ("detail", "1040DT\t"), ("detail", 1040),
    ("version", "1.4"), ("version", "1,40"), ("version", "v1.40"),
    ("version", 1.4)])
def test_new_project_types_nothing_but_a_model_a_detail_and_a_version(
        argument, value):
    """What goes into the form's lists goes in as keys (SPEC 9.1 F99), so
    nothing may be asked for that is written with any other key."""
    assert "%s of new_project" % argument in refusal(
        said("new_project", **dict(NEW, **{argument: value})))


def test_close_start_page_takes_a_process_and_nothing_else():
    assert request.parse(said("close_start_page", pid=7)).arguments ==         {"pid": 7}
    assert "pid" in refusal(said("close_start_page"))
    assert "project" in refusal(said("close_start_page", pid=7,
                                     project="Line"))


def test_delete_types_takes_names_as_the_editor_shows_them():
    asked = request.parse(said("delete_types", project="Line",
                               names=["ST_Motor", "E_Mode"]))

    assert asked.arguments["names"] == ["ST_Motor", "E_Mode"]
    for names in ([], "ST_Motor", ["ST_Motor", "ST_Motor"], [" ST_Motor"],
                  ["ST\nMotor"], [3]):
        assert "names of delete_types" in refusal(
            said("delete_types", project="Line", names=names))


def test_open_takes_a_project_file_on_a_local_drive_and_no_window():
    asked = request.parse(said("open", path="C:\\x\\Line.smc2"))

    assert asked.arguments == {"path": "C:\\x\\Line.smc2"}
    assert "project file" in refusal(said("open", path="C:\\x\\run.exe"))
    assert "local drive" in refusal(said("open", path="\\\\pc\\x.smc2"))
    assert "project" in refusal(said("open", path="C:\\x\\Line.smc2",
                                     project="Line"))


def test_close_has_to_say_what_becomes_of_what_is_unsaved():
    assert "unsaved" in refusal(said("close", project="Line"))
    assert "must be" in refusal(said("close", project="Line",
                                     unsaved="save"))
    assert request.parse(said("close", project="Line", unsaved="refuse",
                              pid=7)).arguments["unsaved"] == "refuse"


def test_only_a_copy_an_ide_was_started_on_is_closed_on_what_is_unsaved():
    copy = "smcint-build-0a1b2c3d"

    assert request.parse(said("close", project=copy,
                              unsaved="discard")).arguments["project"] == copy
    for project in ("Line", copy + "x", "my " + copy, "smcint-build-XYZ"):
        assert "somebody's project" in refusal(
            said("close", project=project, unsaved="discard"))


def test_a_request_gives_its_operation_and_its_arguments():
    asked = request.parse(said("delete_units", project="Line", pid=4242,
                               labels=["FB_A", "FC_Clamp {Demo\\Math}"]))

    assert asked.operation == "delete_units"
    assert asked.arguments == {"project": "Line", "pid": 4242,
                               "labels": ["FB_A", "FC_Clamp {Demo\\Math}"]}


def test_find_takes_no_arguments_and_may_leave_them_out():
    assert request.parse(b'{"operation": "find"}').arguments == {}
    assert "project" in refusal(said("find", project="Line"))


def test_a_byte_order_mark_is_not_a_reason_to_refuse():
    assert request.parse(b"\xef\xbb\xbf" + said("find")).operation == "find"


@pytest.mark.parametrize("operation", [
    "shut", "", "FIND", "os.system", None, 3, ["find"]])
def test_an_operation_that_is_not_listed_is_refused(operation):
    assert "unknown operation" in refusal(
        json.dumps({"operation": operation}).encode("utf-8"))


def test_a_key_beside_operation_and_arguments_is_refused():
    data = json.dumps({"operation": "find", "arguments": {},
                       "command": "calc.exe"}).encode("utf-8")

    assert "command" in refusal(data)


def test_an_argument_that_is_not_listed_is_refused():
    assert "shell" in refusal(said("save", project="Line", shell="x"))


@pytest.mark.parametrize("operation", ["save", "rebuild", "tree",
                                       "import_xml", "delete_units"])
def test_every_operation_on_a_project_must_say_which(operation):
    assert "project" in refusal(said(operation))


def test_what_an_operation_needs_must_be_there():
    assert "path" in refusal(said("import_xml", project="Line"))
    assert "labels" in refusal(said("delete_units", project="Line"))


@pytest.mark.parametrize("data", [
    b"", b"not json", b"[]", b'"find"', b"\xff\xfe", b"{",
    b'{"operation": "find", "arguments": []}'])
def test_what_is_not_a_request_object_is_refused(data):
    refusal(data)


def test_a_request_that_is_too_large_is_refused_unread():
    assert "larger" in refusal(b" " * (request.MAX_BYTES + 1))


@pytest.mark.parametrize("project", ["", "   ", 3, None, ["Line"]])
def test_a_project_is_a_name(project):
    assert "project" in refusal(said("save", project=project))


@pytest.mark.parametrize("pid", [0, -4, "4242", 1.5, True, None])
def test_a_process_id_is_a_whole_number_above_zero(pid):
    assert "pid" in refusal(said("save", project="Line", pid=pid))


@pytest.mark.parametrize("timeout", [0, -1, "60", True, None])
def test_a_timeout_is_seconds_above_zero(timeout):
    assert "timeout" in refusal(said("save", project="Line",
                                     timeout=timeout))


def test_a_timeout_may_be_a_fraction():
    asked = request.parse(said("rebuild", project="Line", timeout=90.5))

    assert asked.arguments["timeout"] == 90.5


@pytest.mark.parametrize("path", [
    "import.xml", "..\\import.xml", "\\import.xml",
    "\\\\server\\share\\import.xml", "//server/share/import.xml",
    "http://host/import.xml", "C:import.xml", "", 7, None,
    "C:\\x\\a\nb.xml", "d:/work/a.xml", "C:\\work/a.xml"])
def test_the_file_to_import_is_a_full_path_on_a_local_drive(path):
    """Written with `\\`: the system's file dialog opens nothing for a
    path with `/` in it (SPEC 9.1 F105)."""
    assert "path" in refusal(said("import_xml", project="Line", path=path))


@pytest.mark.parametrize("path", ["C:\\work\\import.xml", "d:\\work\\a.xml"])
def test_a_full_local_path_is_taken(path):
    asked = request.parse(said("import_xml", project="Line", path=path))

    assert asked.arguments["path"] == path


@pytest.mark.parametrize("labels", [
    [], "FB_A", None, [3], [""], ["FB_A", "FB_A"], [" FB_A"], ["FB_A "],
    ["FB_A\n - FB_B"], ["FB_A\r"], ["FB_A\tx"]])
def test_labels_are_tree_labels_on_one_line_each_named_once(labels):
    assert "labels" in refusal(said("delete_units", project="Line",
                                    labels=labels))
