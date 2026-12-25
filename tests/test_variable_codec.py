"""The variable table codec loses nothing it does not understand (SPEC D4).

The line format's key list is whatever the IDE writes, and it has grown
between versions. The model is the lines themselves for that reason, and the
tests below are the ones that would fail if it ever became a list of known
fields instead.
"""
import pytest

from smcint.project import variables
from smcint.project.errors import CodecError
from tests.projects import FIXTURES, every_fixture, payloads

TABLE = ("[SLWD version=1.0]\r\n_EN=Variables\r\n"
         "+GN=VAR\tGVT=DefaultGroup\r\n"
         "++D=BOOL\tN=Run\tG=VAR\tCom=start request\r\n"
         "++D=REAL\tN=Speed\tIV=1.5\tR=1\tG=VAR\r\n"
         "+GN=VAR_EXTERNAL\tGA=External\tGVT=ExternalGroup\r\n"
         ).encode("utf-8")

# The XML form, built here because no fixture holds one
# (tests/fixtures/README.md).
XML_TABLE = b"""<?xml version="1.0" encoding="utf-8"?>
<data>
  <VariableGroup Name="VAR" Attribute="" ViewType="DefaultGroup">
    <Variable DataTypeName="TON" Name="Timer" Address="" Length="" Retained="true" InitialValue="" Comment="delay" NetworkPublication="NoPublication" IsReadOnlyNetwork="false" Edge="NoEdge" Id="" Order="" IsControllerVariable="false" IsReadOnly="false" IsConstant="false" Group="VAR" IsAddedInOnlineEdit="false" InitialValueArrayLength="" />
  </VariableGroup>
  <VariableGroup Name="VAR_INPUT" Attribute="InputOutput" ViewType="EdgeInputOutputGroup">
    <Variable DataTypeName="BOOL" Name="Start" Address="" Length="" Retained="false" InitialValue="FALSE" Comment="" NetworkPublication="NoPublication" IsReadOnlyNetwork="false" Edge="UpDirection" Id="" Order="0" IsControllerVariable="false" IsReadOnly="false" IsConstant="false" Group="VAR_INPUT" IsAddedInOnlineEdit="false" InitialValueArrayLength="" />
  </VariableGroup>
</data>"""


def line_tables(path):
    return [data for data in payloads(path, "Variables")
            if variables.is_line_format(data)]


@every_fixture
def test_every_line_table_comes_back_byte_for_byte(path):
    for data in line_tables(path):
        assert variables.encode(variables.decode(data), data) == data


def test_the_fixtures_hold_tables_to_check():
    assert sum(len(line_tables(path)) for path in FIXTURES) >= 17


@every_fixture
def test_every_variable_has_a_name_a_type_and_a_section(path):
    for data in line_tables(path):
        for line in variables.decode(data).variables():
            assert line.get(variables.NAME)
            assert line.get(variables.TYPE)
            assert line.get(variables.SECTION)


def test_a_variable_line_is_read_by_key():
    run, speed = variables.decode(TABLE).variables()

    assert run.get(variables.NAME) == "Run"
    assert run.get(variables.COMMENT) == "start request"
    assert run.get(variables.INITIAL) is None
    assert speed.get(variables.INITIAL) == "1.5"
    assert speed.get(variables.RETAIN) == variables.SET


def test_a_key_nobody_has_seen_goes_through_untouched():
    data = TABLE.replace(b"\tR=1\t", b"\tR=1\tZZ=new\tBare\t")

    table = variables.decode(data)

    assert table.variables()[1].get("ZZ") == "new"
    assert variables.encode(table, data) == data


def test_a_value_may_hold_an_equals_sign():
    data = TABLE.replace(b"Com=start request",
                         b'EC=<ECs><EC EK="A.B" C="x" /></ECs>')

    table = variables.decode(data)

    assert table.variables()[0].get("EC") == '<ECs><EC EK="A.B" C="x" /></ECs>'
    assert variables.encode(table, data) == data


def test_a_line_that_is_neither_group_nor_variable_is_kept_in_place():
    data = TABLE + b"_EN=Extra\tKey=0f8fad5b-d9cb-469f-a165-70867728950e\r\n"

    assert variables.encode(variables.decode(data), data) == data


def test_the_xml_form_reads_into_the_same_model():
    timer, start = variables.decode(XML_TABLE).variables()

    assert timer.get(variables.NAME) == "Timer"
    assert timer.get(variables.TYPE) == "TON"
    assert timer.get(variables.RETAIN) == variables.SET
    assert timer.get(variables.COMMENT) == "delay"
    assert timer.get(variables.SECTION) == "VAR"
    assert timer.get(variables.EDGE) is None
    assert timer.get(variables.INITIAL) is None
    assert start.get(variables.RETAIN) is None
    assert start.get(variables.EDGE) == "UpDirection"
    assert start.get(variables.INITIAL) == "FALSE"
    assert start.get("Ord") == "0"
    assert start.get(variables.PUBLISH) is None


def test_an_xml_attribute_with_no_key_is_kept_under_its_own_name():
    timer = variables.decode(XML_TABLE).variables()[0]

    assert timer.get("IsControllerVariable") == "false"


def test_the_xml_form_is_not_written():
    with pytest.raises(CodecError, match="XML form"):
        variables.encode(variables.decode(XML_TABLE), XML_TABLE)


def test_a_payload_in_neither_form_is_refused():
    with pytest.raises(CodecError):
        variables.decode(b'{"not": "a table"}')
