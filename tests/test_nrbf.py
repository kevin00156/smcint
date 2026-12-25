"""The reader of .NET binary serialisation (smcint/project/nrbf.py).

It is written from the published format and is the only way into the EtherCAT
configuration, so it is tried on streams written from the same document by
hand (tests/serialised.py), and on the real one of every fixture.
"""
import pytest

from smcint.project import nrbf
from smcint.project.errors import CodecError
from tests import serialised
from tests.projects import every_fixture, open_project
from tests.serialised import NULL, another, enumeration, instance, library, \
    nulls, numbers, objects, octets, reference, stream, text


def test_members_come_back_under_their_names_in_their_order():
    root = nrbf.parse(stream(1, instance(1, "Shop.Line, Made", [
        ("Name", "Feeder"), ("Speed", 1500), ("Enabled", True),
        ("Nothing", NULL)])))

    assert root.cls == "Shop.Line, Made"
    assert root.short == "Line"
    assert list(root.members.items()) == [
        ("Name", "Feeder"), ("Speed", 1500), ("Enabled", True),
        ("Nothing", None)]


def test_an_object_inside_another_is_read_where_it_stands():
    root = nrbf.parse(stream(1, instance(1, "Outer", [
        ("Mode", enumeration("Outer+Modes", 2)), ("After", 7)])))

    assert root.get("Mode").short == "Outer+Modes"
    assert root.get("Mode").members == {"value__": 2}
    assert root.get("After") == 7


def test_a_reference_is_followed_also_to_what_comes_later():
    root = nrbf.parse(stream(
        1, instance(1, "Pair", [("First", reference(5)),
                                ("Second", reference(5)),
                                ("Label", reference(6))]),
        instance(5, "Leaf", [("Value", 3)]), text("late", identity=6)))

    assert root.get("First") is root.get("Second")
    assert root.get("First").members == {"Value": 3}
    assert root.get("Label") == "late"


def test_a_member_that_refers_stands_where_the_stream_gives_it():
    root = nrbf.parse(stream(
        1, instance(1, "Slave", [("Name", "E002"), ("Group", reference(6)),
                                 ("Address", 2)]),
        text("Mce", identity=6)))

    assert list(root.members.items()) == [
        ("Name", "E002"), ("Group", "Mce"), ("Address", 2)]


def test_a_second_instance_of_a_class_is_read_by_the_first_ones_members():
    root = nrbf.parse(stream(1, instance(1, "List", [
        ("A", instance(2, "Item", [("Name", "one"), ("Size", 1)])),
        ("B", another(3, like=2) + text("two") + b"\x02\x00\x00\x00")])))

    assert root.get("B").cls == "Item"
    assert root.get("B").members == {"Name": "two", "Size": 2}


def test_arrays_of_numbers_of_bytes_and_of_objects():
    root = nrbf.parse(stream(1, instance(1, "Holder", [
        ("Counts", numbers(2, [3, -1, 70000])),
        ("Raw", octets(3, b"\x00\xff\x10")),
        ("Things", objects(4, 5, text("a"), nulls(3), text("b")))])))

    assert root.get("Counts") == [3, -1, 70000]
    assert root.get("Raw") == b"\x00\xff\x10"
    assert root.get("Things") == ["a", None, None, None, "b"]


def test_a_class_name_is_shortened_past_its_type_arguments():
    made = nrbf.Instance("System.Collections.Generic.List`1[[Shop.Item, "
                         "Made, Version=1.0.0.0]]")

    assert made.short == "List`1"


def test_an_assembly_named_inside_an_object_takes_no_members_place():
    root = nrbf.parse(stream(1, instance(1, "Outer", [
        ("Inner", library(3, "Other, Version=1.0.0.0")
         + instance(2, "In", [("Size", 5)])),
        ("After", 7)])))

    assert root.get("Inner").members == {"Size": 5}
    assert root.get("After") == 7


def test_objects_nested_very_deep_are_read_without_recursing():
    """A chain of two thousand objects, each inside the one before."""
    chain = NULL
    for identity in range(3000, 999, -1):
        chain = instance(identity, "Link", [("Next", chain)])
    root = nrbf.parse(stream(1000, chain))

    depth = 0
    while root is not None:
        root, depth = root.get("Next"), depth + 1
    assert depth == 2001


@pytest.mark.parametrize("broken, said", [
    (b"", None),
    (stream(1, instance(1, "Cut", [("Name", "x"), ("Size", 1)]))[:-8],
     "byte"),
    (stream(1, b"\x63"), "record of type 99"),
    (stream(1, instance(1, "Lost", [("To", reference(9))])), "object 9"),
    (stream(1, b"\x0f" + b"\x02\x00\x00\x00" + b"\xff\xff\xff\x7f\x08"),
     "array of 2147483647 elements"),
    (stream(1, instance(1, "Open", [("Inner", serialised.END)])),
     "ends inside an object"),
])
def test_a_stream_that_is_not_one_is_refused_and_not_guessed_at(broken, said):
    if said is None:
        assert nrbf.parse(broken) is None
        return
    with pytest.raises(CodecError, match=said):
        nrbf.parse(broken)


@every_fixture
def test_every_fixtures_ethercat_configuration_reads(path):
    project = open_project(path)
    found = [entity for entity in project.top.walk()
             if entity.type == "NexEcatConfiguration"
             and entity.subtype == "EcatConfigurationSubstance"]

    assert len(found) == 1
    root = nrbf.parse(project.container.read(found[0].id + ".dat"))
    assert root.short == "EcatConfigurationModel"
    assert root.get("Device0").short == "EcatMaster"
