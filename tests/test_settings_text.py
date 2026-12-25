"""Tasks, libraries, an axis and an EtherCAT slave, read and written out for
reading (SPEC 4.4, 5.1).

Two rules run through all four. A name and a value are what the project
holds, neither renamed nor reformatted, because the reader is somebody about
to judge a setting by them. And what is left out is left out by decision,
said here test by test: who built a library and where, the id an EtherCAT
entry is filed under.
"""
import pytest

from smcint.project import ethercat, settings
from smcint.project.errors import CodecError
from smcint.project.settings import Node
from smcint.sync import settingsfiles, settingstext
from smcint.sync.export import export
from tests.projects import DEMO, open_project
from tests.serialised import NULL, enumeration, instance, numbers, octets, \
    stream, text

TASK = """<?xml version="1.0" encoding="utf-8"?>
<data>
  <GeneralSettingsData TaskExecutionCondition="2000" ExecutionPriority="4">
    <ExecutionConditionVariable VariableName="" Condition="" />
  </GeneralSettingsData>
  <Programs>
    <AssociatedProgramData ProgramName="Last" SequenceNumber="10" />
    <AssociatedProgramData ProgramName="First" SequenceNumber="1" />
    <AssociatedProgramData ProgramName="Second" SequenceNumber="2" />
  </Programs>
  <TaskInterfaceVariables version="1" />
</data>"""

LIBRARY = """<LibraryModel>
  <Name>%s</Name><NameSpace>Shop\\Lib</NameSpace><Version>%s</Version>
  <Revision>3</Revision><Author>somebody</Author><Company>A Shop</Company>
  <DateCreated>2022-10-17T09:09:51.4855867+08:00</DateCreated>
  <LibraryFilePath>C:\\Users\\somebody\\Lib.slr</LibraryFilePath>
  <PublicPartsNames><PublicName>FB_One</PublicName></PublicPartsNames>
</LibraryModel>"""
LIBRARIES = ("<data><data><ReferredLibrariesModel><ReferredLibraries>"
             "<ReferredLibrary><data>" + LIBRARY % ("Motion", "1.2.0")
             + "</data></ReferredLibrary><ReferredLibrary><data>"
             + LIBRARY % ("Vision", "0.9") + "</data></ReferredLibrary>"
             "</ReferredLibraries><BuildOption><data>"
             + LIBRARY % ("TheProjectItself", "1.0.0") + "</data>"
             "</BuildOption></ReferredLibrariesModel></data></data>")

ENTRY = "ad445610-f9dc-4715-9b9c-c233838a7801"


def lines(heading, nodes):
    out, _problems = settingstext.render(heading, nodes)
    return out


def names(nodes):
    return [node.name for node in nodes]


def slave(*members):
    return instance(3, "Net.EcatSlave, Made", list(members))


def configuration(*devices):
    members = [("Device%d" % number, device)
               for number, device in enumerate(devices)]
    return stream(1, instance(1, "Net.EcatConfigurationModel, Made",
                              [("Count", len(devices)), *members]))


def test_a_task_is_everything_its_payload_says_under_the_payloads_names():
    assert lines("TASK PrimaryTask", settings.task(TASK.encode())) == [
        "TASK PrimaryTask",
        "    GeneralSettingsData",
        "        TaskExecutionCondition = 2000",
        "        ExecutionPriority = 4",
        "        ExecutionConditionVariable",
        "            VariableName =",
        "            Condition =",
        "    Programs",
        "        AssociatedProgramData",
        "            ProgramName = First",
        "            SequenceNumber = 1",
        "        AssociatedProgramData",
        "            ProgramName = Second",
        "            SequenceNumber = 2",
        "        AssociatedProgramData",
        "            ProgramName = Last",
        "            SequenceNumber = 10",
        "    TaskInterfaceVariables",
        "        version = 1"]


def test_a_program_that_does_not_say_when_it_runs_is_listed_last():
    odd = TASK.replace(' SequenceNumber="1"', "")

    programs = settings.task(odd.encode())[1].children

    assert [node.children[0].value for node in programs] \
        == ["Second", "Last", "First"]


def test_the_demos_task_runs_its_ladder_program():
    project = open_project(DEMO)
    task = next(node for node in project.top.walk()
                if node.type == "NexTask")

    out = lines("TASK " + task.name,
                settings.task(project.payload(task)))

    assert out[0] == "TASK PrimaryTask"
    assert "            ProgramName = Program0" in out
    assert "        TaskExecutionCondition = 2000" in out


def test_the_referenced_libraries_are_named_with_their_version():
    found = settings.libraries(LIBRARIES.encode())

    assert names(found) == ["Motion", "Vision"]
    assert lines("LIBRARY " + found[0].name, found[0].children) == [
        "LIBRARY Motion", "    NameSpace = Shop\\Lib", "    Version = 1.2.0",
        "    Revision = 3"]


def test_who_built_a_library_when_and_from_where_is_left_out():
    """They change with the machine a library was built on, and say nothing
    of which library a project uses."""
    said = "\n".join(line for node in settings.libraries(LIBRARIES.encode())
                     for line in lines(node.name, node.children))

    assert "somebody" not in said and "2022" not in said
    assert "FB_One" not in said and "TheProjectItself" not in said


def test_the_demo_references_no_library(tmp_path):
    export(open_project(DEMO), str(tmp_path))

    with open(tmp_path / "Configurations" / "Libraries.txt", "rb") as handle:
        assert handle.read().decode("utf-8").splitlines()[1:] == [
            "// The project references no library."]


def test_an_axis_parameter_is_its_present_value_as_it_is_written():
    """Not the default beside it, and not a number put another way."""
    groups = settings.axis(
        b"<data><NexAxisScaling><Gear><CurrentValue>1.50</CurrentValue>"
        b"<DefaultValue>1</DefaultValue><Options><Option>1</Option></Options>"
        b"</Gear><Unit><CurrentValue></CurrentValue></Unit></NexAxisScaling>"
        b"<NexAxisLimits /></data>")

    assert lines("AXIS X", groups) == [
        "AXIS X", "    NexAxisScaling", "        Gear = 1.50",
        "        Unit =", "    NexAxisLimits"]


def test_every_parameter_of_the_demos_axes_is_read(tmp_path):
    project = open_project(DEMO)
    axes = [node for node in project.top.walk()
            if node.type == "AxisSettingEntity"]

    for axis in axes:
        groups = settings.axis(project.payload(axis))
        out, problems = settingstext.render("AXIS " + axis.name, groups)
        assert problems == []
        assert names(groups)[:2] == ["NexAxisGeneralSetting",
                                     "NexAxisScaling"]
        assert len(out) == 1 + len(groups) + project.payload(axis).count(
            b"<CurrentValue")
    assert names(axes) == ["X", "Y", "EncoderAxis"]


@pytest.mark.parametrize("read", [settings.task, settings.libraries,
                                  settings.axis])
def test_a_payload_that_is_not_xml_is_refused(read):
    with pytest.raises(CodecError, match="not XML"):
        read(b"<data><open>")


def test_a_value_that_would_break_its_line_is_written_as_a_string():
    assert lines("X", [Node("Comment", "one\r\ntwo"), Node("Plain", "a b")]) \
        == ["X", '    Comment = "one\\r\\ntwo"', "    Plain = a b"]


def test_a_slave_is_its_members_in_their_order_under_their_names():
    found = ethercat.slaves(configuration(
        instance(2, "Net.EcatMaster, Made", [("Discription", "Master")]),
        slave(("Discription", "E001"), ("Profile", "00000083:R88D-1SN"),
              ("StationAddress", 1), ("IsEnabled", True),
              ("Dc/Sync0Shift", 0), ("SdoSettings/3001:01", "250"),
              ("Missing", NULL))))

    assert [name for name, _nodes in found] == ["E001"]
    assert lines("SLAVE E001", found[0][1]) == [
        "SLAVE E001", "    Discription = E001",
        "    Profile = 00000083:R88D-1SN", "    StationAddress = 1",
        "    IsEnabled = True", "    Dc/Sync0Shift = 0",
        "    SdoSettings/3001:01 = 250", "    Missing = null"]


def test_a_pdo_entry_holds_its_offset_and_length_and_not_its_id():
    (_name, nodes), = ethercat.slaves(configuration(slave(
        ("Discription", "E001"), ("PdoMapping1600/IsEnabled", True),
        ("PdoMapping1600/Pdo0", "6040:00:" + ENTRY),
        (ENTRY + "/BitOffset", 0), (ENTRY + "/BitLength", 16),
        ("PdoMapping1600/BitLength", 16))))

    out = lines("SLAVE E001", nodes)

    assert out[2:] == ["    PdoMapping1600/IsEnabled = True",
                       "    PdoMapping1600/Pdo0 = 6040:00",
                       "        BitOffset = 0", "        BitLength = 16",
                       "    PdoMapping1600/BitLength = 16"]
    assert ENTRY not in "\n".join(out)


def test_an_entry_written_another_way_is_shown_as_it_is():
    (_name, nodes), = ethercat.slaves(configuration(slave(
        ("Discription", "E001"), ("PdoMapping1600/Pdo0", "6040:00"),
        (ENTRY + "/BitOffset", 0))))

    assert lines("SLAVE E001", nodes)[2:] == [
        "    PdoMapping1600/Pdo0 = 6040:00", "    %s/BitOffset = 0" % ENTRY]


def test_an_enumeration_is_its_number_and_bytes_are_their_length():
    (_name, nodes), = ethercat.slaves(configuration(slave(
        ("Discription", "E001"), ("Method", enumeration("Net.Methods", 2)),
        ("Blob", octets(9, b"\x00" * 40)), ("Indexes", numbers(8, [3, 5])))))

    assert lines("SLAVE E001", nodes)[2:] == [
        "    Method = 2", "    Blob = <40 bytes>", "    Indexes = 3, 5"]


def test_a_member_that_is_an_object_is_named_and_not_guessed_at():
    (_name, nodes), = ethercat.slaves(configuration(slave(
        ("Discription", "E001"),
        ("Inner", instance(7, "Net.Odd, Made", [("A", 1), ("B", 2)])))))

    out, problems = settingstext.render("SLAVE E001", nodes)

    assert out[2:] == ["    ? Inner: it is an object of class Odd"]
    assert problems == ["Inner: it is an object of class Odd"]


def test_the_demos_slaves_are_read_with_their_address_and_mapping():
    project = open_project(DEMO)
    holder = next(node for node in project.top.walk()
                  if node.subtype == "EcatConfigurationSubstance")

    found = ethercat.slaves(project.container.read(holder.id + ".dat"))

    assert [name for name, _nodes in found] == ["E003", "E004"]
    out, problems = settingstext.render("SLAVE E003", found[0][1])
    assert problems == []
    assert out[1:6] == [
        "    Guid = 2d945414-9733-45c2-a81b-22c33c89f077",
        "    Discription = E003",
        "    Profile = 00000083:000000AB:00010002:R88D-1SN01L-ECT",
        "    StationAddress = 1", "    IsEnabled = True"]
    assert out[out.index("    PdoMapping1704/IsEnabled = True") + 2:][:3] == [
        "    PdoMapping1704/Pdo0 = 6040:00", "        BitOffset = 0",
        "        BitLength = 16"]


@pytest.mark.parametrize("broken", [
    b"", b"\x00\x01", stream(1, text("only a string", identity=1))])
def test_a_configuration_that_is_not_one_is_refused(broken):
    with pytest.raises(CodecError):
        ethercat.slaves(broken)


ODD = settingstext.Settings("SLAVE", "E001", (
    Node("Plain", "1"), Node("Empty", ""), Node("Spaced", " a "),
    Node("Quoted", '"a"'), Node("Broken", "a\nb"), Node("Equals", "a = b"),
    Node("Entry", "6040:00", (Node("BitOffset", "0"),)),
    Node("Lost", problem="it is an object of class Odd")))


def test_a_settings_file_reads_back_as_what_it_was_written_from():
    """Every value comes back as it was, the ones a line could not hold as
    they are too, which are written as JSON strings."""
    written = settingstext.render_settings(ODD)

    assert settingstext.parse_settings(written) == ODD
    assert written.split("\r\n")[1:6] == [
        "SLAVE E001", "    Plain = 1", "    Empty =", '    Spaced = " a "',
        '    Quoted = "\\"a\\""']


def test_a_name_a_file_leaves_out_keeps_the_project_s_value():
    said = settingstext.parse_settings("SLAVE E001\r\n    Plain = 2\r\n"
                                       "    New = x\r\n    ? Lost: any\r\n")

    assert ODD.changes(said) == [((("Plain",), 0), "1", "2"),
                                 ((("New",), 0), None, "x")]
    assert ODD.differing(said) == ["Plain", "New"]


def test_a_line_with_no_value_is_a_change_unless_the_project_has_it_so():
    """A group's heading is such a line, and so is a value written another
    way than `name = value`; only the project can tell them apart."""
    held = settingstext.Settings("AXIS", "X", (
        Node("Group", children=(Node("Gear", "1"),)), Node("Bare")))
    said = settingstext.parse_settings(
        "AXIS X\r\n    Group\r\n        Gear\r\n        Gear=2\r\n"
        "        Gear =2\r\n        Gear: 2\r\n    Bare\r\n    Other\r\n")

    assert held.changes(said) == [
        ((("Group", "Gear"), 0), "1", None),
        ((("Group", "Gear=2"), 0), None, None),
        ((("Group", "Gear =2"), 0), None, None),
        ((("Group", "Gear: 2"), 0), None, None),
        ((("Other",), 0), None, None)]


def test_a_line_under_the_motor_with_no_value_is_not_one_read_for_adding():
    held = settingstext.Settings("SLAVE", "E001", (
        Node("MotorSettings", children=(
            Node("MotorModelName", "R88M-1M10030S"),)),))
    item = settingsfiles.Item(
        "Configurations/EtherCAT/E001.txt", "E001",
        settingsfiles.ETHERCAT_SLAVE, held, "", ())
    said = settingstext.parse_settings(
        "SLAVE E001\r\n    MotorSettings\r\n        MotorPower = 100\r\n"
        "        MotorModelName=R88M-1M20030S\r\n")

    assert settingsfiles.changes(item, said) == [
        ((("MotorSettings", "MotorModelName=R88M-1M20030S"), 0), None, None)]


@pytest.mark.parametrize("text, said", [
    ("", "no heading"),
    ("    SLAVE E001\r\n", "the first line is the heading"),
    ("SLAVE E001\r\n  Plain = 1\r\n", "indented by 4 spaces"),
    ("SLAVE E001\r\n        Plain = 1\r\n", "deeper than"),
    ('SLAVE E001\r\n    Plain = "open\r\n', "JSON string"),
])
def test_a_settings_file_that_does_not_parse_says_where(text, said):
    with pytest.raises(settingstext.TextError, match=said):
        settingstext.parse_settings(text)
