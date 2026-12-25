"""The file made from the demo project says what the demo's source said.

tests/fixtures/demo/demo-source.xml went into the project through the IDE's
own import (tests/fixtures/README.md). A file made from that project with
nothing from a text tree in between has to declare what the source declared,
in the source's own shape: that shape is the one the IDE is known to take.

Both files are read as trees that keep every element, every attribute and the
order of the children (tests/xmltree.py). Three things are evened out before
they are compared, each for the reason given at its function there: who made
a unit and when, the numbers on the pins, and the global variables the base
project brought along.
"""
import pytest

from smcint.sync.snapshot import Snapshot
from tests import xmltree
from tests.projects import DEMO, DEMO_SOURCE, open_project
from tests.whole import tree, whole


def source():
    with open(DEMO_SOURCE, "rb") as handle:
        return xmltree.parse(handle.read())


def comparable(root):
    return xmltree.rewrite(xmltree.rewrite(root, xmltree.without_unit_info),
                           xmltree.with_pins_ranked)


SOURCE = source()
MADE = tree(open_project(DEMO))
NAMED = sorted(xmltree.declared(SOURCE))


def test_the_source_declares_what_the_readme_says_it_does():
    assert NAMED == [
        ("DataTypeDecl", "E_Mode"), ("DataTypeDecl", "ST_Motor"),
        ("DataTypeDecl", "U_Word"),
        ("Function", "Demo\\Math\\FC_Clamp"),
        ("FunctionBlock", "Demo\\Drive\\FB_Motor"), ("Program", "PRG_Demo")]
    assert len(xmltree.global_variables(SOURCE)) == 6


def test_the_file_is_the_same_bytes_every_time():
    assert whole(open_project(DEMO)) == whole(open_project(DEMO))


def test_every_synced_unit_of_the_project_is_in_the_file():
    synced = {item.unit for item in Snapshot(open_project(DEMO)).items
              if item.kind in ("program", "function_block", "function")}

    assert {name for tag, name in xmltree.declared(MADE)
            if tag in xmltree.UNITS} == synced


@pytest.mark.parametrize("which", NAMED, ids=lambda which: which[1])
def test_each_type_and_unit_is_declared_as_the_source_declares_it(which):
    """Members and enumerators; namespace, imports and return type; every
    variable with its list, its place, type, initial value and comment; and
    the body, line for line."""
    made = xmltree.declared(comparable(MADE))
    declared = xmltree.declared(comparable(SOURCE))

    assert made[which] == declared[which]


def test_types_units_and_namespaces_nest_and_follow_as_in_the_source():
    assert comparable(MADE).find("Types") \
        == comparable(SOURCE).find("Types")


def test_the_sources_global_variables_are_declared_as_it_declares_them():
    """Type, initial value, RETAIN, CONSTANT and comment, list by list."""
    names = {variable.get("name")
             for _list, variable in xmltree.global_variables(SOURCE)}

    made = xmltree.rewrite(MADE, xmltree.with_only(names))

    assert made.find("Instances") == SOURCE.find("Instances")


def test_the_frame_has_the_elements_and_attributes_of_the_sources_frame():
    def frame(root):
        return [(node.tag, [name for name, _value in node.attributes])
                for node in (root.find("FileHeader"),
                             root.find("ContentHeader"),
                             root.find("ContentHeader/AddDataInfo/Info"))]

    assert MADE.attributes == SOURCE.attributes
    assert frame(MADE) == frame(SOURCE)
    assert MADE.find("ContentHeader/AddDataInfo/Info") \
        == SOURCE.find("ContentHeader/AddDataInfo/Info")


def test_the_pins_are_numbered_as_the_project_lays_them_out():
    """The source numbered ENO last; the IDE put it second (see
    `xmltree.with_pins_ranked`), and the file says what the project says."""
    clamp = xmltree.declared(MADE)["Function", "Demo\\Math\\FC_Clamp"]

    numbers = {pin.get("name"): pin.get(xmltree.ORDER)
               for pin in clamp.walk() if pin.tag == "Variable"}

    assert numbers == {"EN": "0", "ENO": "1", "Value": "2", "Low": "3",
                       "High": "4"}


def test_a_unit_says_when_the_project_says_it_was_made():
    program = xmltree.declared(MADE)["Program", "PRG_Demo"]

    info = program.find("AddData/Data/smcext:PouInfo")

    assert info.attributes == (("creationDateTime", "2026-11-29T17:17:53"),)


def test_the_file_has_the_layout_of_the_source_down_to_the_bytes():
    """One whole declaration, cut out of each file, is the same bytes."""
    with open(DEMO_SOURCE, "rb") as handle:
        written = handle.read()
    made = whole(open_project(DEMO))
    start, end = b'      <DataTypeDecl name="E_Mode">', b"</DataTypeDecl>\n"

    def cut(data):
        return data[data.index(start):data.index(end) + len(end)]

    assert made.startswith(written[:written.index(b"<FileHeader")])
    assert cut(made) == cut(written)
