"""The files export writes for reading and no command reads (SPEC 4.4).

Four things are held here. They are written, for what the project holds and
nothing else. They are the same bytes whenever the project is the same. No
command but `export` looks at them: gone, changed or added to, they leave
`compare` and both ways of importing with nothing to do. And what smcint
cannot read in one of them is shown in its place and named in the record,
while the export goes on and stays ok (SPEC D7).

The orphans among them are in tests/test_orphans.py, with the `.st` ones.
"""
import os
import re

import pytest

from smcint.reach import where
from smcint.sync import exportonly, settingstext, taskruns
from smcint.sync.compare import compare
from smcint.sync.export import export
from smcint.sync.plan import plan
from tests import built, serialised
from tests.built import entity, program_root, unit
from tests.projects import DEMO, every_fixture, open_project
from tests.test_import_direct import Closed

DEMO_FILES = ["Configurations/Axes/EncoderAxis.txt",
              "Configurations/Axes/X.txt", "Configurations/Axes/Y.txt",
              "Configurations/Controller Setup/Memory Settings.txt",
              "Configurations/Controller Setup/Option Board Settings.txt",
              "Configurations/EtherCAT/E003.txt",
              "Configurations/EtherCAT/E004.txt",
              "Configurations/Libraries.txt", "Configurations/Tasks.txt",
              "POUs/Programs/Program0.ladder.txt"]
FEEDER = "POUs/Function Blocks/Feeder.ladder.txt"
SETTINGS = ("Configurations/Axes/", "Configurations/Axes Groups/",
            "Configurations/EtherCAT/", "Configurations/Controller Setup/",
            "Configurations/CPU Rack/")

A_MOMENT = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d")
A_DRIVE = re.compile(r"\b[A-Za-z]:[\\/]")

PARAMETER = ("<%s><CurrentValue>%s</CurrentValue><IsEnabled>true</IsEnabled>"
             "<DefaultValue>0</DefaultValue><Options /></%s>")
AXIS = ("<data><NexAxisScaling>" + PARAMETER % ("Pulses", "10000", "Pulses")
        + PARAMETER % ("Travel", "0.5", "Travel") + "</NexAxisScaling></data>")


def files_under(folder, ending=""):
    """Every file of a text tree by its path, but for the sync cache."""
    found = {}
    for directory, _dirs, names in os.walk(folder):
        for name in names:
            path = os.path.relpath(os.path.join(directory, name),
                                   folder).replace(os.sep, "/")
            if path.endswith(ending) and path != "sync_cache.json":
                with open(os.path.join(directory, name), "rb") as handle:
                    found[path] = handle.read()
    return found


def for_reading(folder):
    return {path: data.decode("utf-8")
            for path, data in files_under(folder, ".txt").items()}


def write(folder, path, text):
    target = os.path.join(folder, *path.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(text.encode("utf-8"))


def ladder_unit(name, body='{"CLs":[{"__type":"LD","Var":"Go"}],"VLs":[]}',
                kind="FunctionBlock", **attributes):
    return unit(kind, name, ["D=BOOL\tN=Go\tG=VAR"], body_subtype="Ladder",
                body=body, **attributes)


def controller(*units, extra=()):
    return entity("Device", "NJ501", "Controller", children=[
        *program_root("Device", "C", [unit("Program", "Main"), *units])
        ["children"], *extra])


def exported(tmp_path, *units, extra=()):
    return export(built.project(controller(*units, extra=extra)),
                  str(tmp_path))


@every_fixture
def test_two_exports_of_one_project_are_the_same_bytes(path, tmp_path):
    export(open_project(path), str(tmp_path / "one"))
    export(open_project(path), str(tmp_path / "two"))

    assert files_under(tmp_path / "one") == files_under(tmp_path / "two")
    assert for_reading(tmp_path / "one")


@every_fixture
def test_a_second_export_writes_none_of_them_again(path, tmp_path):
    first = export(open_project(path), str(tmp_path))

    again = export(open_project(path), str(tmp_path))

    assert first.data["export_only_written"] == first.data["export_only"] > 0
    assert again.data["export_only"] == first.data["export_only"]
    assert again.data["export_only_written"] == 0


@every_fixture
def test_they_hold_nothing_of_the_clock_the_machine_or_the_author(
        path, tmp_path):
    """The index and the library settings carry dates, who made what and
    where a file lay on that machine. None of it is in a file for reading,
    and each is written as a `.st` file is: UTF-8, CRLF, no mark in front."""
    project = open_project(path)
    authors = {node.attributes["author"] for node in project.top.walk()
               if node.attributes.get("author")}
    export(project, str(tmp_path))

    for path_, text in for_reading(tmp_path).items():
        header = settingstext.READ_BACK if path_.startswith(SETTINGS) \
            else taskruns.HEADER if path_ == taskruns.TASKS \
            else exportonly.LADDER_HEADER \
            if path_.endswith(exportonly.LADDER_EXTENSION) \
            else exportonly.HEADER
        assert text.startswith(header + "\r\n"), path_
        assert "\n" not in text.replace("\r\n", ""), path_
        assert text.endswith("\r\n") and not text.startswith("\ufeff"), path_
        assert not A_MOMENT.search(text), path_
        assert not A_DRIVE.search(text), path_
        assert not any(author in text for author in authors), path_
    assert authors


@every_fixture
def test_every_ladder_unit_has_a_file_and_nothing_is_a_placeholder(
        path, tmp_path):
    outcome = export(open_project(path), str(tmp_path))

    ladders = [row["unit"] for row in outcome.data["not_synced"]]
    assert ladders
    assert sorted(path_ for path_ in for_reading(tmp_path)
                  if path_.endswith(".ladder.txt")) == sorted(
        "POUs/Programs/%s.ladder.txt" % name for name in ladders)
    assert outcome.data["placeholders"] == []
    assert not any(line.lstrip().startswith("? ")
                   for text in for_reading(tmp_path).values()
                   for line in text.splitlines())


def test_the_demo_gets_a_file_for_each_thing_it_holds(tmp_path):
    outcome = export(open_project(DEMO), str(tmp_path))

    assert sorted(for_reading(tmp_path)) == DEMO_FILES
    assert outcome.data["export_only"] == len(DEMO_FILES)
    assert outcome.data["files"] == 5


def test_a_ladder_file_opens_as_a_unit_file_does_and_then_has_its_rungs(
        tmp_path):
    exported(tmp_path, ladder_unit("Feeder", namespace="Line\\Infeed"))

    assert for_reading(tmp_path)[FEEDER] == "\r\n".join([
        exportonly.LADDER_HEADER, "//% smcint.namespace=Line\\Infeed",
        "FUNCTION_BLOCK Feeder", "VAR", "    Go : BOOL;", "END_VAR",
        "// === RUNGS ===", "", "SECTION b", "", "RUNG 0", "    | | Go", ""])


def test_a_ladder_function_goes_with_the_functions_and_names_its_type(
        tmp_path):
    exported(tmp_path, unit(
        "Function", "Half", ["D=REAL\tN=Half\tG=RETURN",
                             "D=BOOL\tN=EN\tG=VAR_INPUT"],
        body_subtype="Ladder", body="{}"))

    text = for_reading(tmp_path)["POUs/Functions/Half.ladder.txt"]
    assert text.splitlines()[1:5] == ["FUNCTION Half : REAL", "VAR_INPUT",
                                      "    EN : BOOL;", "END_VAR"]


def test_a_project_with_no_settings_gets_no_settings_file(tmp_path):
    outcome = exported(tmp_path)

    assert for_reading(tmp_path) == {}
    assert outcome.data["export_only"] == 0
    assert not os.path.exists(tmp_path / "Configurations")


def test_an_axis_file_is_its_parameters_by_group_as_the_project_has_them(
        tmp_path):
    exported(tmp_path, extra=[entity("AxisSettingEntity", "", "Lift",
                                     payload=AXIS)])

    assert for_reading(tmp_path)["Configurations/Axes/Lift.txt"] \
        == "\r\n".join([settingstext.READ_BACK, "AXIS Lift",
                        "    NexAxisScaling",
                        "        Pulses = 10000", "        Travel = 0.5", ""])


def tampered(sync_dir):
    """Do to the files for reading everything a person or git might."""
    os.remove(os.path.join(sync_dir, "Configurations", "Tasks.txt"))
    os.remove(os.path.join(sync_dir, "POUs", "Programs",
                           "Program0.ladder.txt"))
    write(sync_dir, "POUs/Programs/Ghost.ladder.txt", "PROGRAM Ghost\r\n")
    write(sync_dir, "POUs/Programs/PRG_Demo.ladder.txt", "RUNG 0\r\n")
    write(sync_dir, "Notes.txt", "anything")


def test_compare_does_not_look_at_them(tmp_path):
    project = open_project(DEMO)
    export(project, str(tmp_path))
    before = compare(project, str(tmp_path))

    tampered(str(tmp_path))
    after = compare(project, str(tmp_path))

    assert after.ok
    assert after.data == before.data
    assert after.data["changes"] == []


def test_an_import_through_the_ide_plans_nothing_for_them(tmp_path):
    """Not a deletion for one that is gone, and not a refusal for one in a
    folder of the text tree: neither is a file the import reads."""
    project = open_project(DEMO)
    export(project, str(tmp_path))
    tampered(str(tmp_path))

    made = plan(project, str(tmp_path))

    assert made.outcome.ok, made.outcome.error
    assert (made.outcome.data["send"], made.outcome.data["delete"],
            made.outcome.data["refused"]) == ([], [], [])
    assert made.xml is None


@pytest.mark.parametrize("kind", [where.FILE, where.STORE])
def test_an_import_with_no_ide_writes_nothing_for_them(tmp_path, kind):
    demo = Closed(tmp_path, kind)
    before = demo.entries()
    tampered(demo.text)

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert (outcome.data["sent"], outcome.data["deleted"]) == ([], [])
    assert demo.entries() == before


def test_an_import_still_reads_the_unit_files_beside_them(tmp_path):
    """The files for reading do not hide an edit to a file that is read."""
    project = open_project(DEMO)
    export(project, str(tmp_path))
    tampered(str(tmp_path))
    with open(tmp_path / "POUs" / "Programs" / "PRG_Demo.st", "ab") as handle:
        handle.write(b"\r\n// edited")

    made = plan(project, str(tmp_path))

    assert [row["unit"] for row in made.outcome.data["send"]] == ["PRG_Demo"]
    assert made.outcome.data["refused"] == []


def test_an_element_smcint_does_not_know_is_a_line_and_a_row(tmp_path):
    outcome = exported(tmp_path, ladder_unit(
        "Feeder", '{"CLs":[{"__type":"LD","Var":"Go"},'
        '{"__type":"QX","X":1,"Var":"odd"}],"VLs":[]}'))

    assert outcome.ok
    assert "    [?] QX\r\n" in for_reading(tmp_path)[FEEDER]
    assert outcome.data["placeholders"] == [
        {"path": FEEDER, "problem": "section b, rung 0: an element of type "
         "QX is not understood"},
        {"path": FEEDER, "problem": 'section b, rung 0: Var="odd" of [?] QX '
         "is not understood"}]
    assert [message["level"] for message in outcome.messages] \
        == ["warning", "warning"]
    assert outcome.messages[0]["text"].startswith(FEEDER + ": section b")


def test_a_protected_inline_box_is_named_and_its_rung_is_written(tmp_path):
    outcome = exported(tmp_path, entity(
        "FunctionBlock", "Ladder", "Feeder", children=[
            entity("Variables", "Ladder", "v", payload=built.table()),
            entity("PouBody", "Ladder", "b", payload=(
                '{"CLs":[{"__type":"LD","Var":"Go"},{"__type":"IST","X":1,'
                '"EID":"box-1","TXT":"Secret := 42;"}],"VLs":[]}'), children=[
                    entity("Inline", "StructuredText", "box-1",
                           payload=built.PROTECTED)])]))

    text = for_reading(tmp_path)[FEEDER]
    assert outcome.ok
    assert text.endswith("RUNG 0\r\n    | | Go\r\n    [ST]\r\n"
                         "        ? its text is protected\r\n")
    assert "Secret" not in text
    assert outcome.data["placeholders"] == [{
        "path": FEEDER,
        "problem": "section b, rung 0: [ST]: its text is protected"}]


def test_a_body_that_cannot_be_read_leaves_the_rest_of_the_file(tmp_path):
    outcome = exported(tmp_path, entity(
        "Program", "MultipartLadder", "Line", children=[
            entity("Variables", "Ladder", "v", payload=built.table()),
            entity("PouBody", "Ladder", "Good", payload='{"CLs":[],"VLs":[]}'),
            entity("PouBody", "Ladder", "Bad", payload="{ not json"),
            entity("PouBody", "Ladder", "Old", payload="<LadderDiagram>")]))

    text = for_reading(tmp_path)["POUs/Programs/Line.ladder.txt"]
    assert outcome.ok
    assert "SECTION Good\r\n\r\nRUNG 0\r\n" in text
    assert "SECTION Bad\r\n? it is not read: the ladder body is not" in text
    assert [row["problem"][:27] for row in outcome.data["placeholders"]] \
        == ["section Bad, it is not read", "section Old, it is not read"]


def test_variables_that_cannot_be_read_leave_the_rungs(tmp_path):
    outcome = exported(tmp_path, entity(
        "FunctionBlock", "Ladder", "Feeder", children=[
            entity("PouBody", "Ladder", "b",
                   payload='{"CLs":[{"__type":"LD","Var":"Go"}],"VLs":[]}')]))

    text = for_reading(tmp_path)[FEEDER]
    assert outcome.ok
    assert text.splitlines()[1:3] == [
        "FUNCTION_BLOCK Feeder",
        "? its variables are not read: it has 0 variable tables, not one"]
    assert "    | | Go\r\n" in text
    assert len(outcome.data["placeholders"]) == 1


def test_one_axis_that_cannot_be_read_does_not_stop_the_export(tmp_path):
    odd = AXIS.replace("<CurrentValue>0.5</CurrentValue>", "")
    outcome = exported(tmp_path, extra=[
        entity("AxisSettingEntity", "", "Good", payload=AXIS),
        entity("AxisSettingEntity", "", "Torn", payload="<data><Open>"),
        entity("AxisSettingEntity", "", "Odd", payload=odd)])

    files = for_reading(tmp_path)
    assert outcome.ok
    assert outcome.data["files"] == 1
    assert "        Travel = 0.5\r\n" in files["Configurations/Axes/Good.txt"]
    assert files["Configurations/Axes/Torn.txt"].splitlines()[1:] == [
        "AXIS Torn", files["Configurations/Axes/Torn.txt"].splitlines()[2]]
    assert files["Configurations/Axes/Torn.txt"].splitlines()[2].startswith(
        "    ? it is not read: the payload is not XML")
    assert files["Configurations/Axes/Odd.txt"].splitlines()[3:] == [
        "        Pulses = 10000",
        "        ? Travel: it holds no CurrentValue to read"]
    assert [(row["path"], row["problem"][:22])
            for row in outcome.data["placeholders"]] == [
        ("Configurations/Axes/Torn.txt", "it is not read: the pa"),
        ("Configurations/Axes/Odd.txt", "Travel: it holds no Cu")]


def test_an_ethercat_configuration_that_cannot_be_read_is_named(tmp_path):
    outcome = exported(tmp_path, extra=[entity(
        "NexEcatConfiguration", "EcatConfigurationSubstance", "EtherCAT",
        entries={"dat": serialised.stream(1, b"\x63")})])

    assert outcome.ok
    assert for_reading(tmp_path) == {}
    assert outcome.data["placeholders"] == [{
        "path": "Configurations/EtherCAT",
        "problem": "the EtherCAT configuration is not read, and no slave "
        "has a file: the payload holds a record of type 99 at byte 44, "
        "which is not one a serialised object has"}]


def test_two_things_that_would_be_one_file_are_named_and_not_written(
        tmp_path):
    outcome = exported(tmp_path, ladder_unit("Feeder", namespace="A"),
                       ladder_unit("FEEDER", namespace="B"))

    assert outcome.ok
    assert for_reading(tmp_path) == {}
    assert outcome.data["placeholders"] == [{
        "path": FEEDER, "problem": "2 things of the project would be this "
        "one file, and it was not written"}]


def test_a_thing_whose_name_cannot_be_a_file_name_is_named(tmp_path):
    outcome = exported(tmp_path, ladder_unit("a/b"), extra=[
        entity("AxisSettingEntity", "", "X:1", payload=AXIS)])

    assert outcome.ok
    assert for_reading(tmp_path) == {}
    assert outcome.data["placeholders"] == [
        {"path": "POUs/Function Blocks", "problem": "'a/b' cannot be a file "
         "name, and it has no file"},
        {"path": "Configurations/Axes", "problem": "'X:1' cannot be a file "
         "name, and it has no file"}]
