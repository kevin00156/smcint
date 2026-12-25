"""Which fields of a payload reach the text, and under what words.

SPEC 6.2 splits a variable's fields in two: the ones the text carries, and
the ones the IDE keeps for itself. The second group must not reach the text,
or the IDE rewriting one of them (SPEC 9.1 F8) would show up as a difference.
"""
import pytest

from smcint.project import units
from smcint.sync import reading
from smcint.sync.content import Member, Type, Variable
from smcint.sync.snapshot import Snapshot
from tests import built
from tests.built import entity, program_root, unit
from tests.test_variable_codec import XML_TABLE

TYPE_ROWS = """
    <DataType Name="ST_Axis" BaseType="STRUCT" Comment="one axis" IsControllerDefinedType="false" OffsetType="NJ">
      <DataType Name="Pos" BaseType="LREAL" InitialValue="1.5" EnumValue="" Comment="position" IsControllerDefinedType="false" />
    </DataType>
    <DataType Name="_sVENDOR" BaseType="STRUCT" Comment="" IsControllerDefinedType="true">
      <DataType Name="A" BaseType="INT" Comment="" IsControllerDefinedType="true" />
    </DataType>"""


def the_unit(described):
    """The content of the one unit of a controller holding only it."""
    project = built.project(program_root("Device", "C", [described]))
    (found,) = Snapshot(project).items
    return found.content


def with_types(*payloads):
    data = [entity("DataType", "", "t%d" % number, payload=payload,
                   **attributes)
            for number, (payload, attributes) in enumerate(payloads)]
    project = built.project(program_root("Device", "C", data=data))
    return Snapshot(project)


def test_a_variable_carries_the_fields_the_text_has_words_for():
    main = the_unit(unit("Program", "Main", [
        "D=BOOL\tN=Lamp\tAT=%W0.01\tIV=TRUE\tR=1\tNTP=PublicationOutput"
        "\tG=VAR\tCom=ready"]))

    assert main.variables == (Variable(
        "Lamp", "BOOL", "VAR", retain=True, address="%W0.01",
        initial="TRUE", comment="ready", publish="output"),)


@pytest.mark.parametrize("stored, word", [
    ("PublicationOnly", "only"), ("PublicationInput", "input"),
    ("PublicationOutput", "output"), ("SomethingNew", "SomethingNew")])
def test_network_publication_is_a_pragma_word(stored, word):
    main = the_unit(unit("Program", "Main",
                         ["D=BOOL\tN=X\tNTP=%s\tG=VAR" % stored]))

    assert main.variables[0].publish == word


@pytest.mark.parametrize("stored, word", [
    ("UpDirection", "rising"), ("DownDirection", "falling")])
def test_an_edge_is_a_pragma_word(stored, word):
    block = the_unit(unit("FunctionBlock", "FB",
                          ["D=BOOL\tN=Go\tOrd=0\tE=%s\tG=VAR_INPUT" % stored]))

    assert block.variables == (Variable("Go", "BOOL", "VAR_INPUT",
                                        edge=word),)


def test_what_the_ide_keeps_for_itself_does_not_reach_the_text():
    plain = the_unit(unit("Program", "Main", ["D=INT\tN=X\tG=VAR"]))
    kept = the_unit(unit("Program", "Main", [
        "D=INT\tN=X\tID=0f8fad5b\tOrd=3\tRO=1\tG=VAR\tAOE=1"
        '\tEC=<ECs><EC EK="A" C="c" /></ECs>\tNew=1']))

    assert kept == plain


def test_a_functions_return_row_is_its_header_and_not_a_variable():
    scale = the_unit(unit("Function", "Scale", [
        "D=REAL\tN=In\tOrd=0\tG=VAR_INPUT", "D=LREAL\tN=Scale\tG=RETURN"]))

    assert scale.returns == "LREAL"
    assert scale.variables == (Variable("In", "REAL", "VAR_INPUT"),)


def test_a_unit_with_the_xml_form_of_a_table_is_read_the_same_way():
    described = unit("FunctionBlock", "FB")
    described["children"][0]["payload"] = XML_TABLE.decode("utf-8")

    assert the_unit(described).variables == (
        Variable("Timer", "TON", "VAR", retain=True, comment="delay"),
        Variable("Start", "BOOL", "VAR_INPUT", initial="FALSE",
                 edge="rising"))


def test_user_types_are_read_and_controller_types_are_left_out():
    snapshot = with_types((built.TYPES % TYPE_ROWS, {}))

    (item,) = snapshot.items
    assert item.path == "Data/Data Types.st"
    assert item.content.types == (Type(
        "ST_Axis", "STRUCT", comment="one axis", members=(
            Member("Pos", type="LREAL", initial="1.5", comment="position"),)),)


def test_each_data_type_entity_brings_its_namespace():
    one = built.TYPES % '\r\n    <DataType Name="A" BaseType="UNION" />'
    two = built.TYPES % '\r\n    <DataType Name="B" BaseType="ENUM" />'

    snapshot = with_types((one, {}), (two, {"namespace": "Line\\Types"}))

    assert snapshot.items[0].content.types == (
        Type("A", "UNION"), Type("B", "ENUM", namespace="Line\\Types"))
    assert "//% smcint.namespace=Line\\Types\r\nTYPE B :\r\n" \
        in snapshot.items[0].text


@pytest.mark.parametrize("rows, detail", [
    ('<DataType Name="Alias" BaseType="INT" />', "Alias is a INT"),
    ('<DataType Name="S" BaseType="STRUCT"><DataType Name="In" '
     'BaseType="STRUCT"><DataType Name="X" BaseType="INT" /></DataType>'
     '</DataType>', "member In"),
    ('<DataType Name="E" BaseType="ENUM"><DataType Name="A" BaseType="INT" />'
     '<DataType Name="B" BaseType="DINT" /></DataType>', "not all of one"),
])
def test_a_type_with_no_text_form_takes_the_file_out_by_name(rows, detail):
    snapshot = with_types((built.TYPES % rows, {}))

    assert snapshot.not_synced == [{"unit": "Data Types",
                                    "kind": "data_types",
                                    "reason": "unknown_kind"}]
    assert detail in snapshot.warnings[0]


def test_a_payload_that_is_missing_is_said_so():
    described = unit("Program", "Main")
    described["children"][1]["payload"] = None
    project = built.project(program_root("Device", "C", [described]))
    (found,) = units.program_roots(project.top)[0].units

    with pytest.raises(reading.Unreadable, match="no payload"):
        reading.unit(project, found)
