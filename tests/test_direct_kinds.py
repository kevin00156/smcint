"""What an import writes for each kind of change, and where each kind is
let out (SPEC D4, D9, 6.1).

That what is written is what the IDE writes is tests/test_direct_reference.py.
Here it is which entries a change touches and which it leaves, which changes
are refused by name, and the table that says where a kind may be written.
"""
import itertools
import os
import re
from datetime import datetime

import pytest

from smcint.project import tasks, units
from smcint.project.container import open_container
from smcint.reach import where
from smcint.sync import content, direct
from smcint.sync.compare import compare
from smcint.sync.export import export
from tests import built
from tests.built import entity, program_root, unit
from tests.projects import DEMO, every_fixture, open_project
from tests.test_export_compare import CLAMP, GLOBALS, MOTOR, TYPES, edit, \
    locate
from tests.test_import_direct import BUILD_RESULTS, PROGRAM, Closed
from tests.test_variable_codec import XML_TABLE

INDEX = "a394f448-ac2d-4cdc-9e12-52f4ee3855ab.oem"
MOTOR_TABLE = "6df7fb59-0157-4944-a7c2-1c57a4281817.xml"
GLOBAL_TABLE = "eac4b1f1-0017-4305-8bf2-d98e8cba8181.xml"
TYPE_TABLE = "19ec051b-54e1-49eb-a1b1-6ee05624ee5c.xml"
TASK_SETTINGS = "5fc38120-8e50-4cfa-81b6-25925bde82eb.xml"
CLAMP_ENTRIES = ["7c653d85-c30d-456b-922b-ad12bc4fd80a.xml",
                 "c0029ce4-acbc-4193-8804-d8fbcf2bfc85.xml",
                 "c446cd59-60c0-445b-af69-6955be30aecc.xml"]
NEW_PROGRAM = ("PROGRAM PRG_New\r\nVAR\r\n    Count : DINT;\r\nEND_VAR\r\n"
               "// === IMPLEMENTATION ===\r\nCount := Count + 1;")
NEW_FUNCTION = ("//% smcint.namespace=Demo\\Math\r\nFUNCTION FC_New : REAL\r\n"
                "VAR_INPUT\r\n    EN : BOOL;\r\n    Value : REAL;\r\nEND_VAR\r\n"
                "// === IMPLEMENTATION ===\r\nFC_New := Value;")
NOW = datetime(2026, 1, 2, 3, 4, 5)
SLAVE = "Configurations/EtherCAT/E003.txt"
AXIS = "Configurations/Axes/X.txt"
TASKS = "Configurations/Tasks.txt"
MEMORY = "Configurations/Controller Setup/Memory Settings.txt"
LADDER = "POUs/Programs/Program0.ladder.txt"


def new_variable(text):
    return text.replace("VAR_INPUT\r\n", "VAR\r\n    Peak : REAL;\r\nEND_VAR\r\n"
                        "VAR_INPUT\r\n", 1)


def other_namespace(text):
    return text.replace("namespace=Demo\\Math", "namespace=Demo\\Util")


def other_value(text):
    return text.replace("50.0", "60.0")


def other_enabled(text):
    return text.replace("    IsEnabled = True\r\n",
                        "    IsEnabled = False\r\n")


def other_area(text):
    return text.replace("NexCpuCjMemorySettingTableCIOGeneration = True",
                        "NexCpuCjMemorySettingTableCIOGeneration = False")


def other_numerator(text):
    return text.replace("NexAxisUnitsNumerator = 8388608",
                        "NexAxisUnitsNumerator = 10000")


def new_type(text):
    return text + "\r\nTYPE ST_New :\r\nSTRUCT\r\n    A : INT;\r\n" \
        "END_STRUCT\r\nEND_TYPE\r\n"


def write(sync_dir, path, text):
    os.makedirs(os.path.dirname(locate(sync_dir, path)), exist_ok=True)
    with open(locate(sync_dir, path), "wb") as handle:
        handle.write(text.encode("utf-8"))


@pytest.fixture
def demo(tmp_path):
    return Closed(tmp_path, where.FILE)


def changed(before, after):
    """The names of the entries that differ, came or went."""
    return sorted(name for name in set(before) | set(after)
                  if before.get(name) != after.get(name))


def ran(demo):
    """Import, and say which entries that changed."""
    before = demo.entries()
    outcome = demo.run()
    assert outcome.ok, outcome.error
    assert compare(demo.place.project(), demo.text).data["changes"] == []
    return outcome, changed(before, demo.entries())


@every_fixture
def test_an_export_nobody_edited_changes_no_entry(path, tmp_path):
    project = open_project(path)
    export(project, str(tmp_path))

    made = direct.plan(project, str(tmp_path))

    assert made.outcome.ok and made.changes == {}
    assert (made.outcome.data["send"], made.outcome.data["delete"],
            made.outcome.data["refused"]) == ([], [], [])


def test_a_variable_changes_the_unit_s_table_and_not_its_body(demo):
    edit(demo.text, MOTOR, new_variable)

    _outcome, entries = ran(demo)

    assert entries == sorted([MOTOR_TABLE, BUILD_RESULTS])


def test_a_namespace_changes_the_index_and_the_unit_stays_the_one_it_was(demo):
    before = {found.entity.id for found in units.program_roots(
        demo.place.project().top)[0].units}
    edit(demo.text, CLAMP, other_namespace)

    outcome, entries = ran(demo)

    assert entries == sorted([INDEX, BUILD_RESULTS])
    after = {found.entity.id: found for found in units.program_roots(
        demo.place.project().top)[0].units}
    assert set(after) == before
    assert [(found.namespace, found.entity.attributes["DN"])
            for found in after.values() if found.name == "FC_Clamp"] \
        == [("Demo\\Util", "FC_Clamp {Demo\\Util}")]
    assert [row["unit"] for row in outcome.data["sent"]] \
        == ["Demo\\Util\\FC_Clamp"]
    assert outcome.data["deleted"] == []


def test_a_name_spelled_otherwise_is_not_a_unit_renamed(demo):
    edit(demo.text, CLAMP, lambda text: text.replace(
        "FUNCTION FC_Clamp : REAL", "FUNCTION fc_clamp : REAL"))
    before = demo.entries()

    outcome = demo.run()

    assert not outcome.ok
    assert "spells its name fc_clamp" in outcome.error
    assert demo.entries() == before


def test_a_global_variable_changes_the_global_table_alone(demo):
    edit(demo.text, GLOBALS, other_value)

    outcome, entries = ran(demo)

    assert entries == sorted([GLOBAL_TABLE, BUILD_RESULTS])
    assert [(row["unit"], row["kind"]) for row in outcome.data["replaced"]] \
        == [("g_Speed", "global_variable")]


def test_a_data_type_changes_the_type_payload_alone(demo):
    edit(demo.text, TYPES, new_type)

    _outcome, entries = ran(demo)

    assert entries == sorted([TYPE_TABLE, BUILD_RESULTS])


def test_a_new_program_comes_with_three_payloads_and_is_named_as_run_by_no_task(
        demo):
    write(demo.text, "POUs/Programs/PRG_New.st", NEW_PROGRAM)
    before = set(demo.entries())

    outcome, entries = ran(demo)

    assert len(set(demo.entries()) - before) == 3
    assert len(entries) == 5 and {INDEX, BUILD_RESULTS} <= set(entries)
    assert [(message["level"], "PRG_New" in message["text"],
             "no task runs it" in message["text"])
            for message in outcome.messages] == [("warning", True, True)]
    assert outcome.data["replaced"] == []


def test_a_new_function_comes_with_two_payloads_and_no_message(demo):
    write(demo.text, "POUs/Functions/FC_New.st", NEW_FUNCTION)
    before = set(demo.entries())

    outcome, _entries = ran(demo)

    assert len(set(demo.entries()) - before) == 2
    assert outcome.messages == []
    assert "Demo\\Math\\FC_New" in [
        "%s\\%s" % (found.namespace, found.name) for found
        in units.program_roots(demo.place.project().top)[0].units]


def test_a_new_unit_is_named_and_dated_as_the_plan_is_told(demo):
    write(demo.text, "POUs/Functions/FC_New.st", NEW_FUNCTION)
    numbers = itertools.count(1)

    made = direct.plan(demo.place.project(), demo.text, now=NOW,
                       new_id=lambda: "id-%d" % next(numbers))

    index = made.changes[INDEX].decode("utf-8")
    assert index.count('dateCreated="01/02/2026 03:04:05"') == 7
    assert {"id-%d.xml" % number for number in range(1, 15)} \
        & set(made.changes) == {"id-5.xml", "id-11.xml"}


def test_a_deleted_unit_takes_every_entry_it_owned_and_nothing_else(demo):
    os.remove(locate(demo.text, CLAMP))
    before = demo.entries()

    outcome, entries = ran(demo)

    assert sorted(set(before) - set(demo.entries())) == CLAMP_ENTRIES
    assert entries == sorted(CLAMP_ENTRIES + [INDEX, BUILD_RESULTS])
    assert [row["unit"] for row in outcome.data["deleted"]] \
        == ["Demo\\Math\\FC_Clamp"]
    assert outcome.data["deleted"] == outcome.data["replaced"]


def test_a_unit_that_became_another_kind_of_unit_is_one_gone_and_one_new(
        demo):
    os.remove(locate(demo.text, CLAMP))
    write(demo.text, "POUs/Function Blocks/FC_Clamp.st",
          "FUNCTION_BLOCK FC_Clamp\r\n// === IMPLEMENTATION ===\r\n")

    outcome, _entries = ran(demo)

    assert [(row["unit"], row["kind"]) for row in outcome.data["sent"]] \
        == [("FC_Clamp", "function_block")]
    assert [(row["unit"], row["kind"]) for row in outcome.data["deleted"]] \
        == [("Demo\\Math\\FC_Clamp", "function")]


def test_several_kinds_at_once_are_one_write(demo):
    edit(demo.text, MOTOR, new_variable)
    edit(demo.text, GLOBALS, other_value)
    edit(demo.text, TYPES, new_type)
    os.remove(locate(demo.text, CLAMP))
    write(demo.text, "POUs/Programs/PRG_New.st", NEW_PROGRAM)

    outcome, _entries = ran(demo)

    assert len(outcome.data["sent"]) == 4
    assert len(os.listdir(demo.kept)) == 1


def run_by_a_task(path):
    """Have the task of the demo at this path run PRG_Demo: its settings
    name a program by its tracking id, written without the dashes."""
    container = open_container(path)
    settings = container.read(TASK_SETTINGS)
    assert b"9bbcc898d2ea444b9904646911d93e72" in settings
    container.write({TASK_SETTINGS: settings.replace(
        b"9bbcc898d2ea444b9904646911d93e72",
        b"3091ce0004754b969a22c8e9fdca1990")}, lambda written: None)


def test_a_program_that_a_task_runs_is_not_deleted(demo):
    run_by_a_task(demo.path)
    os.remove(locate(demo.text, PROGRAM))
    before = demo.entries()

    outcome = demo.run()

    assert not outcome.ok
    assert "the task PrimaryTask runs PRG_Demo" in outcome.error
    assert [row["unit"] for row in outcome.data["refused"]] == ["PRG_Demo"]
    assert demo.entries() == before


@every_fixture
def test_the_programs_tasks_run_are_the_ones_the_projects_name(path):
    """Whatever payload of a project names a program to run is found as a
    task that runs it: no fixture names one in a place the refusal does not
    look, or by anything but a program's tracking id."""
    project = open_project(path)
    entities = list(project.top.walk())
    named = {name for entity in entities
             for name in re.findall(rb'IniFileTrackingId="([0-9a-f]{32})"',
                                    project.payload(entity) or b"")}
    found = {entity.attributes["trackingId"].replace("-", "").encode()
             for entity in entities
             if units.KINDS.get(entity.type) == units.PROGRAM
             and tasks.running(project, entity)}

    assert found == named
    assert named


def test_a_program_that_no_task_runs_is_deleted(demo):
    os.remove(locate(demo.text, PROGRAM))

    outcome, _entries = ran(demo)

    assert [row["unit"] for row in outcome.data["deleted"]] == ["PRG_Demo"]


def test_an_axis_variable_left_out_of_the_text_is_kept(demo):
    edit(demo.text, GLOBALS, lambda text: text.replace(
        "    X AT MC://_MC_AX[0] : _sAXIS_REF;\r\n", ""))
    before = demo.entries()

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert outcome.data["send"] == outcome.data["delete"] == []
    assert demo.entries() == before


def test_an_axis_variable_written_otherwise_is_refused_by_its_name(demo):
    edit(demo.text, GLOBALS, lambda text: text.replace(
        "    X AT MC://_MC_AX[0] : _sAXIS_REF;\r\n",
        "    X AT MC://_MC_AX[1] : _sAXIS_REF;\r\n"))
    before = demo.entries()

    outcome = demo.run()

    assert not outcome.ok
    assert [row["unit"] for row in outcome.data["refused"]] == ["X"]
    assert "the variable of an axis" in outcome.error
    assert demo.entries() == before


def test_what_one_name_of_a_file_cannot_have_refuses_every_changed_name(demo):
    edit(demo.text, TYPES, lambda text: new_type(text).replace(
        "    Speed : REAL; // actual speed",
        "    Speed : REAL := 1.0; // actual speed"))

    outcome = demo.run()

    assert sorted(row["unit"] for row in outcome.data["refused"]) \
        == ["ST_Motor", "ST_New"]
    assert outcome.error.count("take ':= 1.0' out of the text") == 2
    assert outcome.data["sent"] == []


def test_a_refused_plan_holds_no_change_at_all(demo):
    edit(demo.text, MOTOR, new_variable)
    edit(demo.text, GLOBALS, lambda text: text.replace(
        "    X AT MC://_MC_AX[0] : _sAXIS_REF;\r\n",
        "    X AT MC://_MC_AX[1] : _sAXIS_REF;\r\n"))

    made = direct.plan(demo.place.project(), demo.text)

    assert not made.outcome.ok and made.changes == {}
    assert [row["unit"] for row in made.outcome.data["send"]] \
        == ["Demo\\Drive\\FB_Motor"]


FB_NEW = "FUNCTION_BLOCK FB_New\r\n// === IMPLEMENTATION ===\r\n"


def one_change_of(kind, text):
    """Make the one change to the demo's text that is of this kind."""
    edits = {direct.BODY: (PROGRAM, lambda said: said + "\r\n// edited"),
             direct.TABLE: (MOTOR, new_variable),
             direct.ATTRIBUTES: (CLAMP, other_namespace),
             direct.GLOBALS: (GLOBALS, other_value),
             direct.TYPES: (TYPES, new_type),
             direct.SLAVE_VALUES: (SLAVE, other_enabled),
             direct.AXIS_PARAMETERS: (AXIS, other_numerator),
             direct.SETUP_VALUES: (MEMORY, other_area),
             direct.TASK_PROGRAMS: (TASKS, lambda said: said.replace(
                 "        Program0\r\n",
                 "        Program0\r\n        PRG_Demo\r\n")),
             direct.LADDER_TABLE: (LADDER, lambda said: said.replace(
                 "VAR\r\n", "VAR\r\n    nAdded : INT;\r\n", 1)),
             direct.INLINE_TEXT: (LADDER, lambda said: said.replace(
                 "\r\n    [ST]\r\n", "\r\n    [ST]\r\n        // edited\r\n",
                 1))}
    new = {direct.NEW_PROGRAM: ("POUs/Programs/PRG_New.st", NEW_PROGRAM),
           direct.NEW_FUNCTION: ("POUs/Functions/FC_New.st", NEW_FUNCTION),
           direct.NEW_FUNCTION_BLOCK: ("POUs/Function Blocks/FB_New.st",
                                       FB_NEW)}
    if kind == direct.GROUP_PARAMETERS:
        pytest.skip("the demo has no axes group; "
                    "tests/test_settings_import.py changes one")
    if kind in edits:
        edit(text, *edits[kind])
    elif kind in new:
        write(text, *new[kind])
    else:
        os.remove(locate(text, CLAMP))


@pytest.mark.parametrize("kind", sorted(direct.KINDS))
@pytest.mark.parametrize("place", [where.FILE, where.STORE])
def test_every_kind_is_written_into_a_project_file_and_a_store_project(
        tmp_path, kind, place):
    if place not in direct.KINDS[kind].passed:
        pytest.skip("%s is not yet let out there" % kind)
    demo = Closed(tmp_path, place)
    one_change_of(kind, demo.text)

    outcome, entries = ran(demo)

    assert outcome.data["sent"] + outcome.data["deleted"]
    assert BUILD_RESULTS in entries


@pytest.mark.parametrize("kind", sorted(direct.KINDS))
def test_a_kind_a_place_has_not_taken_is_refused_there_by_what_it_is_called(
        tmp_path, monkeypatch, kind):
    monkeypatch.setitem(direct.KINDS, kind, direct.Kind(
        direct.KINDS[kind].what, frozenset({direct.FILE})))
    demo = Closed(tmp_path, where.STORE)
    before = demo.entries()
    one_change_of(kind, demo.text)

    outcome = demo.run()

    assert not outcome.ok
    assert ("smcint does not yet write %s into a project of the IDE's "
            "store" % direct.KINDS[kind].what) in outcome.error
    assert demo.entries() == before


def test_a_store_project_written_to_comes_out_as_a_project_file_does(
        tmp_path):
    results = []
    for kind in (where.FILE, where.STORE):
        (tmp_path / kind).mkdir()
        demo = Closed(tmp_path / kind, kind)
        edit(demo.text, MOTOR, new_variable)
        edit(demo.text, TYPES, new_type)
        os.remove(locate(demo.text, CLAMP))
        before = demo.entries()
        assert demo.run().ok
        results.append({name: data for name, data in demo.entries().items()
                        if before.get(name) != data})
        results.append(set(before) - set(demo.entries()))

    assert results[:2] == results[2:]


def test_a_library_project_is_not_written_at_all(tmp_path):
    project = built.project(
        *program_root("Library", "Mine", [unit("Function", "F", [
            "D=BOOL\tN=EN\tOrd=0\tRO=1\tG=VAR_INPUT",
            "D=REAL\tN=F\tG=RETURN"], "F := 1.0;")])["children"],
        top_type="Library")
    export(project, str(tmp_path))
    edit(str(tmp_path), "POUs/Functions/F.st", lambda text: text + "\r\n")

    made = direct.plan(project, str(tmp_path))

    assert not made.outcome.ok and made.changes == {}
    assert "into a library project" in made.outcome.error


def test_a_variable_table_in_the_xml_form_is_refused_by_the_unit_s_name(
        tmp_path):
    table = entity("Variables", "StructuredTextFunctionBlock", "v",
                   payload=XML_TABLE.decode("utf-8"))
    block = entity("FunctionBlock", "StructuredText", "FB", children=[
        table, entity("PouBody", "StructuredText", "b",
                      payload=built.BODY % "")])
    project = built.project(program_root("Device", "C", [block]))
    export(project, str(tmp_path))
    edit(str(tmp_path), "POUs/Function Blocks/FB.st",
         lambda text: text.replace("Start : BOOL := FALSE;",
                                   "Start : BOOL := TRUE;"))

    made = direct.plan(project, str(tmp_path))

    assert [row["unit"] for row in made.outcome.data["refused"]] == ["FB"]
    assert "XML form of a variable table is not written" \
        in made.outcome.error


def test_no_group_of_the_project_s_for_a_new_unit_is_a_refusal(tmp_path):
    project = built.project(program_root("Device", "C", [
        unit("Program", "Main")]))
    export(project, str(tmp_path))
    write(str(tmp_path), "POUs/Functions/FC_New.st", NEW_FUNCTION.replace(
        "//% smcint.namespace=Demo\\Math\r\n", ""))

    made = direct.plan(project, str(tmp_path))

    assert "0 folders for a function" in made.outcome.error


def unit_content(**changes):
    said = dict(keyword=content.FUNCTION_BLOCK, name="U", returns=None,
                namespace="A", using=("B",), body="x := 1;",
                variables=(content.Variable("v", "INT", "VAR"),))
    return content.Unit(**dict(said, **changes))


@pytest.mark.parametrize("changes, kinds", [
    ({}, []),
    ({"body": "x := 2;"}, [direct.BODY]),
    ({"body": "x := 1;\r"}, [direct.BODY]),
    ({"variables": ()}, [direct.TABLE]),
    ({"namespace": "C"}, [direct.ATTRIBUTES]),
    ({"using": ()}, [direct.ATTRIBUTES]),
    ({"name": "u"}, [direct.ATTRIBUTES]),
    ({"namespace": "", "variables": (), "body": ""},
     [direct.ATTRIBUTES, direct.TABLE, direct.BODY])])
def test_the_kinds_of_change_between_two_states_of_a_unit(changes, kinds):
    assert direct.kinds_of(unit_content(), unit_content(**changes)) == kinds


def test_every_kind_of_change_is_in_the_table_with_how_a_refusal_names_it():
    assert set(direct.KINDS) == {
        direct.BODY, direct.TABLE, direct.ATTRIBUTES, direct.GLOBALS,
        direct.TYPES, direct.NEW_PROGRAM, direct.NEW_FUNCTION_BLOCK,
        direct.NEW_FUNCTION, direct.DELETED_UNIT, direct.SLAVE_VALUES,
        direct.AXIS_PARAMETERS, direct.GROUP_PARAMETERS,
        direct.SETUP_VALUES, direct.TASK_PROGRAMS, direct.INLINE_TEXT,
        direct.LADDER_TABLE}
    assert all(kind.what and kind.passed <= {direct.FILE, direct.STORE}
               for kind in direct.KINDS.values())


def test_the_demo_is_what_these_tests_take_it_for():
    project = open_project(DEMO)

    assert project.container.solution_id + ".oem" == INDEX
    assert all(name in project.container.names() for name in [
        MOTOR_TABLE, GLOBAL_TABLE, TYPE_TABLE, TASK_SETTINGS, BUILD_RESULTS]
        + CLAMP_ENTRIES)
