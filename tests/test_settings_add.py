"""A slave, an axis and an axes group the project lacks: checked against
the project and each other, made into a file of motor sizing tool results,
and imported by the IDE that has the project open (SPEC 6.1, 9.1 F81).

The IDE is tests/fakeide.py, which makes nothing of the file: what the IDE
does with it was measured on the IDE (F81) and is not made up here.
"""
import os
import xml.etree.ElementTree as ET

import pytest

from smcint.project.container import DirContainer
from smcint.project.index import Project
from smcint.reach import backup, where
from smcint.reach.helper import Helper
from smcint.reach.importing import import_through
from smcint.reach.where import Ide
from smcint.sync import direct
from smcint.sync.compare import compare
from smcint.sync.export import export
from smcint.sync.plan import plan
from tests import stores
from tests.fakeide import FakeIde
from tests.stores import DEMO_NAME
from tests.test_export_compare import GLOBALS, edit, locate
from tests.worlds import STAMP, world

pytestmark = pytest.mark.skipif(
    os.name != "nt", reason="an import hands the helper a Windows path")

HEADER = ("// Written by smcint export: compare and import read this file "
          "back, and a line left out keeps the project's value.\r\n")
MOTOR = (("MotorModelFamily", "R88M-1M"), ("MotorFamilyID", "0"),
         ("MotorModelName", "R88M-1M10030T"), ("MotorRatedRotation", "3000"),
         ("MotorRatedVoltage", "200"), ("MotorPower", "100"),
         ("MotorEncoderCode", "T"), ("MotorBrake", ""),
         ("MotorOilSeal", ""), ("MotorShaft", "S2"),
         ("MotorConnectorType", ""))


def slave(name, address, profile="00000083:000000AE:00010002:R88D-1SN01H-ECT",
          motor=MOTOR):
    lines = ["SLAVE " + name, "    Profile = " + profile,
             "    StationAddress = %s" % address]
    if motor:
        lines.append("    MotorSettings")
        lines += ["        %s =%s" % (key, " " + value if value else "")
                  for key, value in motor]
    return HEADER + "\r\n".join(lines) + "\r\n"


AXIS = {"NexAxisGeneralSetting": [
            ("NexAxisAxisNumber", None), ("NexAxisUseAxis", "NexAxisUsingAxis"),
            ("NexAxisAxisType", "NexAxisServoType"),
            ("NexAxisOutputDevice1", None),
            ("NexAxisOutputDevice1Channel", "1")],
        "NexAxisScaling": [("NexAxisUnitsConversion", "EnumElement5"),
                           ("NexAxisUnitsNumerator", "8388608"),
                           ("NexAxisUnitsDenominator", "360")],
        "NexAxisDynamics": [("NexAxisMaxVelocity", "18000"),
                            ("NexAxisMaxJogVelocity", "1800"),
                            ("NexAxisMaxAcceleration", "0"),
                            ("NexAxisMaxDeceleration", "0")],
        "NexAxisCount": [("NexAxisCountMode", "EnumElement1"),
                         ("NexAxisEncoderTypes", "NexAxisAbs")]}


def axis(name, number, slave_name, leave_out=(), **values):
    lines = ["AXIS " + name]
    given = {"NexAxisAxisNumber": str(number),
             "NexAxisOutputDevice1": slave_name, **values}
    for group, keys in AXIS.items():
        lines.append("    " + group)
        lines += ["        %s = %s" % (key, given.get(key, value))
                  for key, value in keys if key not in leave_out]
    return HEADER + "\r\n".join(lines) + "\r\n"


def group(name, number, *axes):
    lines = ["GROUP " + name, "    NexAxisGroupGeneralSetting",
             "        NexAxisGroupGroupNumber = %s" % number,
             "        NexAxisGroupGroupUse = NexAxisGroupUsingGroup",
             "        NexAxisGroupGroupType = NexAxisGroup%dAxes" % len(axes)]
    lines += ["        NexAxisGroupGroupTypeNexAxisGroupAxis%s = %s"
              % (letter, each) for letter, each in zip("XYZU", axes)]
    return HEADER + "\r\n".join(lines) + "\r\n"


class Open:
    """The demo open in an IDE as a store project, and its text."""

    def __init__(self, tmp_path):
        self.entry = stores.unpacked(tmp_path / "store")
        stores.lock(self.entry, 4000)
        self.world = world(tmp_path / "store", ides=[4000])
        self.place = where.place(None, DEMO_NAME, self.world)
        self.text = str(tmp_path / "text")
        self.kept = str(tmp_path / "kept")
        export(self.place.project(), self.text)
        self.ide = FakeIde(DEMO_NAME, self.entry)
        self.helper = Helper(self.ide, Ide(4000, DEMO_NAME))

    def put(self, folder, name, text):
        path = os.path.join(self.text, "Configurations", folder,
                            name + ".txt")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)

    def add_two(self):
        """Two slaves, an axis bound to each, and a group of the two."""
        self.put("EtherCAT", "E010", slave("E010", 10))
        self.put("EtherCAT", "E011", slave("E011", 11))
        self.put("Axes", "MC_A", axis("MC_A", 5, "E010"))
        self.put("Axes", "MC_B", axis("MC_B", 6, "E011"))
        self.put("Axes Groups", "G_AB", group("G_AB", 0, "MC_A", "MC_B"))

    def plan(self):
        return plan(self.place.project(), self.text)

    def run(self):
        def keep_copy():
            return backup.keep(self.place, self.kept, 10, STAMP)
        return import_through(self.place, self.helper, self.text, keep_copy,
                              self.world)

    def entries(self):
        return {name: open(os.path.join(self.entry, name), "rb").read()
                for name in sorted(os.listdir(self.entry))
                if os.path.isfile(os.path.join(self.entry, name))}


@pytest.fixture
def demo(tmp_path):
    return Open(tmp_path)


def refused(outcome):
    return {row["unit"]: row["reason"] for row in outcome.data["refused"]}


def test_compare_lists_each_new_file_as_only_on_disk(demo):
    demo.add_two()

    outcome = compare(demo.place.project(), demo.text)

    assert sorted(row["unit"] for row in outcome.data["changes"]) \
        == ["E010", "E011", "G_AB", "MC_A", "MC_B"]
    assert outcome.data["only_on_disk"] == 5


def test_new_things_become_one_file_of_motor_sizing_tool_results(demo):
    demo.add_two()

    made = demo.plan()

    assert made.outcome.ok, made.outcome.error
    assert made.xml is None
    data = ET.fromstring(made.sizing)
    assert data.tag == "Data"
    assert [child.tag for child in data] == [
        "ProjectProperty", "SystemConfiguration", "NexAxisSettings",
        "NexAxisGroupSettings"]
    devices = data.findall("SystemConfiguration/Devices/Device")
    assert [(device.findtext("DeviceName"), device.findtext("NodeAddress"),
             device.findtext("TypeName"), device.findtext("VendorId"),
             device.findtext("ProductCode"), device.findtext("MajorRevision"),
             device.findtext("MinorRevision")) for device in devices] == [
        ("E010", "10", "R88D-1SN01H-ECT", "#x00000083", "#x000000AE", "1",
         "2"),
        ("E011", "11", "R88D-1SN01H-ECT", "#x00000083", "#x000000AE", "1",
         "2")]
    motor = devices[0].find("MotorSettings")
    assert [(child.tag, child.text or "") for child in motor] == list(MOTOR)
    axes = data.findall("NexAxisSettings/NexAxisSetting")
    general = axes[0].find("NexAxisGeneralSetting")
    assert [(child.tag, child.findtext("CurrentValue")) for child in general] \
        == [("NexAxisAxisNumber", "5"), ("NexAxisAxisName", "MC_A"),
            ("NexAxisUseAxis", "NexAxisUsingAxis"),
            ("NexAxisAxisType", "NexAxisServoType"),
            ("NexAxisDevice", "10"), ("NexAxisDeviceChannel", "1")]
    assert axes[0].findtext("NexAxisScaling/NexAxisUnitsConversion/"
                            "CurrentValue") == "degree"
    assert axes[0].findtext("NexAxisCount/NexAxisCountMode/CurrentValue") \
        == "Linear mode"
    assert axes[1].findtext("NexAxisGeneralSetting/NexAxisDevice/"
                            "CurrentValue") == "11"
    grouped = data.find("NexAxisGroupSettings/NexAxisGroupSetting/"
                        "NexAxisGroupGeneralSetting")
    assert [(child.tag, child.findtext("CurrentValue")) for child in grouped] \
        == [("NexAxisGroupGroupNumber", "0"),
            ("NexAxisGroupGroupName", "G_AB"),
            ("NexAxisGroupGroupUse", "NexAxisGroupUsingGroup"),
            ("NexAxisGroupGroupType", "NexAxisGroup2Axes"),
            ("NexAxisGroupGroupTypeNexAxisGroupAxisX", "5"),
            ("NexAxisGroupGroupTypeNexAxisGroupAxisY", "6")]


def test_the_file_names_the_projects_controller(demo):
    """Its detail cut to the four characters the IDE's schema takes: the
    IDE refuses the whole file for the six of the demo's `1040DT` (SPEC
    9.1 F105)."""
    demo.add_two()

    controller = ET.fromstring(demo.plan().sizing).find(
        "SystemConfiguration/Controller")

    project = demo.place.project()
    from smcint.project import controller as codec, units
    root = next(root for root in units.program_roots(project.top)
                if not root.referenced)
    held = codec.decode(project.payload(root.entity))
    assert [controller.findtext(tag) for tag in (
        "ModelName", "ModelDetail", "MajorVersion", "MinorVersion")] \
        == [held.model, "1040", str(held.version[0]),
            str(held.version[1])]
    assert held.detail == "1040DT"


@pytest.mark.parametrize("files, unit, why", [
    ({"Axes/MC_A": axis("MC_A", 5, "E010",
                        leave_out=("NexAxisUnitsDenominator",))},
     "MC_A", "must say NexAxisScaling/NexAxisUnitsDenominator"),
    ({"EtherCAT/E010": slave("E010", 1)}, "E010",
     "a slave at the station address 1 already"),
    ({"EtherCAT/E010": slave("E010", 11)}, "E010", "is at the station "
     "address 11 too"),
    ({"EtherCAT/E010": slave("E010", "01")}, "E010",
     "its StationAddress is '01', and a number here is digits alone"),
    ({"Axes/MC_A": axis("MC_A", "00", "E010")}, "MC_A",
     "its NexAxisAxisNumber is '00', and a number here is digits alone"),
    ({"Axes/MC_A": axis("MC_A", "+0", "E010")}, "MC_A",
     "its NexAxisAxisNumber is '+0', and a number here is digits alone"),
    ({"Axes Groups/G_AB": group("G_AB", "00", "MC_A", "MC_B")}, "G_AB",
     "and a number here is digits alone"),
    ({"EtherCAT/E010": slave("E010", 10, motor=MOTOR[:2])}, "E010",
     "must say MotorSettings/MotorModelName"),
    ({"EtherCAT/E010": slave("E010", 10, profile="R88D-1SN01H-ECT")},
     "E010", "not vendor:product:revision:model"),
    ({"Axes/MC_A": axis("MC_A", 5, "E099")}, "MC_A",
     "E099 is no slave this import adds"),
    ({"Axes/MC_A": axis("MC_A", 5, "E003")}, "MC_A",
     "E003 is no slave this import adds"),
    ({"Axes/MC_A": axis("MC_A", 0, "E010")}, "MC_A",
     "another axis has the number 0"),
    ({"Axes/MC_A": axis("MC_A", 5, "E010",
                        NexAxisAxisType="NexAxisVirtualServoType")},
     "MC_A", "adds a servo axis"),
    ({"Axes/MC_A": axis("MC_A", 5, "E010",
                        NexAxisUnitsConversion="degree")},
     "MC_A", "holds it as EnumElement1 to EnumElement6"),
    ({"Axes/HB_MC_Reset": axis("HB_MC_Reset", 5, "E010")}, "HB_MC_Reset",
     "global variable named HB_MC_Reset"),
    ({"Axes Groups/G_AB": group("G_AB", 0, "MC_A", "X")}, "G_AB",
     "its axis X is no axis this import adds"),
])
def test_what_the_ide_would_take_wrongly_is_refused_before_it_is_asked(
        demo, files, unit, why):
    demo.add_two()
    for place, text in files.items():
        folder, name = place.split("/")
        demo.put(folder, name, text)
    before = demo.entries()

    outcome = demo.run()

    assert not outcome.ok
    assert why in refused(outcome)[unit]
    assert "import_sizing" not in demo.ide.operations
    assert demo.entries() == before


def test_an_axis_whose_slave_is_refused_is_refused_too(demo):
    demo.add_two()
    demo.put("EtherCAT", "E010", slave("E010", 1))

    reasons = refused(demo.plan().outcome)

    assert "its slave E010 is refused" in reasons["MC_A"]
    assert "its axis MC_A is refused" in reasons["G_AB"]


def test_a_slave_with_no_axis_is_refused(demo):
    demo.put("EtherCAT", "E010", slave("E010", 10))

    reasons = refused(demo.plan().outcome)

    assert "adds no axis" in reasons["E010"]


def test_a_file_whose_heading_names_another_is_refused(demo):
    demo.add_two()
    demo.put("Axes", "MC_A", axis("MC_Z", 5, "E010"))

    reasons = refused(demo.plan().outcome)

    assert "its heading names MC_Z" in reasons["MC_A"]


def test_adding_with_a_change_of_a_setting_does_nothing(demo):
    demo.add_two()
    edit(demo.text, "Configurations/Axes/X.txt", lambda text: text.replace(
        "NexAxisUnitsNumerator = ", "NexAxisUnitsNumerator = 1", 1))
    before = demo.entries()

    outcome = demo.run()

    assert not outcome.ok
    assert "X" in refused(outcome)
    assert demo.ide.operations == ["save"]
    assert demo.entries() == before


def test_the_ide_imports_the_file_before_the_units_and_saves(demo):
    demo.add_two()
    edit(demo.text, "POUs/Programs/PRG_Demo.st",
         lambda text: text + "\r\n// edited")

    outcome = demo.run()

    assert demo.ide.operations == ["save", "import_sizing", "import_xml",
                                   "save"]
    (path,) = [path for path in demo.ide.seen if path.endswith("sizing.xml")]
    assert ET.fromstring(demo.ide.seen[path]).tag == "Data"
    # The fake makes none of them, so the project still lacks them.
    assert not outcome.ok
    assert sorted(row["unit"] for row in outcome.data["left"]) \
        == ["E010", "E011", "G_AB", "MC_A", "MC_B"]
    assert sorted(row["unit"] for row in outcome.data["added"]) \
        == ["E010", "E011", "G_AB", "MC_A", "MC_B"]


def test_an_import_the_ide_says_it_skipped_part_of_is_not_ok(demo):
    demo.add_two()
    demo.ide.sizing = {"resumed": False, "skipped": True, "output": {
        "outputWindowsViewWindow": [
            "Information\t[設備名稱:E010] 從設備被新增。",
            "錯誤\t[設備名稱:E011] 從設備的匯入被跳過。"]}}

    outcome = demo.run()

    assert not outcome.ok
    assert "skipped" in outcome.error
    assert "E011" in outcome.error and "E010" not in outcome.error
    assert demo.ide.operations == ["save", "import_sizing"]


def test_an_end_an_earlier_run_left_up_is_no_import(demo):
    demo.add_two()
    demo.ide.sizing = {"resumed": True, "skipped": False, "output": {}}

    outcome = demo.run()

    assert not outcome.ok
    assert "nothing was imported" in outcome.error


def test_what_the_ide_holds_invalid_after_the_import_is_named(demo):
    demo.add_two()
    project = demo.place.project()
    axis_id = next(entity.id for entity in project.top.walk()
                   if entity.name == "X" and entity.type
                   == "AxisSettingEntity")
    name = project.container.solution_id + ".ValidationResults"

    def invalid():
        with open(os.path.join(demo.entry, name), "w",
                  encoding="utf-8") as handle:
            handle.write(
                '<ValidationResults xmlns="x"><InvalidEntityIds xmlns:a="y">'
                "<a:guid>%s</a:guid></InvalidEntityIds></ValidationResults>"
                % axis_id)
    demo.ide.on_sizing = invalid

    outcome = demo.run()

    assert not outcome.ok
    assert outcome.data["invalid"] == ["X"]
    assert "holds X invalid" in outcome.error


def test_a_project_no_ide_has_open_gets_nothing_added(demo):
    demo.add_two()

    made = direct.plan(Project(DirContainer(demo.entry)), demo.text,
                       direct.STORE)

    assert not made.outcome.ok and made.changes == {}
    assert all("open the project in Sysmac Studio" in reason
               for reason in refused(made.outcome).values())
    assert sorted(refused(made.outcome)) \
        == ["E010", "E011", "G_AB", "MC_A", "MC_B"]


def test_the_variables_of_new_axes_in_the_text_go_in_with_their_axes(demo):
    demo.add_two()
    edit(demo.text, GLOBALS, lambda text: text.replace(
        "    Y AT MC://_MC_AX[1] : _sAXIS_REF;\r\n",
        "    Y AT MC://_MC_AX[1] : _sAXIS_REF;\r\n"
        "    MC_A AT MC://_MC_AX[5] : _sAXIS_REF;\r\n"))

    made = demo.plan()

    assert made.outcome.ok, made.outcome.error
    assert made.xml is None


def test_the_variable_of_an_axis_nobody_adds_is_refused(demo):
    edit(demo.text, GLOBALS, lambda text: text.replace(
        "    Y AT MC://_MC_AX[1] : _sAXIS_REF;\r\n",
        "    Y AT MC://_MC_AX[1] : _sAXIS_REF;\r\n"
        "    MC_A AT MC://_MC_AX[5] : _sAXIS_REF;\r\n"))

    outcome = demo.plan().outcome

    assert "the variable of an axis" in refused(outcome)["MC_A"]


def test_locate_is_where_put_writes(demo):
    demo.put("Axes", "MC_A", axis("MC_A", 5, "E010"))
    assert os.path.isfile(locate(demo.text, "Configurations/Axes/MC_A.txt"))
