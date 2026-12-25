"""discover names every unit, synced or not, and what else the file holds.

It is what somebody runs when a unit never reached the disk, so it has to
answer for a project that export refuses, and it must not need a sync folder.
"""
from dataclasses import replace

from smcint.project import controller
from smcint.project.units import program_roots
from smcint.sync.discover import discover
from tests import built
from tests.built import entity, program_root, unit
from tests.projects import DEMO, every_fixture, open_project


def test_the_demo_is_listed_unit_by_unit():
    outcome = discover(open_project(DEMO))

    assert outcome.ok
    assert outcome.data["controllers"] == ["new_Controller_0"]
    assert outcome.data["units"] == [
        {"unit": "PRG_Demo", "kind": "program", "synced": True,
         "path": "POUs/Programs/PRG_Demo.st"},
        {"unit": "Demo\\Math\\FC_Clamp", "kind": "function", "synced": True,
         "path": "POUs/Functions/FC_Clamp.st"},
        {"unit": "Demo\\Drive\\FB_Motor", "kind": "function_block",
         "synced": True, "path": "POUs/Function Blocks/FB_Motor.st"},
        {"unit": "Global Variables", "kind": "global_variables",
         "synced": True, "path": "Data/Global Variables.st"},
        {"unit": "Data Types", "kind": "data_types", "synced": True,
         "path": "Data/Data Types.st"},
        {"unit": "Program0", "kind": "program", "synced": False,
         "reason": "ladder"}]
    assert outcome.data["by_kind"] == {
        "program": 2, "function": 1, "function_block": 1,
        "global_variables": 1, "data_types": 1}


@every_fixture
def test_every_unit_of_the_index_is_counted_once(path):
    project = open_project(path)
    in_index = sum(entity.type in ("Program", "FunctionBlock", "Function")
                   for entity in project.top.walk())

    outcome = discover(project)

    pous = [row for row in outcome.data["units"]
            if row["kind"] in ("program", "function_block", "function")]
    assert len(pous) == in_index
    assert outcome.data["total"] == sum(1 for _ in project.top.walk())
    assert outcome.data["not_synced"] == [
        {"unit": row["unit"], "kind": row["kind"], "reason": row["reason"]}
        for row in outcome.data["units"] if not row["synced"]]


def test_what_no_synced_unit_was_read_from_is_listed_as_opaque():
    outcome = discover(open_project(DEMO))
    opaque = outcome.data["opaque"]

    axes = [row for row in opaque if row["type"] == "AxisSettingEntity"]
    assert [row["name"] for row in axes] == ["X", "Y", "EncoderAxis"]
    assert all(row["entries"] == ["xml"] for row in axes)
    # A ladder body is carried, so it is here; a synced body is not.
    bodies = [row for row in opaque if row["type"] == "PouBody"]
    assert len(bodies) == 1
    assert {row["subtype"] for row in bodies} == {"Ladder"}
    assert all(row["entries"] for row in opaque)


def test_each_controller_is_named_by_its_model_not_its_subtype():
    project = open_project(DEMO)
    # The index calls this NX1P2 by the subtype every controller gets.
    assert [root.entity.subtype
            for root in program_roots(project.top)] == ["NJ501"]

    outcome = discover(project)

    assert outcome.data["models"] == [
        {"controller": "new_Controller_0", "model": "NX1P2",
         "detail": "1040DT", "version": "1.40",
         "entries": ["CommunicationSetting", "NexBreakpointGroup",
                     "NexBuildResults", "NexBuildVerifierGroup",
                     "NexTransferInformation", "xml"]}]
    assert "NJ501" not in str(outcome.data)


def test_a_controller_that_does_not_say_its_model_is_named_so():
    project = built.project(program_root("Device", "C", [
        unit("Program", "Main")]))

    outcome = discover(project)

    assert outcome.ok
    assert outcome.data["models"][0]["controller"] == "C"
    assert outcome.data["models"][0]["model"] is None
    assert "C does not say what controller it is" in [
        message["text"] for message in outcome.messages]


def test_a_project_export_refuses_is_still_listed():
    project = built.project(
        program_root("Device", "Left", [unit("Program", "Main")]),
        program_root("Device", "Right", [unit("Program", "Main")]))

    outcome = discover(project)

    assert outcome.ok
    assert outcome.data["controllers"] == ["Left", "Right"]
    assert len(outcome.data["units"]) == 2
    assert "2 controller programs" in outcome.messages[0]["text"]


def test_a_unit_of_unknown_kind_makes_discover_not_ok():
    project = built.project(program_root("Device", "C", [
        entity("Program", "StructuredText", "Hollow")]))

    outcome = discover(project)

    assert not outcome.ok
    assert "Hollow" in outcome.error
    assert outcome.data["units"] == [
        {"unit": "Hollow", "kind": "program", "synced": False,
         "reason": "unknown_kind"}]


def test_a_unit_version_is_shown_as_the_ide_shows_it(monkeypatch):
    project = open_project(DEMO)
    (root,) = program_roots(project.top)
    held = controller.decode(project.payload(root.entity))
    monkeypatch.setattr(controller, "decode", lambda _data: replace(
        held, version=(1, 9)))

    assert discover(project).data["models"][0]["version"] == "1.09"
