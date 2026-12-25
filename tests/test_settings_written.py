"""Settings written back: an EtherCAT stream from its tokens
(smcint/project/nrbfrecords.py), an axis from its parameters
(smcint/project/settings.py).

Read and written unchanged, a payload is the bytes it was; that is
tried here on every fixture and on streams written by hand. Changed, it differs in the
one value and nowhere else.
"""
import dataclasses

import pytest

from smcint.project import ethercat, nrbf, nrbfrecords, settings
from smcint.project.errors import CodecError
from tests.projects import DEMO, every_fixture, open_project
from tests.serialised import NULL, enumeration, instance, nulls, numbers, \
    objects, octets, reference, stream, text


def _ethercat(project):
    return [project.container.read(entity.id + ".dat")
            for entity in project.top.walk()
            if entity.type == "NexEcatConfiguration"]


def _axes(project):
    return [project.payload(entity) for entity in project.top.walk()
            if entity.type == "AxisSettingEntity"]


@every_fixture
def test_every_fixtures_ethercat_payloads_are_written_as_they_were(path):
    payloads = _ethercat(open_project(path))

    assert payloads
    for data in payloads:
        tokens, rest = nrbfrecords.read(data)
        assert nrbfrecords.write(tokens, rest) == data


@pytest.mark.parametrize("data", [
    stream(1, instance(1, "Shop.Line, Made", [
        ("Name", "Feeder"), ("Speed", 1500), ("Enabled", True),
        ("Nothing", NULL)])),
    stream(1, instance(1, "Outer", [
        ("Mode", enumeration("Outer+Modes", 2)), ("Again", reference(1))])),
    stream(1, instance(1, "Holder", [
        ("Numbers", numbers(2, [1, -2, 70000])),
        ("Bytes", octets(3, b"\x00\xff")),
        ("Things", objects(4, 5, text("a", 5), NULL, nulls(2),
                           text("b", 6)))])),
])
def test_a_stream_written_by_hand_is_written_as_it_was(data):
    tokens, rest = nrbfrecords.read(data)

    assert nrbfrecords.write(tokens, rest) == data


def test_a_changed_member_is_the_one_difference():
    data = stream(1, instance(1, "Slave", [
        ("Discription", "Node1"), ("StationAddress", 1001), ("After", 7)]))
    tokens, rest = nrbfrecords.read(data)
    found = nrbfrecords.members(tokens)

    tokens = nrbfrecords.edited(tokens, {
        found[1, "StationAddress"]: 1002, found[1, "Discription"]: "Node one"})
    root = nrbf.parse(nrbfrecords.write(tokens, rest))

    assert root.members == {"Discription": "Node one",
                            "StationAddress": 1002, "After": 7}


def test_a_string_other_members_refer_to_is_not_changed():
    """Changing it would change the other slave's member too."""
    data = stream(1, instance(1, "Holder", [
        ("First", instance(2, "Slave", [("Profile", text("R88D", 3))])),
        ("Second", instance(4, "Slave", [("Profile", reference(3))]))]))
    tokens, _rest = nrbfrecords.read(data)
    profile = nrbfrecords.members(tokens)[2, "Profile"]

    assert (4, "Profile") not in nrbfrecords.members(tokens)
    with pytest.raises(CodecError, match="other members refer to"):
        nrbfrecords.edited(tokens, {profile: "R88E"})


def test_the_demos_slave_address_can_be_changed_alone():
    data = next(payload for payload in _ethercat(open_project(DEMO))
                if b"EcatSlave" in payload)
    tokens, rest = nrbfrecords.read(data)
    found = nrbfrecords.members(tokens)
    address = next(token for (_owner, key), token in found.items()
                   if key == "StationAddress")

    changed = nrbfrecords.write(nrbfrecords.edited(
        tokens, {address: address.fields[1] + 1}), rest)

    before, after = ethercat.slaves(data), ethercat.slaves(changed)
    assert len(changed) == len(data)
    assert [index for index, (one, other) in enumerate(zip(data, changed))
            if one != other]
    differ = [(name, one, other)
              for (name, nodes), (_same, again) in zip(before, after)
              for one, other in zip(nodes, again) if one != other]
    assert [(one.name, one.value, other.value)
            for _name, one, other in differ] == [
        ("StationAddress", str(address.fields[1]),
         str(address.fields[1] + 1))]


@every_fixture
def test_every_fixtures_axes_are_written_as_they_were(path):
    for data in _axes(open_project(path)):
        assert settings.axis_written(data, settings.axis(data)) == data


def test_a_changed_axis_parameter_is_the_one_difference():
    data = (b"\xef\xbb\xbf<?xml version=\"1.0\"?>\r\n<data>\r\n  <Scaling>\r\n"
            b"    <Gear>\r\n      <CurrentValue>1.50</CurrentValue>\r\n"
            b"      <DefaultValue>1</DefaultValue>\r\n    </Gear>\r\n"
            b"    <Unit>\r\n      <CurrentValue />\r\n    </Unit>\r\n"
            b"    <Odd />\r\n  </Scaling>\r\n</data>")
    groups = settings.axis(data)
    gear, unit, odd = groups[0].children
    assert odd.problem

    changed = settings.axis_written(data, (dataclasses.replace(
        groups[0], children=(dataclasses.replace(gear, value="2 & 3"),
                             dataclasses.replace(unit, value="mm"), odd)),))

    assert changed == data.replace(
        b"1.50", b"2 &amp; 3").replace(b"<CurrentValue />",
                                       b"<CurrentValue>mm</CurrentValue>")
    assert settings.axis(changed)[0].children[:2] == (
        dataclasses.replace(gear, value="2 & 3"),
        dataclasses.replace(unit, value="mm"))


@every_fixture
def test_every_value_of_every_fixtures_axes_is_one_it_may_have(path):
    """Asked with the default left out of the answer's way: a rule that
    refuses what the IDE itself wrote is a wrong rule."""
    for data in _axes(open_project(path)):
        for group in settings.axis(data):
            for one in group.children:
                assert one.problem or settings.misfit(
                    dataclasses.replace(one, default=""), one.value) is None


@pytest.mark.parametrize("held, default, options, value, why", [
    ("8388608", "10000", (), "83886O8", "is a number"),
    ("8388608", "10000", (), "", "is a number"),
    ("8388608", "10000", (), "\u0661", "is a number"),
    ("8388608", "10000", (), "nan", "is a number"),
    ("8388608", "10000", (), "-1.5E+3", None),
    ("", "0", (), "x", "is a number"),
    ("1", "", (), "", None),
    ("On", "Off", ("On", "Off"), "Banana", "is one of On, Off"),
    ("On", "Off", ("On", "Off"), "Off", None),
    ("True", "", (), "yes", "is True or False"),
    ("True", "", (), "False", None),
    ("t-a", "0", (), "t-b", None)])
def test_what_a_parameter_may_be_is_what_its_payload_says(
        held, default, options, value, why):
    parameter = settings.Node("P", held, default=default, options=options)

    assert settings.misfit(parameter, value) == why


def test_an_axis_given_other_parameters_than_it_has_is_refused():
    data = b"<data><G><P><CurrentValue>1</CurrentValue></P></G></data>"

    with pytest.raises(CodecError, match="1 parameters and 0"):
        settings.axis_written(data, (settings.Node("G"),))
