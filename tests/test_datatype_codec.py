"""The data type codec returns the bytes it was given (SPEC 8.2).

Writing data types into a project is still a bet (SPEC 9.2 B4). What is
settled here is the half that does not depend on it: the writer reproduces
every payload the fixtures hold, so when the bet is tried, a rejected project
is the IDE's answer about the content and not about the spelling.
"""
import pytest

from smcint.project import datatypes
from smcint.project.errors import CodecError
from tests.projects import DEMO, FIXTURES, every_fixture, payloads

HEAD = '<?xml version="1.0" encoding="utf-8"?>\r\n<data Version="1">'


def payload(*lines, head=HEAD, mark=b"\xef\xbb\xbf"):
    return mark + "\r\n".join((head,) + lines + ("</data>",)).encode("utf-8")


FOLDER = payload(
    '  <DataType Name="Types" BaseType="" Comment="">',
    '    <DataType Name="Pair" BaseType="STRUCT" Comment="a &amp; b">',
    '      <DataType Name="A" BaseType="INT" Comment="tab&#x9;here" />',
    '      <DataType Name="B" BaseType="STRING[4]" Comment="&quot;q&quot;" />',
    '    </DataType>',
    '  </DataType>')


@every_fixture
def test_every_payload_comes_back_byte_for_byte(path):
    for data in payloads(path, "DataType"):
        assert datatypes.encode(datatypes.decode(data), data) == data


def test_the_fixtures_hold_payloads_to_check():
    assert sum(len(payloads(path, "DataType")) for path in FIXTURES) >= 5


def test_the_demo_holds_the_types_its_source_declares():
    (folder,) = datatypes.decode(payloads(DEMO, "DataType")[0])
    by_name = {node.get("Name"): node for node in folder.children}

    assert by_name["E_Mode"].get("BaseType") == "ENUM"
    assert [(member.get("Name"), member.get("EnumValue"))
            for member in by_name["E_Mode"].children] \
        == [("Idle", "0"), ("Run", "1"), ("Fault", "2")]
    assert by_name["ST_Motor"].get("BaseType") == "STRUCT"
    assert by_name["U_Word"].get("BaseType") == "UNION"


def test_escaped_attribute_values_decode_and_come_back():
    (folder,) = datatypes.decode(FOLDER)
    first, second = folder.children[0].children

    assert folder.children[0].get("Comment") == "a & b"
    assert first.get("Comment") == "tab\there"
    assert second.get("Comment") == '"q"'
    assert datatypes.encode([folder], FOLDER) == FOLDER


def test_an_edit_is_written_inside_the_original_framing():
    plain = payload('  <DataType Name="Types" BaseType="" />',
                    head='<?xml version="1.0" encoding="utf-8"?>\r\n<data>',
                    mark=b"")
    (folder,) = datatypes.decode(plain)
    folder.children.append(datatypes.TypeNode({"Name": "New",
                                               "BaseType": "STRUCT"}))

    assert datatypes.encode([folder], plain) == payload(
        '  <DataType Name="Types" BaseType="">',
        '    <DataType Name="New" BaseType="STRUCT" />',
        '  </DataType>',
        head='<?xml version="1.0" encoding="utf-8"?>\r\n<data>', mark=b"")


def test_a_payload_that_is_not_xml_is_refused():
    with pytest.raises(CodecError):
        datatypes.decode(b"[SLWD version=1.0]\r\n")


def test_an_element_that_is_not_a_data_type_is_refused():
    with pytest.raises(CodecError, match="Other"):
        datatypes.decode(payload("  <Other />"))


def test_an_original_framed_some_other_way_is_not_written_over():
    odd = b'<data Version="1"><DataType Name="Types" /></data>'

    with pytest.raises(CodecError, match="does not start"):
        datatypes.encode(datatypes.decode(odd), odd)
