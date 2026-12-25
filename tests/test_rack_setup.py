"""The CPU rack's units and two pages of the controller's setup as files
of the text tree (SPEC 4.4, 6.1): which memory areas for CJ-series units
there are, and which option board each slot holds.

A unit and an option board are made by the IDE, where an engineer makes
them, and only in a project it has open; a memory area is a value, and
is written as an axis parameter is. The IDE here is tests/fakeide.py,
which makes nothing unless a test tells it what the real one made: that
was measured on the IDE (SPEC 9.1 F102 to F104) and is not made up here.
"""
import os
import re
import xml.etree.ElementTree as ET

import pytest

from smcint.project import nxunit
from smcint.project.errors import CodecError
from smcint.reach import where
from smcint.sync import direct, rackunits, settingsfiles
from smcint.sync.adding import New
from smcint.sync.compare import compare
from smcint.sync.export import export
from smcint.sync.settingstext import parse_settings
from tests import built
from tests.projects import DEMO, open_project
from tests.stores import DEMO_NAME
from tests.test_export_compare import edit
from tests.test_import_direct import Closed
from tests.test_settings_add import HEADER, Open, refused

pytestmark = pytest.mark.skipif(
    os.name != "nt", reason="an import hands the helper a Windows path")

MEMORY = "Configurations/Controller Setup/Memory Settings.txt"
BOARDS = "Configurations/Controller Setup/Option Board Settings.txt"
UNIT_PAYLOAD = (
    '<?xml version="1.0" encoding="utf-8"?>\r\n<Module VenderID="1" '
    'ProductCode="1328691" Revision="16777216" IONodeID="fa994a4b-2cf4-'
    '4cbf-99fe-6d6ca19f05a5" DeviceName="%s" SerialNo="0" IsEnabled="1">'
    '\r\n  <Parameter Index="20497" SubIndex="1" Value="0" />\r\n</Module>')


def unit_file(name, number, model="NX-OC4633", more=""):
    return HEADER + ("UNIT %s\r\n    Model = %s\r\n    UnitNumber = %s\r\n%s"
                     % (name, model, number, more))


def with_units(*names, others=()):
    """A project whose CPU rack holds a unit of each name, numbered from
    1 on, as the IDE labels them; `others` are entities beside the
    rack."""
    return built.project(built.program_root("Device", "c"), built.entity(
        "NxCpuRack", "CpuRack", "CPU Rack0", children=[built.entity(
            "NxCpuRack", "NXBus", "NXBus0", children=[
                a_unit(index + 1, name)
                for index, name in enumerate(names)])]), *others)


def a_unit(number, name):
    return built.entity(
        "NexNXBusConfiguration", "NXUnit", "NXUnit%d" % (number - 1),
        entries={"dat": (UNIT_PAYLOAD % name).encode("utf-8")},
        DN="單元%d:NX-OC4633(%s)" % (number, name))


def test_a_unit_says_its_model_and_number_and_what_its_payload_holds():
    nodes = nxunit.unit((UNIT_PAYLOAD % "N1").encode(), "單元1:NX-OC4633(N1)")

    assert [(node.name, node.value) for node in nodes] == [
        ("Model", "NX-OC4633"), ("UnitNumber", "1"), ("VenderID", "1"),
        ("ProductCode", "1328691"), ("Revision", "16777216"),
        ("SerialNo", "0"), ("IsEnabled", "1")]
    assert nxunit.name((UNIT_PAYLOAD % "N1").encode()) == "N1"


@pytest.mark.parametrize("label", [
    None, "", "NX-OC4633", "單元1:NX-OC4633", "單元1:NX-OC4633(N2)"])
def test_a_label_that_does_not_name_the_unit_is_said_and_not_guessed(label):
    nodes = nxunit.unit((UNIT_PAYLOAD % "N1").encode(), label)

    assert nodes[0].problem and "labelled" in nodes[0].problem
    assert [node.name for node in nodes[1:]] == [
        "VenderID", "ProductCode", "Revision", "SerialNo", "IsEnabled"]


def test_a_payload_that_is_no_unit_s_is_not_read():
    with pytest.raises(CodecError):
        nxunit.unit(b"<Other />", "單元1:NX-OC4633(N1)")
    with pytest.raises(CodecError):
        nxunit.name(b"\x00\x01")


def test_each_unit_of_the_rack_has_a_file_named_as_the_unit_is():
    found = settingsfiles.gather(with_units("N1", "Out2"))

    files = {item.path: item.text for item in found.items}
    assert sorted(files) == ["Configurations/CPU Rack/N1.txt",
                             "Configurations/CPU Rack/Out2.txt"]
    assert files["Configurations/CPU Rack/Out2.txt"] == (
        HEADER + "UNIT Out2\r\n    Model = NX-OC4633\r\n"
        "    UnitNumber = 2\r\n    VenderID = 1\r\n"
        "    ProductCode = 1328691\r\n    Revision = 16777216\r\n"
        "    SerialNo = 0\r\n    IsEnabled = 1\r\n")
    assert found.rows == []


def test_a_unit_behind_an_ethercat_coupler_is_no_unit_of_the_cpu_rack():
    """It is an entity of the same type, under the coupler: one project
    in 133 of the store and the samples had one (SPEC 9.1 F103)."""
    coupler = built.entity(
        "NexEcatConfiguration", "EcatConfigurationProxy", "EtherCAT",
        children=[built.entity("NexEcatConfiguration", "NXBusCoupler", "E1",
                               children=[a_unit(1, "N1")])])

    found = settingsfiles.gather(with_units("N1", others=[coupler]))

    assert [item.path for item in found.items] \
        == ["Configurations/CPU Rack/N1.txt"]
    assert found.rows == []


def test_two_pages_of_the_demo_s_setup_have_a_file_named_in_english():
    found = settingsfiles.gather(open_project(DEMO))

    pages = {item.unit: item for item in found.items
             if item.kind == settingsfiles.CONTROLLER_SETUP}
    assert sorted(pages) == ["Memory Settings", "Option Board Settings"]
    assert pages["Memory Settings"].path == MEMORY
    assert "    NexCpuCjMemorySetting\r\n" in pages["Memory Settings"].text
    assert "        Slot1OptionBoard =\r\n" \
        in pages["Option Board Settings"].text


def news(*files):
    return [New(settingsfiles.RACK_UNIT,
                "Configurations/CPU Rack/%s.txt" % name,
                parse_settings(text)) for name, text in files]


def items_of(*names):
    return settingsfiles.gather(with_units(*names)).items


def test_new_units_go_in_by_their_numbers_after_the_ones_there_are():
    refusals, models = rackunits.checked(news(
        ("N3", unit_file("N3", 3, "NX-ID3317")),
        ("N2", unit_file("N2", 2))), items_of("N1"))

    assert refusals == {} and models == ["NX-OC4633", "NX-ID3317"]


@pytest.mark.parametrize("name, text, why", [
    ("N2", unit_file("N2", 2), "Sysmac Studio inserts a unit as the next "
     "after those the rack has, which is unit 1"),
    ("Out1", unit_file("Out1", 1), "names the unit it inserts as unit 1 N1"),
    ("N1", unit_file("N01", 1), "names the unit it inserts as unit 1 N1"),
    ("N1", unit_file("N1", "01"), "must say its UnitNumber"),
    ("N1", unit_file("N1", 0), "must say its UnitNumber"),
    ("N1", HEADER + "UNIT N1\r\n    UnitNumber = 1\r\n",
     "must say its Model"),
    ("N1", unit_file("N1", 1, "nx oc4633"), "must say its Model"),
])
def test_a_new_unit_the_ide_would_make_otherwise_is_refused(name, text, why):
    refusals, models = rackunits.checked(news((name, text)), [])

    assert why in refusals["Configurations/CPU Rack/%s.txt" % name]
    assert models == []


def test_a_second_file_for_a_unit_is_refused_by_its_name():
    """A unit's file is named as the unit, so two files cannot both be
    one unit's: the other is refused, and with it the import."""
    refusals, _models = rackunits.checked(news(
        ("N1", unit_file("N1", 1)), ("N1b", unit_file("N1", 1))), [])

    assert list(refusals) == ["Configurations/CPU Rack/N1b.txt"]
    assert "names the unit it inserts as unit 1 N1" \
        in refusals["Configurations/CPU Rack/N1b.txt"]


def test_a_rack_with_a_unit_that_has_no_file_takes_no_new_unit():
    """Two units of one name are one file that is not written, and
    neither is then among the units counted."""
    found = settingsfiles.gather(with_units("N1", "N1"))

    refusals, models = rackunits.checked(
        news(("N1", unit_file("N1", 1))), found.items, found.rows)

    assert found.items == [] and found.rows
    assert "could not be given a file" in refusals[
        "Configurations/CPU Rack/N1.txt"] and models == []


def test_a_model_longer_than_the_helper_takes_is_refused_beforehand():
    refusals, models = rackunits.checked(
        news(("N1", unit_file("N1", 1, "NX-" + "A" * 40))), [])

    assert "must say its Model" in refusals[
        "Configurations/CPU Rack/N1.txt"] and models == []


def test_a_rack_not_numbered_from_one_on_takes_no_new_unit():
    project = built.project(built.program_root("Device", "c"), built.entity(
        "NxCpuRack", "NXBus", "NXBus0", children=[built.entity(
            "NexNXBusConfiguration", "NXUnit", "NXUnit0",
            entries={"dat": (UNIT_PAYLOAD % "N3").encode("utf-8")},
            DN="單元3:NX-OC4633(N3)")]))

    refusals, models = rackunits.checked(
        news(("N4", unit_file("N4", 4))), settingsfiles.gather(project).items)

    assert "not numbered from 1 on" in refusals[
        "Configurations/CPU Rack/N4.txt"] and models == []


@pytest.fixture
def demo(tmp_path):
    return Open(tmp_path)


def test_new_unit_files_plan_the_models_for_the_ide_to_insert(demo):
    demo.put("CPU Rack", "N1", unit_file("N1", 1))
    demo.put("CPU Rack", "N2", unit_file("N2", 2, "NX-ID3317"))

    made = demo.plan()

    assert made.outcome.ok, made.outcome.error
    assert made.units == ("NX-OC4633", "NX-ID3317")
    assert made.sizing is None and made.xml is None and made.boards == {}
    assert [(row["unit"], row["kind"], row["state"])
            for row in made.outcome.data["send"]] == [
        ("N1", "rack_unit", "only_on_disk"),
        ("N2", "rack_unit", "only_on_disk")]


def test_a_new_unit_that_is_refused_plans_nothing(demo):
    demo.put("CPU Rack", "N2", unit_file("N2", 2))

    made = demo.plan()

    assert not made.outcome.ok
    assert "which is unit 1" in refused(made.outcome)["N2"]


def test_a_board_put_into_a_slot_is_planned_for_the_ide_to_choose(demo):
    edit(demo.text, BOARDS, lambda text: text.replace(
        "        Slot1OptionBoard =\r\n",
        "        Slot1OptionBoard = NX1W-MAB22110\r\n"))

    made = demo.plan()

    assert made.outcome.ok, made.outcome.error
    assert made.boards == {1: "NX1W-MAB22110"} and made.units == ()
    assert [row["unit"] for row in made.outcome.data["send"]] \
        == ["Option Board Settings"]


@pytest.mark.parametrize("path, old, new, way_out", [
    (BOARDS, "Slot1UnitNo = 0", "Slot1UnitNo = 1",
     "changes nothing else of this page, nor takes a board out: change it "
     "in Sysmac Studio, and export"),
    (MEMORY, "TableCIOGeneration = True", "TableCIOGeneration = False",
     "does not yet change a page of the controller's setup while Sysmac "
     "Studio has the project open: save the project, close it"),
])
def test_any_other_setup_value_is_refused_and_told_the_way_that_works(
        demo, path, old, new, way_out):
    """A memory area is written once the project is closed; nothing else
    of the option board page is written either way, so that refusal does
    not send anybody to close the project."""
    edit(demo.text, path, lambda text: text.replace(old, new))

    made = demo.plan()

    assert not made.outcome.ok and way_out in made.outcome.error


def test_a_board_with_another_change_of_its_page_is_refused_whole(demo):
    edit(demo.text, BOARDS, lambda text: text.replace(
        "        Slot1OptionBoard =\r\n",
        "        Slot1OptionBoard = NX1W-MAB22110\r\n").replace(
            "Slot1UnitNo = 0", "Slot1UnitNo = 1"))

    made = demo.plan()

    assert not made.outcome.ok and made.boards == {}


def test_a_setup_file_that_is_gone_or_names_no_page_is_refused(demo):
    os.remove(os.path.join(demo.text, MEMORY))
    demo.put("Controller Setup", "Event Settings",
             HEADER + "SETUP Event Settings\r\n    A = 1\r\n")

    made = demo.plan()

    assert "a page of the controller's setup is not deleted" \
        in refused(made.outcome)["Memory Settings"]
    assert "has no setup page that is this file's" \
        in refused(made.outcome)["Event Settings"]


def make_units(demo, models):
    """What the IDE makes of the units it inserts: an entity each, with
    its payload and its label."""
    path = os.path.join(demo.entry, os.path.basename(demo.entry) + ".oem")
    tree = ET.parse(path)
    holder = next(node for node in tree.iter("Entity")
                  if (node.get("type"), node.get("subtype"))
                  == ("NxCpuRack", "NXBus")).find("ChildEntities")
    for number, model in enumerate(models, 1):
        identity = "unit-%d" % number
        ET.SubElement(holder, "Entity", type="NexNXBusConfiguration",
                      subtype="NXUnit", id=identity,
                      name="NXUnit%d" % (number - 1),
                      DN="單元%d:%s(N%d)" % (number, model, number))
        with open(os.path.join(demo.entry, identity + ".dat"), "wb") as out:
            out.write((UNIT_PAYLOAD % ("N%d" % number)).encode("utf-8"))
    tree.write(path, encoding="utf-8", xml_declaration=True)


def choose_board(demo, slot, board):
    """What the IDE writes for a board it was told to choose."""
    page = next(item for item in settingsfiles.gather(
        demo.place.project()).items if item.unit == "Option Board Settings")
    path = os.path.join(demo.entry, page.sources[0] + ".xml")
    with open(path, "rb") as handle:
        data = handle.read()
    changed, count = re.subn(
        rb"(<Slot%d" % slot + rb"OptionBoard>\s*<CurrentValue>)"
        rb"(</CurrentValue>)", rb"\g<1>" + board.encode() + rb"\g<2>", data)
    assert count == 1
    with open(path, "wb") as handle:
        handle.write(changed)


def test_the_ide_inserts_the_units_and_chooses_the_board_and_is_read_back(
        demo):
    demo.put("CPU Rack", "N1", unit_file("N1", 1))
    demo.put("CPU Rack", "N2", unit_file("N2", 2))
    edit(demo.text, BOARDS, lambda text: text.replace(
        "        Slot1OptionBoard =\r\n",
        "        Slot1OptionBoard = NX1W-MAB22110\r\n"))
    demo.ide.on_units = lambda models: make_units(demo, models)
    demo.ide.on_board = lambda slot, board: choose_board(demo, slot, board)

    outcome = demo.run()

    assert outcome.ok, outcome.error
    assert demo.ide.asked[1:4] == [
        ("add_rack_units", {"project": DEMO_NAME, "pid": 4000,
                            "models": ["NX-OC4633", "NX-OC4633"]}),
        ("set_option_board", {"project": DEMO_NAME, "pid": 4000, "slot": 1,
                              "board": "NX1W-MAB22110"}),
        ("save", {"project": DEMO_NAME, "pid": 4000})]
    assert outcome.data["fitted"] == [
        {"model": "NX-OC4633", "name": "N1", "number": "1"},
        {"model": "NX-OC4633", "name": "N2", "number": "2"}]
    assert sorted(row["unit"] for row in outcome.data["added"]) \
        == ["N1", "N2"]
    assert outcome.data["left"] == [] and outcome.data["backup"]


def test_an_ide_that_made_nothing_of_them_is_not_taken_at_its_word(demo):
    demo.put("CPU Rack", "N1", unit_file("N1", 1))

    outcome = demo.run()

    assert not outcome.ok
    assert [row["unit"] for row in outcome.data["left"]] == ["N1"]
    assert outcome.data["fitted"] == [
        {"model": "NX-OC4633", "name": "N1", "number": "1"}]


def test_a_unit_whose_file_says_more_than_the_ide_made_reads_back_other(
        demo):
    demo.put("CPU Rack", "N1", unit_file("N1", 1, more="    SerialNo = 7\r\n"))
    demo.ide.on_units = lambda models: make_units(demo, models)

    outcome = demo.run()

    assert not outcome.ok
    assert [(row["unit"], row["state"]) for row in outcome.data["left"]] \
        == [("N1", "differs")]


def test_a_failure_while_units_go_in_says_which_went_in(demo):
    demo.put("CPU Rack", "N1", unit_file("N1", 1))
    demo.put("CPU Rack", "N2", unit_file("N2", 2, "NX-ZZ9999"))
    went_in = [{"model": "NX-OC4633", "name": "N1", "number": "1"}]
    demo.ide.fail("add_rack_units", "failed", "the toolbox shows 0 units",
                  data={"added": went_in})

    outcome = demo.run()

    assert not outcome.ok and "the toolbox shows 0 units" in outcome.error
    assert outcome.data["fitted"] == went_in
    assert outcome.data["added"] == []
    assert "import_xml" not in demo.ide.operations


def test_what_was_not_added_is_not_said_to_have_been(demo):
    """The record's `added` is what the IDE was asked for and did not
    fail at: the units once they are in, the slaves and axes once their
    import is through."""
    demo.put("CPU Rack", "N1", unit_file("N1", 1))
    demo.add_two()
    demo.ide.on_units = lambda models: make_units(demo, models)
    demo.ide.fail("import_sizing", "failed", "the IDE refused the file")

    outcome = demo.run()

    assert not outcome.ok
    assert [row["unit"] for row in outcome.data["added"]] == ["N1"]


def test_a_failed_import_of_slaves_alone_added_nothing(demo):
    demo.add_two()
    demo.ide.fail("import_sizing", "failed", "the IDE refused the file")

    outcome = demo.run()

    assert not outcome.ok and outcome.data["added"] == []


def with_a_board(demo):
    """The demo with a board in slot 1, and its text exported anew."""
    choose_board(demo, 1, "NX1W-MAB22110")
    export(demo.place.project(), demo.text)


@pytest.mark.parametrize("old, new", [
    ("        Slot1OptionBoard = NX1W-MAB22110\r\n",
     "        Slot1OptionBoard =\r\n"),
    ("        Slot2OptionBoard =\r\n",
     "        Slot2OptionBoard = nx1w mab221\r\n"),
    ("        Slot2OptionBoard =\r\n",
     "        Slot2OptionBoard = NX1W-" + "A" * 40 + "\r\n"),
])
def test_a_slot_emptied_or_a_name_no_board_has_is_refused_beforehand(
        demo, old, new):
    with_a_board(demo)
    demo.put("CPU Rack", "N1", unit_file("N1", 1))
    edit(demo.text, BOARDS, lambda text: text.replace(old, new))

    made = demo.plan()

    assert not made.outcome.ok and made.boards == {}
    assert "change it in Sysmac Studio, and export" \
        in refused(made.outcome)["Option Board Settings"]
    assert demo.run().data["fitted"] == [] \
        and "add_rack_units" not in demo.ide.operations


def test_a_unit_that_is_there_is_changed_neither_way(demo):
    make_units(demo, ["NX-OC4633"])
    export(demo.place.project(), demo.text)
    edit(demo.text, "Configurations/CPU Rack/N1.txt",
         lambda text: text.replace("SerialNo = 0", "SerialNo = 7"))

    through = demo.plan()
    directly = direct.plan(demo.place.project(), demo.text, direct.STORE)

    for made in (through, directly):
        assert "does not yet change a unit of the CPU rack" \
            in refused(made.outcome)["N1"]
        assert "close it" not in refused(made.outcome)["N1"]


@pytest.fixture
def closed(tmp_path):
    return Closed(tmp_path, where.STORE)


def test_a_memory_area_is_written_into_a_project_no_ide_has_open(closed):
    edit(closed.text, MEMORY, lambda text: text.replace(
        "TableCIOGeneration = True", "TableCIOGeneration = False"))

    outcome = closed.run()

    assert outcome.ok, outcome.error
    assert [row["unit"] for row in outcome.data["sent"]] \
        == ["Memory Settings"]
    assert compare(closed.place.project(), closed.text).data["changes"] == []
    page = next(item for item in settingsfiles.gather(
        closed.place.project()).items if item.unit == "Memory Settings")
    assert "TableCIOGeneration = False" in page.text
    assert not any("has not yet been seen" in message["text"]
                   for message in outcome.messages)


@pytest.mark.parametrize("path, old, new, why", [
    (MEMORY, "TableDMMemorySize = 4096", "TableDMMemorySize = 8192",
     "does not yet change NexCpuCjMemorySetting/"
     "NexCpuCjMemorySettingTableDMMemorySize"),
    (BOARDS, "        Slot1OptionBoard =\r\n",
     "        Slot1OptionBoard = NX1W-MAB22110\r\n",
     "import with the project open in Sysmac Studio, and without --reopen"),
])
def test_what_only_the_ide_makes_true_is_refused_without_one(
        closed, path, old, new, why):
    before = closed.entries()
    edit(closed.text, path, lambda text: text.replace(old, new))

    outcome = closed.run()

    assert not outcome.ok and why in outcome.error
    assert closed.entries() == before


def test_a_new_unit_is_refused_in_a_project_no_ide_has_open(closed):
    path = os.path.join(closed.text, "Configurations", "CPU Rack")
    os.makedirs(path)
    with open(os.path.join(path, "N1.txt"), "w", encoding="utf-8",
              newline="") as handle:
        handle.write(unit_file("N1", 1))

    outcome = closed.run()

    assert not outcome.ok
    assert "a unit of the CPU rack, and smcint has it do so only in a " \
        "project it has open" in outcome.error


def test_a_plan_and_the_helper_take_the_same_models_and_boards():
    """The helper cannot import what the plan is made with, so each has
    the rule written out, and they have to be one rule."""
    from smcint.ide import operations, request
    from smcint.sync import adding

    assert settingsfiles.MODEL.pattern == request.UNIT_MODEL
    assert settingsfiles.MODEL_CHARS == request.MODEL_CHARS
    assert adding._DETAIL_CHARS == operations.DETAIL_CHARS


def test_the_kinds_have_a_folder_and_a_keyword_each():
    assert settingsfiles.FOLDERS[settingsfiles.RACK_UNIT] \
        == "Configurations/CPU Rack"
    assert settingsfiles.KEYWORDS[settingsfiles.CONTROLLER_SETUP] == "SETUP"
    assert direct.KINDS[direct.SETUP_VALUES].bet is None
