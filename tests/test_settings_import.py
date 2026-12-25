"""A slave, an axis and an axes group read back: what compare says of them,
what an import writes, and what it refuses (SPEC 4.4, 6.1, D3, D9).

The demo has two slaves and three axes and no axes group, so an axes group
is built here from the format. Its slaves are R88D-1S drives, which have a
drive's entities under the EtherCAT node, so their station address is not
changed here. What the IDE makes of what is written is not measured
(SPEC 9.2 B18).
"""
import hashlib
import os
import re
import shutil

import xml.etree.ElementTree as ET

import pytest

from smcint.project import nrbfrecords
from smcint.project.index import Project
from smcint.reach import where
from smcint.sync import direct, settingstext
from smcint.sync.compare import compare
from smcint.sync.export import export
from tests import built
from tests.built import entity, program_root
from tests.test_export_compare import edit, locate
from tests.test_export_only import files_under
from tests.test_import_direct import Closed
from tests.test_import_open import Open

SLAVE = "Configurations/EtherCAT/E003.txt"
OTHER_SLAVE = "Configurations/EtherCAT/E004.txt"
AXIS = "Configurations/Axes/X.txt"


def changed(old, new):
    def change(text):
        assert text.count(old) == 1, old
        return text.replace(old, new)
    return change


def address(text):
    return changed("    StationAddress = 1\r\n",
                   "    StationAddress = 7\r\n")(text)


def disabled(text):
    return changed("    IsEnabled = True\r\n",
                   "    IsEnabled = False\r\n")(text)


def numerator(text):
    return changed("NexAxisUnitsNumerator = 8388608\r\n",
                   "NexAxisUnitsNumerator = 10000\r\n")(text)


@pytest.fixture(params=[where.FILE, where.STORE])
def demo(request, tmp_path):
    return Closed(tmp_path, request.param)


def configuration(entries):
    """The demo's EtherCAT configuration among a project's entries."""
    (name,) = [name for name in entries
               if name.endswith(".dat") and _is_configuration(entries[name])]
    return entries[name]


def _is_configuration(data):
    tokens, _rest = nrbfrecords.read(data)
    return any(token.kind in nrbfrecords.CLASS_RECORDS
               and len(token.fields) > 1 and isinstance(token.fields[1], str)
               and token.fields[1].endswith("EcatConfigurationModel")
               for token in tokens)


def _said(token):
    return token.kind, token.fields, token.owner, token.key


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def test_compare_names_each_value_a_file_changes_with_both_values(demo):
    edit(demo.text, SLAVE, address)
    edit(demo.text, AXIS, numerator)

    outcome = compare(demo.place.project(), demo.text)

    assert outcome.ok
    assert outcome.data["differs"] == 2
    assert [(row["unit"], row["differing"], "parts" in row)
            for row in outcome.data["changes"]]         == [("X", 1, False), ("E003", 1, False)]
    assert outcome.data["parameters"] == [
        {"path": AXIS, "parameter": "NexAxisScaling/NexAxisUnitsNumerator",
         "project": "8388608", "text": "10000"},
        {"path": SLAVE, "parameter": "StationAddress", "project": "1",
         "text": "7"}]


def test_an_import_writes_the_values_and_an_export_reads_them_back(
        demo, tmp_path):
    edit(demo.text, SLAVE, disabled)
    edit(demo.text, AXIS, numerator)

    outcome = demo.run()
    export(demo.place.project(), str(tmp_path / "again"))

    assert outcome.ok, outcome.error
    assert sorted(row["unit"] for row in outcome.data["sent"]) \
        == ["E003", "X"]
    assert files_under(tmp_path / "again") == files_under(demo.text)
    assert any("not yet been seen" in message["text"]
               for message in outcome.messages)


def test_a_file_of_two_lines_changes_the_one_value_and_nothing_else(demo):
    before = demo.entries()
    with open(locate(demo.text, SLAVE), "w", encoding="utf-8",
              newline="\r\n") as handle:
        handle.write("SLAVE E003\n"
                     "    IsEnabled = False\n")

    said = compare(demo.place.project(), demo.text)
    outcome = demo.run()

    assert [row["parameter"] for row in said.data["parameters"]] \
        == ["IsEnabled"]
    assert outcome.ok, outcome.error
    was, now = configuration(before), configuration(demo.entries())
    old, rest = nrbfrecords.read(was)
    new, _rest = nrbfrecords.read(now)
    assert [(one.key, one.fields[1], other.fields[1])
            for one, other in zip(old, new) if _said(one) != _said(other)] \
        == [("IsEnabled", True, False)]
    assert len(old) == len(new)
    # The device descriptions after the records are written too, and no
    # reader looks at them, so the bytes themselves are what says they
    # stayed.
    assert rest
    assert len(now) == len(was)
    assert [(one, other) for one, other in zip(was, now) if one != other] \
        == [(True, False)]


def test_a_folder_of_files_an_older_export_wrote_is_as_if_it_were_not_there(
        demo):
    edit(demo.text, SLAVE, address)
    for path in (SLAVE, OTHER_SLAVE):
        edit(demo.text, path, changed(settingstext.READ_BACK,
                                      settingstext.FOR_READING))
    before = demo.entries()

    said = compare(demo.place.project(), demo.text)
    outcome = demo.run()

    assert said.ok and said.data["changes"] == []
    assert any("export again" in message["text"]
               for message in said.messages)
    assert outcome.ok, outcome.error
    assert demo.entries() == before


def test_a_sync_folder_from_before_settings_were_read_leaves_the_slaves(demo):
    shutil.rmtree(locate(demo.text, "Configurations"))
    demo.edit_body()
    before = configuration(demo.entries())

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert configuration(demo.entries()) == before


def test_a_file_gone_from_a_folder_that_counts_is_refused_not_deleted(demo):
    os.remove(locate(demo.text, OTHER_SLAVE))
    before = demo.entries()

    outcome = demo.run()

    assert not outcome.ok
    assert "E004: its file is gone" in outcome.error
    assert demo.entries() == before


@pytest.mark.parametrize("path, change, said", [
    (SLAVE, changed("    CycleUnitId = Primary\r\n",
                    "    CycleUnitId = Other\r\n"),
     "CycleUnitId holds a string other members hold too"),
    (SLAVE, changed("    PdoMapping1600/Pdo0 = 6040:00\r\n",
                    "    PdoMapping1600/Pdo0 = 6041:00\r\n"),
     "PdoMapping1600/Pdo0 is an entry of a PDO mapping"),
    (SLAVE, changed(":R88D-1SN01L-ECT\r\n", ":R88D-1SN02L-ECT\r\n"),
     "the Profile is the slave's model"),
    (SLAVE, changed("    SdoSettings/3001:01 = 250\r\n",
                    "    SdoSettings/3001:01 = 300\r\n"),
     "SdoSettings/3001:01 changes how the drive acts"),
    (SLAVE, changed("    PdoMapping1600/IsEnabled = False\r\n",
                    "    PdoMapping1600/IsEnabled = True\r\n"),
     "PdoMapping1600/IsEnabled changes how the drive acts"),
    (SLAVE, changed("    SerialNo = 0\r\n", "    SerialNo = 1\r\n"),
     "does not yet change SerialNo of a slave"),
    (SLAVE, changed("    StationAddress = 1\r\n",
                    "    StationAddress = 01\r\n"),
     "'01' is not one as the project writes it"),
    (SLAVE, changed("    IsEnabled = True\r\n", "    IsEnabled = yes\r\n"),
     "'yes' is not one as the project writes it"),
    (SLAVE, changed("SLAVE E003\r\n", "SLAVE E009\r\n"),
     "does not yet rename one"),
    (SLAVE, address, "the slave has a drive's entities under the EtherCAT "
     "node"),
    (SLAVE, changed("SLAVE E003\r\n", "SLAVE E003\r\n    Guid = "
                    "2d945414-9733-45c2-a81b-22c33c89f077\r\n"),
     "Guid is an id the project keeps and the text leaves out"),
    (SLAVE, changed("    StationAddress = 1\r\n",
                    "    StationAddress = 0\r\n"),
     "a slave's StationAddress is 1 to 512, and not 0"),
    (AXIS, changed("NexAxisUnitsDenominator = ",
                   "NexAxisUnitsDenominator = O"),
     "NexAxisScaling/NexAxisUnitsDenominator is a number, and not 'O"),
    (AXIS, lambda text: re.sub(r"(NexAxisReducerUse = )\w+", r"\1Banana",
                               text),
     "NexAxisReducerUse is one of "),
    (AXIS, changed("NexAxisAxisNumber = 0\r\n", "NexAxisAxisNumber = 5\r\n"),
     "general settings of an axis"),
    (AXIS, changed("AXIS X\r\n", "AXIS X\r\n    TrackingId = "
                   "4ad1940e-0000-0000-0000-000000000000\r\n"),
     "the tracking id is an id the project keeps"),
    (AXIS, changed("NexAxisOutputDevice1 = E003\r\n",
                   "NexAxisOutputDevice1 = E004\r\n"),
     "general settings of an axis"),
])
def test_what_an_import_does_not_change_is_refused_and_nothing_is_written(
        demo, path, change, said):
    edit(demo.text, path, change)
    edit(demo.text, AXIS, numerator)
    before = demo.entries()
    file_before = digest(demo.path) if os.path.isfile(demo.path) else None

    outcome = demo.run()

    assert not outcome.ok
    assert said in outcome.error
    assert demo.entries() == before
    if file_before:
        assert digest(demo.path) == file_before


def test_the_text_an_export_wrote_changes_nothing_of_the_settings(demo):
    """Its files hold lines with no value, a group's heading each, and
    every one of them is a line the project has so."""
    before = demo.entries()
    axis = files_under(demo.text)[AXIS].decode("utf-8")

    said = compare(demo.place.project(), demo.text)
    outcome = demo.run()

    assert "    NexAxisScaling\r\n" in axis
    assert said.ok
    assert [said.data[state] for state in ("differs", "only_on_disk",
                                           "only_in_project")] == [0, 0, 0]
    assert said.data["changes"] == [] and said.data["parameters"] == []
    assert outcome.ok, outcome.error
    assert demo.entries() == before


@pytest.mark.parametrize("path, change, named, held", [
    (SLAVE, changed("    IsEnabled = True\r\n", "    IsEnabled=False\r\n"),
     "IsEnabled=False", None),
    (SLAVE, changed("    IsEnabled = True\r\n", "    IsEnabled =False\r\n"),
     "IsEnabled =False", None),
    (AXIS, changed("NexAxisUnitsNumerator = 8388608\r\n",
                   "NexAxisUnitsNumerator: 10000\r\n"),
     "NexAxisScaling/NexAxisUnitsNumerator: 10000", None),
    (SLAVE, changed("SLAVE E003\r\n", "SLAVE E003\r\n    NoSuchMember\r\n"),
     "NoSuchMember", None),
    (SLAVE, changed("    IsEnabled = True\r\n", "    IsEnabled\r\n"),
     "IsEnabled", "True"),
])
def test_a_line_with_no_value_that_the_project_has_not_so_is_named(
        demo, path, change, named, held):
    """Most often a value written another way than `name = value`, which
    would otherwise be left as the project has it and called the same."""
    edit(demo.text, path, change)
    before = demo.entries()

    said = compare(demo.place.project(), demo.text)
    outcome = demo.run()

    assert said.data["differs"] == 1
    assert said.data["parameters"] == [
        {"path": path, "parameter": named, "project": held, "text": None}]
    assert not outcome.ok
    assert "the file's line %s gives no value" % named in outcome.error
    assert demo.entries() == before


def test_an_import_into_an_open_ide_refuses_a_changed_setting(tmp_path):
    demo = Open(tmp_path)
    edit(demo.text, AXIS, numerator)

    outcome = demo.run()

    assert not outcome.ok
    assert "X: smcint does not yet change an axis while Sysmac Studio has " \
        "the project open: save the project, close it" in outcome.error
    assert "import_xml" not in demo.ide.operations


# An axes group of two axes, built from the format as the six of the
# samples have it (SPEC 9.1 F63).
PARAMETER = ("<%s><CurrentValue>%s</CurrentValue><IsEnabled>true</IsEnabled>"
             "<DefaultValue>0</DefaultValue><Options /></%s>")


def axis_payload(number):
    return ("<data><NexAxisGeneralSetting>"
            + PARAMETER % ("NexAxisAxisNumber", number, "NexAxisAxisNumber")
            + "</NexAxisGeneralSetting><NexAxisScaling>"
            + PARAMETER % ("Pulses", "10000", "Pulses")
            + "</NexAxisScaling></data>")


def group_payload(x, y, number="0"):
    general = "".join(PARAMETER % (name, value, name) for name, value in [
        ("NexAxisGroupGroupNumber", number),
        ("NexAxisGroupGroupType", "NexAxisGroup2Axes"),
        ("NexAxisGroupGroupTypeNexAxisGroupAxisX", x),
        ("NexAxisGroupGroupTypeNexAxisGroupAxisY", y),
        ("NexAxisGroupGroupTypeNexAxisGroupAxisZ", "")])
    return ("<data><NexAxisGroupGeneralSetting>" + general
            + "</NexAxisGroupGeneralSetting><NexAxisGroupDriveSetting>"
            + PARAMETER % ("NexAxisGroupMaxVelocity", "2000",
                           "NexAxisGroupMaxVelocity")
            + "</NexAxisGroupDriveSetting></data>")


def axes_project():
    return laid_out(built.project(
        program_root("Controller", "new_Controller_0", units=[built.unit(
            "Program", "Main", text="")]),
        entity("MotionSettingEntity", "", "m", children=[
            entity("AxesRootEntity", "", "a", children=[
                entity("AxisSettingEntity", "", "A", trackingId="t-a",
                       DN="A (0,MC1)", payload=axis_payload("0")),
                entity("AxisSettingEntity", "", "B", trackingId="t-b",
                       DN="B (1,MC1)", payload=axis_payload("1"))]),
            entity("AxesGroupsRootEntity", "", "g", children=[
                entity("AxesGroupSettingEntity", "", "XY", trackingId="t-g",
                       DN="XY (0,MC1)", payload=group_payload("t-a", "t-b"),
                       children=[
                           entity("AxisSettingLinkEntity", "", "A",
                                  trackingId="l-a", DN="軸A0: A (0,MC1)"),
                           entity("AxisSettingLinkEntity", "", "B",
                                  trackingId="l-b",
                                  DN="軸A1: B (1,MC1)")])])])))


GROUP = "Configurations/Axes Groups/XY.txt"


def written(project, changes):
    """The project with the entries an import wrote."""
    entries = {name: project.container.read(name)
               for name in project.container.names()}
    entries.update(changes)
    return in_memory(project, {name: data for name, data in entries.items()
                               if data is not None})


def in_memory(project, entries):
    """A project of these entries, under the solution id of `project`."""
    container = built.MemoryContainer(entries)
    container.solution_id = project.container.solution_id
    return Project(container)


def test_an_axes_group_s_axes_swapped_are_named_and_labelled_after_them(
        tmp_path):
    project = axes_project()
    export(project, str(tmp_path / "text"))
    edit(str(tmp_path / "text"), GROUP, lambda text: text
         .replace("AxisX = A\r\n", "AxisX = ?\r\n")
         .replace("AxisY = B\r\n", "AxisY = A\r\n")
         .replace("AxisX = ?\r\n", "AxisX = B\r\n"))

    made = direct.plan(project, str(tmp_path / "text"), new_id=lambda: "id")
    after = written(project, made.changes)
    export(after, str(tmp_path / "again"))

    assert made.outcome.ok, made.outcome.error
    assert files_under(tmp_path / "again", ".txt") \
        == files_under(tmp_path / "text", ".txt")
    links = [(node.name, node.attributes["DN"], node.attributes["trackingId"])
             for node in after.top.walk()
             if node.type == "AxisSettingLinkEntity"]
    assert links == [("B", "軸A0: B (1,MC1)", "l-a"),
                     ("A", "軸A1: A (0,MC1)", "l-b")]


@pytest.mark.parametrize("change, said", [
    (("GroupNumber = 0", "GroupNumber = 1"),
     "NexAxisGroupGeneralSetting/NexAxisGroupGroupNumber of an axes group"),
    (("AxisY = B", "AxisY = A"), "one axis twice"),
    (("AxisZ =", "AxisZ = B"), "add an axis to an axes group"),
    (("AxisY = B", "AxisY = Z"), "no axis of the project with a file is "
     "named Z"),
    (("AxisY = B", "AxisY = t-b"), "no axis of the project with a file is "
     "named t-b"),
])
def test_what_an_axes_group_does_not_change_here_is_refused(
        tmp_path, change, said):
    project = axes_project()
    export(project, str(tmp_path))
    edit(str(tmp_path), GROUP, changed(*change))

    made = direct.plan(project, str(tmp_path))

    assert not made.outcome.ok
    assert said in made.outcome.error
    assert made.changes == {}


def test_an_axes_group_s_other_parameters_are_written(tmp_path):
    project = axes_project()
    export(project, str(tmp_path / "text"))
    edit(str(tmp_path / "text"), GROUP, changed(
        "NexAxisGroupMaxVelocity = 2000", "NexAxisGroupMaxVelocity = 1500"))

    made = direct.plan(project, str(tmp_path / "text"), new_id=lambda: "id")
    export(written(project, made.changes), str(tmp_path / "again"))

    assert made.outcome.ok, made.outcome.error
    assert files_under(tmp_path / "again", ".txt") \
        == files_under(tmp_path / "text", ".txt")


def test_the_configuration_compare_id_gets_a_new_value(tmp_path):
    compare_id = entity(
        "SourceCompareId", "Configuration", "c",
        payload=chr(0xFEFF) + "<?xml version=\"1.0\" encoding=\"utf-8\"?>"
        "\r\n<data>\r\n  <ConfigurationSourceCompareId>old"
        "</ConfigurationSourceCompareId>\r\n</data>")
    project = _with(compare_id)
    export(project, str(tmp_path))
    edit(str(tmp_path), "Configurations/Axes/A.txt",
         changed("Pulses = 10000", "Pulses = 20000"))

    made = direct.plan(project, str(tmp_path), new_id=lambda: "new")

    assert made.outcome.ok, made.outcome.error
    (entry,) = [name for name, data in made.changes.items()
                if data and b"ConfigurationSourceCompareId" in data]
    assert made.changes[entry] == (
        b"\xef\xbb\xbf<?xml version=\"1.0\" encoding=\"utf-8\"?>\r\n<data>"
        b"\r\n  <ConfigurationSourceCompareId>new"
        b"</ConfigurationSourceCompareId>\r\n</data>")


def _with(extra):
    return laid_out(built.project(
        program_root("Controller", "new_Controller_0", units=[built.unit(
            "Program", "Main", text="")]),
        entity("AxisSettingEntity", "", "A", trackingId="t-a",
               payload=axis_payload("0")),
        extra))


def laid_out(project):
    """The project with its index an entity a line, as the IDE writes it
    and as an edit of the index takes it (smcint/project/indexedit.py)."""
    entries = {name: project.container.read(name)
               for name in project.container.names()}
    name = built.SOLUTION + ".oem"
    root = ET.fromstring(entries[name])
    ET.indent(root, "  ")
    entries[name] = ET.tostring(root, encoding="unicode").replace(
        "\n", "\r\n").encode("utf-8")
    return built.Project(built.MemoryContainer(entries))


def test_the_text_names_a_slave_and_an_axis_by_name_and_holds_no_id(
        tmp_path):
    export(axes_project(), str(tmp_path / "group"))
    demo = Closed(tmp_path, where.FILE)

    group = files_under(tmp_path / "group")[GROUP].decode("utf-8")
    axis = files_under(demo.text)[AXIS].decode("utf-8")
    slave = files_under(demo.text)[SLAVE].decode("utf-8")

    assert "AxisX = A\r\n" in group and "AxisY = B\r\n" in group
    assert "NexAxisOutputDevice1 = E003\r\n" in axis
    assert "PDO0MappedDevice = E003\r\n" in axis
    assert "TrackingId" not in axis + group
    assert "Guid" not in slave
    assert "2d945414" not in axis + slave


def test_an_id_that_names_no_axis_with_a_file_is_a_line_under_a_question(
        tmp_path):
    project = laid_out(built.project(
        program_root("Controller", "new_Controller_0", units=[built.unit(
            "Program", "Main", text="")]),
        entity("AxisSettingEntity", "", "A", trackingId="t-a",
               payload=axis_payload("0")),
        entity("AxesGroupSettingEntity", "", "XY", trackingId="t-g",
               payload=group_payload("t-a", "t-gone"))))

    outcome = export(project, str(tmp_path))

    group = files_under(tmp_path)[GROUP].decode("utf-8")
    assert "AxisX = A\r\n" in group
    assert "    ? NexAxisGroupGroupTypeNexAxisGroupAxisY: it names t-gone, " \
        "which is no one axis of the project with a file\r\n" in group
    assert any("t-gone" in row["problem"]
               for row in outcome.data["placeholders"])


def _drive_of_another(project):
    """The demo with E003's drive entities saying they are another's."""
    entries = {name: project.container.read(name)
               for name in project.container.names()}
    (servo,) = [node for node in project.top.walk()
                if node.type == "Servo" and b"2d945414" in project.payload(
                    node)]
    name = "%s.xml" % servo.id
    entries[name] = entries[name].replace(b"2d945414", b"00000000")
    return in_memory(project, entries)


def test_a_slave_with_no_drive_of_its_own_has_its_address_written(demo):
    project = _drive_of_another(demo.place.project())
    edit(demo.text, SLAVE, address)

    made = direct.plan(project, demo.text, new_id=lambda: "id")
    export(written(project, made.changes), demo.text + "-again")

    assert made.outcome.ok, made.outcome.error
    again = files_under(demo.text + "-again")[SLAVE]
    assert b"    StationAddress = 7\r\n" in again


def _drives_of_others(project):
    """The demo with no slave a drive's entities are known to be of."""
    entries = {name: project.container.read(name)
               for name in project.container.names()}
    for node in project.top.walk():
        if node.type == "Servo":
            name = "%s.xml" % node.id
            entries[name] = re.sub(rb"(<IODeviceID>)[0-9a-f]{8}",
                                   rb"\g<1>00000000", entries[name])
    return in_memory(project, entries)


def _address_to(new):
    return lambda text: re.sub(r"(    StationAddress = )\d+",
                               r"\g<1>%d" % new, text)


def test_a_station_address_another_slave_has_is_refused(demo):
    edit(demo.text, SLAVE, _address_to(2))

    made = direct.plan(_drives_of_others(demo.place.project()), demo.text)

    assert not made.outcome.ok and made.changes == {}
    assert "E003: the project would have 2 slaves at the station address 2" \
        in made.outcome.error
    assert made.outcome.data["send"] == []


def test_two_slaves_can_swap_their_station_addresses(demo):
    project = _drives_of_others(demo.place.project())
    edit(demo.text, SLAVE, _address_to(2))
    edit(demo.text, OTHER_SLAVE, _address_to(1))

    made = direct.plan(project, demo.text)

    assert made.outcome.ok, made.outcome.error
    assert not direct.plan(written(project, made.changes),
                           demo.text).changes


def _length_written_long(project):
    """The demo with the length of E003's name written in two bytes where
    one would do. The format allows it and it reads as the same name, but
    the name is written back with its length in one."""
    entries = {name: project.container.read(name)
               for name in project.container.names()}
    (name,) = [name for name in entries
               if name.endswith(".dat") and _is_configuration(entries[name])]
    assert entries[name].count(b"\x04E003") == 1
    entries[name] = entries[name].replace(b"\x04E003", b"\x84\x00E003")
    return in_memory(project, entries)


def test_a_configuration_not_written_back_as_it_was_is_not_changed(tmp_path):
    """Every byte of it is written from what was read, so what does not
    come back unchanged would be written otherwise along with the value."""
    demo = Closed(tmp_path, where.FILE)
    project = _length_written_long(demo.place.project())
    edit(demo.text, SLAVE, disabled)

    said = compare(project, demo.text)
    made = direct.plan(project, demo.text, new_id=lambda: "id")

    assert [row["parameter"] for row in said.data["parameters"]] \
        == ["IsEnabled"]
    assert not made.outcome.ok
    assert "E003: the EtherCAT configuration is not written back as the " \
        "bytes it is" in made.outcome.error
    assert made.changes == {}


def test_a_configuration_written_at_another_length_is_refused(
        tmp_path, monkeypatch):
    """A slave's values are as long written as they were, so another
    length is something else of the configuration lost or added: here its
    last record."""
    demo = Closed(tmp_path, where.FILE)
    edit(demo.text, SLAVE, disabled)
    edited = nrbfrecords.edited
    monkeypatch.setattr(nrbfrecords, "edited", lambda tokens, changes:
                        edited(tokens, changes)[:-1])

    made = direct.plan(demo.place.project(), demo.text, new_id=lambda: "id")

    assert not made.outcome.ok
    assert "E003: the EtherCAT configuration would be written" \
        in made.outcome.error
    assert made.changes == {}
