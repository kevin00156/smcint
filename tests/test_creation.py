"""A new unit's nodes and payloads are the ones the IDE makes (SPEC 6.1).

The IDE's own are in `ide-added.smc2`: a program, a function and a function
block that its import created (tests/fixtures/README.md).
"""
import itertools
import os
from datetime import datetime

import pytest

from smcint.project import creation, units
from smcint.project.indexedit import MOMENT
from tests import built
from tests.built import entity, program_root
from tests.projects import DEMO, ROOT, open_project

ADDED = os.path.join(ROOT, "demo", "ide-added.smc2")
LADDER_ONLY = os.path.join(ROOT, "teaching", "苗中_三小時.smc2")
NOW = datetime(2026, 1, 2, 3, 4, 5)
THEIRS = {units.PROGRAM: "PRG_Second", units.FUNCTION: "FC_Half",
          units.FUNCTION_BLOCK: "FB_Latch"}


def counter():
    numbers = itertools.count(1)
    return lambda: "id-%d" % next(numbers)


def made(kind, attributes=()):
    return creation.unit(kind, "New", "New {A}", attributes, ("t", "b"),
                         NOW, counter())


def the_ide_s(kind):
    project = open_project(ADDED)
    return project, next(node for node in project.top.walk()
                         if node.name == THEIRS[kind])


def shape(node):
    return (node.type, node.subtype, node.attributes.get("version"),
            sorted(node.attributes), [shape(child) for child in node.children])


def node_shape(node):
    said = dict(node.attributes)
    return (said["type"], said["subtype"], said["version"], sorted(said),
            [node_shape(child) for child in node.children])


@pytest.mark.parametrize("kind", list(THEIRS))
def test_a_unit_has_the_nodes_the_ide_s_import_gave_one(kind):
    _project, theirs = the_ide_s(kind)
    extra = [(name, theirs.attributes[name])
             for name in ("namespace", "usingNamespaces")
             if name in theirs.attributes]

    assert node_shape(made(kind, extra).node) == shape(theirs)


@pytest.mark.parametrize("kind", list(THEIRS))
def test_the_attributes_stand_in_the_order_the_ide_writes_them(kind):
    _project, theirs = the_ide_s(kind)
    extra = [(name, theirs.attributes[name])
             for name in ("namespace", "usingNamespaces")
             if name in theirs.attributes]

    assert [name for name, _value in made(kind, extra).node.attributes] \
        == list(theirs.attributes)


def test_a_program_comes_with_the_debug_setting_the_ide_gives_one():
    project, theirs = the_ide_s(units.PROGRAM)
    unit = made(units.PROGRAM)

    (setting,) = theirs.child("DebugProgramSetting")
    assert list(unit.payloads.values()) == [project.payload(setting)]
    assert dict(unit.node.children[0].attributes)["id"] in unit.payloads


@pytest.mark.parametrize("kind", [units.FUNCTION, units.FUNCTION_BLOCK])
def test_no_other_kind_comes_with_a_payload_of_its_own(kind):
    assert made(kind).payloads == {}


def test_the_table_and_the_body_are_the_nodes_it_says_they_are():
    unit = made(units.FUNCTION)
    by_id = {dict(node.attributes)["id"]: dict(node.attributes)["type"]
             for node in unit.node.children}

    assert (by_id[unit.table], by_id[unit.body]) == ("Variables", "PouBody")


def test_every_node_has_an_id_and_a_tracking_id_nothing_else_has():
    def ids(node):
        said = dict(node.attributes)
        yield from (said["id"], said["trackingId"])
        for child in node.children:
            yield from ids(child)

    found = list(ids(made(units.FUNCTION_BLOCK).node))

    assert len(found) == len(set(found)) == 14


def test_the_unit_is_dated_now_and_called_what_the_tree_is_to_show():
    said = dict(made(units.FUNCTION).node.attributes)

    assert said["dateCreated"] == said["dateLastModified"] \
        == NOW.strftime(MOMENT) == "01/02/2026 03:04:05"
    assert (said["name"], said["DN"]) == ("New", "New {A}")


def test_a_new_body_is_the_payload_the_ide_writes_for_that_text():
    project, theirs = the_ide_s(units.FUNCTION)
    (body,) = units.Unit(units.FUNCTION, theirs).bodies

    assert creation.body_of("Scale := REAL#0.5;\r\nFC_Half := Value * Scale;"
                            ) == project.payload(body)


def test_the_table_and_body_are_named_as_a_unit_of_the_project_has_them():
    assert creation.names_in(open_project(DEMO).top) == ("變數", "程式體")


def test_a_project_with_ladder_only_names_the_table_and_not_the_body():
    assert creation.names_in(open_project(LADDER_ONLY).top) \
        == ("變數", creation.BODY_NAME)


def test_a_project_with_no_unit_gets_plain_names():
    empty = built.project(program_root("Device", "C", data=[
        entity("Variables", "Global", "g", payload=built.table())]))

    assert creation.names_in(empty.top) \
        == (creation.TABLE_NAME, creation.BODY_NAME)
