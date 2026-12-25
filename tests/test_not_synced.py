"""Every unit that gets no file is named, with the reason (SPEC D7).

The fixtures hold ladder units and nothing else that is left out, so the
other reasons are tried on projects built in memory (tests/built.py).

`unknown_kind` is the one reason that makes a run not ok: such a unit should
have had a file. The other three are units no command is asked to write.
"""
import pytest

from smcint.sync.compare import compare
from smcint.sync.errors import SyncError
from smcint.sync.export import export
from smcint.sync.snapshot import Snapshot
from tests import built
from tests.built import entity, library, program_root, unit


def controller(*units, name="Controller", extra=()):
    return entity("Device", "NJ501", name, children=[
        *program_root("Device", name, units)["children"], *extra])


def rows(project):
    return Snapshot(project).not_synced


def test_a_structured_text_unit_is_synced():
    snapshot = Snapshot(built.project(controller(
        unit("Program", "Main", ["D=BOOL\tN=Run\tG=VAR"], "Run := TRUE;"))))

    assert snapshot.not_synced == []
    assert [item.path for item in snapshot.items] \
        == ["POUs/Programs/Main.st"]
    assert snapshot.items[0].text == (
        "PROGRAM Main\r\nVAR\r\n    Run : BOOL;\r\nEND_VAR\r\n"
        "// === IMPLEMENTATION ===\r\nRun := TRUE;")


def test_a_ladder_unit_is_named():
    project = built.project(controller(
        unit("FunctionBlock", "Feeder", body_subtype="Ladder",
             body='{"Rungs": []}')))

    assert rows(project) == [{"unit": "Feeder", "kind": "function_block",
                              "reason": "ladder"}]


def test_a_protected_unit_is_named():
    project = built.project(controller(
        unit("Function", "Secret", body=built.PROTECTED,
             namespace="Vendor\\Lib")))

    assert rows(project) == [{"unit": "Vendor\\Lib\\Secret",
                              "kind": "function", "reason": "protected"}]


def test_a_unit_of_a_referenced_library_is_named():
    project = built.project(controller(
        unit("Program", "Main"),
        extra=[library("Lib", [unit("FunctionBlock", "Theirs"),
                               unit("Function", "Hidden",
                                    body=built.PROTECTED)])]))

    assert rows(project) == [
        {"unit": "Theirs", "kind": "function_block", "reason": "library"},
        {"unit": "Hidden", "kind": "function", "reason": "library"}]


def test_a_library_project_syncs_its_own_units():
    project = built.project(
        *program_root("Library", "Mine", [unit("Function", "F", [
            "D=REAL\tN=F\tG=RETURN"], "F := 1.0;")])["children"],
        top_type="Library")

    snapshot = Snapshot(project)

    assert snapshot.not_synced == []
    assert [item.path for item in snapshot.items] == ["POUs/Functions/F.st"]


@pytest.mark.parametrize("broken, detail", [
    (unit("Program", "Main", body="<Other />"), "no Text element"),
    (unit("Program", "Main", body_subtype="SFC", body="chart"), "not XML"),
    (unit("Function", "F"), "0 return rows"),
    (unit("Program", "Main", ["D=REAL\tN=Main\tG=RETURN"]), "1 return rows"),
    (unit("Program", "Main", ["D=BOOL\tN=Run\tG=var local"]), "read back"),
    (unit("Program", "Main", ["D=BOOL\tN=Run\tAT=a : b\tG=VAR"]),
     "something else"),
    (unit("Program", "a/b"), "file name"),
    (entity("Program", "StructuredText", "Main"), "0 variable table"),
], ids=lambda value: value if isinstance(value, str) else "")
def test_a_unit_that_cannot_be_brought_to_text_is_unknown_kind(
        broken, detail, tmp_path):
    project = built.project(controller(broken, unit("Program", "Fine")))

    outcome = export(project, str(tmp_path))

    assert not outcome.ok
    assert broken["name"] in outcome.error
    assert outcome.data["not_synced"] == [
        {"unit": broken["name"], "kind": "program"
         if broken["type"] == "Program" else "function",
         "reason": "unknown_kind"}]
    assert [message["level"] for message in outcome.messages] == ["warning"]
    assert detail in outcome.messages[0]["text"]
    assert outcome.data["files"] == 1


def test_a_unit_left_out_is_not_a_file_to_delete(tmp_path):
    """SPEC D3: a unit with no file is never `only_in_project`."""
    project = built.project(controller(
        unit("Program", "Main"),
        unit("Program", "Feeder", body_subtype="Ladder", body="{}")))
    export(project, str(tmp_path))

    outcome = compare(project, str(tmp_path))

    assert outcome.data["changes"] == []
    assert outcome.data["same"] == 1


def test_two_controllers_are_refused_by_name(tmp_path):
    project = built.project(
        controller(unit("Program", "Main"), name="Left"),
        controller(unit("Program", "Main"), name="Right"))

    with pytest.raises(SyncError, match="2 controller programs .Left, Right"):
        export(project, str(tmp_path))
    with pytest.raises(SyncError, match="2 controller programs"):
        compare(project, str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_a_project_with_no_program_is_refused(tmp_path):
    with pytest.raises(SyncError, match="0 controller programs"):
        export(built.project(entity("Device", "HMI", "Panel")), str(tmp_path))


def test_two_units_that_would_share_a_file_are_refused(tmp_path):
    project = built.project(controller(
        unit("FunctionBlock", "Valve", namespace="A"),
        unit("FunctionBlock", "VALVE", namespace="B")))

    with pytest.raises(SyncError, match=r"one file: .*A\\Valve, B\\VALVE"):
        export(project, str(tmp_path))
    assert list(tmp_path.iterdir()) == []
