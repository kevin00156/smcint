"""From content to payload: the way back from reading (SPEC D4, D5, 6.2).

Two things hold it to the IDE. What reading read from a payload, written
again, is that payload byte for byte, for every fixture; and a table made
from nothing is the one the IDE's own import made for the same unit
(tests/fixtures/README.md). The rest is what happens to one line or one
type when the text changes it.
"""
import os

import pytest

from smcint.project import datatypes, units, variables
from smcint.sync import content, reading, writing
from smcint.sync.content import Member, Type, Variable
from smcint.sync.snapshot import DATA_TYPES, GLOBAL_VARIABLES, Snapshot
from tests import built
from tests.projects import ROOT, every_fixture, open_project

FUNCTION_BLOCK = "StructuredTextFunctionBlock"
FUNCTION = "StructuredTextFunction"
PROGRAM = "StructuredText"
GROUPS = ("+GN=VAR\tGVT=DefaultGroup\r\n"
          "+GN=VAR_INPUT\tGA=InputOutput\tGVT=EdgeInputOutputGroup\r\n%s"
          "+GN=VAR_EXTERNAL\tGA=External\tGVT=ExternalGroup\r\n")


def decoded(text):
    return variables.decode(text.encode("utf-8"))


def block_table(*rows):
    """A function block's table with these `++` rows among its pins."""
    return decoded("[SLWD version=1.0]\r\n_EN=Variables\r\n" + GROUPS
                   % "".join("++" + row + "\r\n" for row in rows))


def unit(*declared, keyword=content.FUNCTION_BLOCK, returns=None):
    return content.Unit(keyword=keyword, name="U", returns=returns,
                        namespace="", using=(), variables=tuple(declared),
                        body="")


def rows(table):
    return ["\t".join("%s=%s" % cell for cell in line.cells)
            for line in table.variables()]


def text(table):
    return variables.encode(table, variables.MAGIC).decode("utf-8")


def types_payload(*types):
    return [datatypes.TypeNode({"Name": ""}, list(types))]


def node(name, kind, *members, initial="", channel="", controller="false",
         offsets=""):
    """A type or a member as a payload holds one."""
    return datatypes.TypeNode({
        "Name": name, "BaseType": kind, "InitialValue": initial,
        "OffsetChannel": channel, "IsControllerDefinedType": controller,
        "OffsetType": offsets}, list(members))


def synced(path):
    """Every synced thing of a fixture: its kind, content and entities."""
    project = open_project(path)
    entities = {entity.id: entity for entity in project.top.walk()}
    return project, [(item, [entities[source] for source in item.sources])
                     for item in Snapshot(project).items]


@every_fixture
def test_a_table_written_from_what_was_read_is_the_bytes_it_was(path):
    project, items = synced(path)
    for item, sources in items:
        if item.kind == DATA_TYPES:
            continue
        entity = sources[0] if item.kind == GLOBAL_VARIABLES \
            else units.Unit(item.kind, sources[0]).tables[0]
        payload = project.payload(entity)
        table = writing.global_table(item.content, variables.decode(payload)) \
            if item.kind == GLOBAL_VARIABLES else writing.unit_table(
                item.content, entity.subtype, variables.decode(payload))

        assert variables.encode(table, payload) == payload, item.unit


@every_fixture
def test_types_written_from_what_was_read_are_the_bytes_they_were(path):
    project, items = synced(path)
    for item, sources in items:
        for entity in sources if item.kind == DATA_TYPES else ():
            payload = project.payload(entity)
            said = reading.data_types(project, [entity]).types

            assert datatypes.encode(writing.types(
                said, datatypes.decode(payload)), payload) == payload


@pytest.mark.parametrize("state, name", [
    ("ide-imported.smc2", "FC_Twice"), ("ide-added.smc2", "PRG_Second"),
    ("ide-added.smc2", "Demo\\Math\\FC_Half"),
    ("ide-added.smc2", "Demo\\Drive\\FB_Latch")])
def test_a_table_made_from_nothing_is_the_one_the_ide_made(state, name):
    project, items = synced(os.path.join(ROOT, "demo", state))
    item, sources = next(found for found in items if found[0].unit == name)
    (entity,) = units.Unit(item.kind, sources[0]).tables

    made = writing.unit_table(item.content, entity.subtype)

    assert variables.encode(made, variables.MAGIC) == project.payload(entity)


def test_a_line_keeps_what_the_text_does_not_carry_by_name():
    original = block_table(
        "D=BOOL\tN=Go\tID=7\tOrd=0\tG=VAR_INPUT\tEC=<x/>\tAOE=1")

    table = writing.unit_table(unit(Variable(
        "GO", "INT", "VAR_INPUT", comment="now a number")), FUNCTION_BLOCK,
        original)

    assert rows(table) == ["D=INT\tN=GO\tID=7\tOrd=0\tG=VAR_INPUT\t"
                           "Com=now a number\tEC=<x/>\tAOE=1"]


def test_a_variable_under_another_name_is_a_new_one_and_keeps_nothing():
    original = block_table("D=BOOL\tN=Go\tID=7\tOrd=0\tG=VAR_INPUT")

    table = writing.unit_table(unit(Variable("Start", "BOOL", "VAR_INPUT")),
                               FUNCTION_BLOCK, original)

    assert rows(table) == ["D=BOOL\tN=Start\tOrd=0\tG=VAR_INPUT"]


def test_every_field_the_text_carries_is_set_and_cleared_again():
    full = Variable("V", "INT", "VAR_INPUT", retain=True, address="%W1",
                    initial="5", comment="c", publish="input", edge="falling")
    first = writing.unit_table(unit(full), FUNCTION_BLOCK, block_table())

    assert rows(first) == ["D=INT\tN=V\tAT=%W1\tIV=5\tR=1\t"
                           "NTP=PublicationInput\tE=DownDirection\tOrd=0\t"
                           "G=VAR_INPUT\tCom=c"]
    assert rows(writing.unit_table(
        unit(Variable("V", "INT", "VAR", constant=True)), FUNCTION_BLOCK,
        first)) == ["D=INT\tN=V\tConst=1\tG=VAR"]


def test_a_word_no_pragma_has_a_value_for_is_written_as_it_stands():
    table = writing.unit_table(unit(Variable(
        "V", "BOOL", "VAR_INPUT", edge="Sideways")), FUNCTION_BLOCK)

    assert "E=Sideways" in rows(table)[0]


def test_the_pins_are_numbered_in_the_order_of_the_text_and_nothing_else_is():
    table = writing.unit_table(unit(
        Variable("Q", "BOOL", "VAR_OUTPUT"), Variable("Inner", "INT", "VAR"),
        Variable("A", "BOOL", "VAR_INPUT"), Variable("D", "INT", "VAR_IN_OUT"),
        Variable("G", "INT", "VAR_EXTERNAL")), FUNCTION_BLOCK)

    assert text(table) == (
        "[SLWD version=1.0]\r\n_EN=Variables\r\n"
        "+GN=VAR\tGVT=DefaultGroup\r\n++D=INT\tN=Inner\tG=VAR\r\n"
        "+GN=VAR_INPUT\tGA=InputOutput\tGVT=EdgeInputOutputGroup\r\n"
        "++D=BOOL\tN=Q\tOrd=0\tG=VAR_OUTPUT\r\n"
        "++D=BOOL\tN=A\tOrd=1\tG=VAR_INPUT\r\n"
        "++D=INT\tN=D\tOrd=2\tG=VAR_IN_OUT\r\n"
        "+GN=VAR_EXTERNAL\tGA=External\tGVT=ExternalGroup\r\n"
        "++D=INT\tN=G\tG=VAR_EXTERNAL\r\n")


def test_a_pin_that_becomes_an_internal_variable_loses_its_number():
    original = block_table("D=BOOL\tN=Go\tOrd=3\tG=VAR_INPUT")

    table = writing.unit_table(unit(Variable("Go", "BOOL", "VAR")),
                               FUNCTION_BLOCK, original)

    assert rows(table) == ["D=BOOL\tN=Go\tG=VAR"]


def test_a_number_the_ide_gave_an_internal_variable_is_the_project_s():
    original = decoded("[SLWD version=1.0]\r\n_EN=Variables\r\n"
                       "+GN=VAR\tGVT=DefaultGroup\r\n"
                       "++D=INT\tN=Inner\tOrd=4\tG=VAR\r\n")

    table = writing.unit_table(unit(Variable("Inner", "DINT", "VAR")),
                               PROGRAM, original)

    assert rows(table) == ["D=DINT\tN=Inner\tOrd=4\tG=VAR"]


def test_a_variable_the_text_no_longer_has_is_gone():
    original = block_table("D=BOOL\tN=Go\tOrd=0\tG=VAR_INPUT",
                           "D=BOOL\tN=Stop\tOrd=1\tG=VAR_INPUT")

    table = writing.unit_table(unit(Variable("Stop", "BOOL", "VAR_INPUT")),
                               FUNCTION_BLOCK, original)

    assert rows(table) == ["D=BOOL\tN=Stop\tOrd=0\tG=VAR_INPUT"]


def test_a_new_function_s_enable_pins_are_the_read_only_ones_the_ide_makes():
    table = writing.unit_table(unit(
        Variable("EN", "BOOL", "VAR_INPUT"),
        Variable("ENO", "BOOL", "VAR_OUTPUT"),
        Variable("EN2", "BOOL", "VAR_INPUT"),
        keyword=content.FUNCTION, returns="REAL"), FUNCTION)

    assert rows(table) == [
        "D=BOOL\tN=EN\tOrd=0\tRO=1\tG=VAR_INPUT",
        "D=BOOL\tN=ENO\tOrd=1\tRO=1\tG=VAR_OUTPUT",
        "D=BOOL\tN=EN2\tOrd=2\tG=VAR_INPUT", "D=REAL\tN=U\tG=RETURN"]


def test_a_function_block_s_pin_of_that_name_is_an_ordinary_pin():
    table = writing.unit_table(unit(Variable("EN", "BOOL", "VAR_INPUT")),
                               FUNCTION_BLOCK)

    assert rows(table) == ["D=BOOL\tN=EN\tOrd=0\tG=VAR_INPUT"]


def test_the_return_row_follows_the_text_and_keeps_its_comment():
    original = decoded(built.TABLE_HEAD + "+GN=RETURN\tGA=Return\t"
                       "GVT=ReturnGroup\r\n++D=REAL\tN=Old\tG=RETURN\t"
                       "Com=the result\r\n")

    table = writing.unit_table(unit(keyword=content.FUNCTION, returns="INT"),
                               FUNCTION, original)

    assert rows(table) == ["D=INT\tN=U\tG=RETURN\tCom=the result"]


def test_a_section_the_table_has_no_group_line_for_gets_one():
    original = decoded(built.TABLE_HEAD + "++D=INT\tN=Inner\tG=VAR\r\n")

    table = writing.unit_table(unit(
        Variable("Inner", "INT", "VAR"), Variable("G", "INT", "VAR_EXTERNAL"),
        keyword=content.PROGRAM), PROGRAM, original)

    assert text(table) == (
        built.TABLE_HEAD + "++D=INT\tN=Inner\tG=VAR\r\n"
        "+GN=VAR_EXTERNAL\tGA=External\tGVT=ExternalGroup\r\n"
        "++D=INT\tN=G\tG=VAR_EXTERNAL\r\n")


def test_a_group_nobody_asked_for_is_not_added_to_a_table_that_is_there():
    original = decoded(built.TABLE_HEAD + "++D=INT\tN=Inner\tG=VAR\r\n")

    table = writing.unit_table(unit(Variable("Inner", "DINT", "VAR"),
                                    keyword=content.PROGRAM), PROGRAM,
                               original)

    assert text(table) == built.TABLE_HEAD + "++D=DINT\tN=Inner\tG=VAR\r\n"


def test_a_line_that_is_neither_group_nor_variable_stays_where_it_is():
    original = decoded(built.TABLE_HEAD + "?unknown=1\r\n"
                       "++D=INT\tN=Inner\tG=VAR\r\n")

    table = writing.unit_table(unit(keyword=content.PROGRAM), PROGRAM,
                               original)

    assert text(table) == built.TABLE_HEAD + "?unknown=1\r\n"


@pytest.mark.parametrize("section", ["VAR_INPUT", "VAR_TEMP", "RETURN"])
def test_a_section_this_kind_of_unit_has_no_group_for_is_refused(section):
    with pytest.raises(writing.Unwritable, match="V is in a %s section"
                       % section):
        writing.unit_table(unit(Variable("V", "INT", section),
                                keyword=content.PROGRAM), PROGRAM)


def test_a_table_of_a_kind_with_no_known_groups_is_refused():
    with pytest.raises(writing.Unwritable, match="LadderFunctionBlock"):
        writing.unit_table(unit(), "LadderFunctionBlock")


def global_table(*rows):
    return decoded("[SLWD version=1.0]\r\n_EN=Variables\r\n"
                   "+GN=VAR_GLOBAL\tGVT=GlobalNamespaceGroup\r\n"
                   + "".join("++" + row + "\r\n" for row in rows))


AXIS = "D=_sAXIS_REF\tN=X\tAT=MC://_MC_AX[0]\tRO=1\tConst=1\tG=VAR_GLOBAL"
AXIS_SAID = Variable("X", "_sAXIS_REF", "VAR_GLOBAL", constant=True,
                     address="MC://_MC_AX[0]")


def test_global_variables_are_written_under_their_one_group():
    table = writing.global_table(content.Globals((
        AXIS_SAID, Variable("g", "INT", "VAR_GLOBAL", retain=True,
                            publish="only"))), global_table(AXIS))

    assert rows(table) == [AXIS, "D=INT\tN=g\tR=1\tNTP=PublicationOnly\t"
                           "G=VAR_GLOBAL"]


@pytest.mark.parametrize("said", [
    (), (Variable("X", "_sAXIS_REF", "VAR_GLOBAL", constant=True),)])
def test_a_variable_the_ide_keeps_for_itself_is_not_changed_or_removed(said):
    with pytest.raises(writing.Unwritable, match="X is a variable the IDE"):
        writing.global_table(content.Globals(said), global_table(AXIS))


def test_a_new_structure_is_laid_out_as_the_ide_lays_one_out():
    (folder,) = writing.types([Type("S", content.STRUCT, comment="c", members=(
        Member("A", type="INT", comment="first"),))], types_payload())

    (made,) = folder.children
    assert made.attributes == {
        "Name": "S", "BaseType": "STRUCT", "ArrayType": "", "Length": "",
        "InitialValue": "", "EnumValue": "", "Comment": "c",
        "OffsetChannel": "", "OffsetBit": "",
        "IsControllerDefinedType": "false", "Order": "0", "OffsetType": "NJ"}
    assert made.children[0].attributes == dict(
        made.attributes, Name="A", BaseType="INT", Comment="first",
        OffsetType="")


def test_an_enumeration_s_names_repeat_the_type_it_is_stored_as():
    (folder,) = writing.types([Type("E", content.ENUM, base="DINT", members=(
        Member("Off", value="0"), Member("On", value="1", comment="go")))],
        types_payload())

    assert [(member.get("Name"), member.get("BaseType"),
             member.get("EnumValue"), member.get("Comment"))
            for member in folder.children[0].children] \
        == [("Off", "DINT", "0", ""), ("On", "DINT", "1", "go")]
    assert folder.children[0].get("OffsetType") == ""


def test_a_type_and_a_member_keep_what_the_text_does_not_carry_by_name():
    original = types_payload(node(
        "S", "STRUCT", node("A", "INT", channel="4"), node("B", "INT"),
        offsets="User"))

    (folder,) = writing.types([Type("s", content.STRUCT, members=(
        Member("B", type="DINT"), Member("a", type="INT")))], original)

    (made,) = folder.children
    assert (made.get("Name"), made.get("OffsetType")) == ("s", "User")
    assert [(member.get("Name"), member.get("BaseType"),
             member.get("OffsetChannel")) for member in made.children] \
        == [("B", "DINT", ""), ("a", "INT", "4")]


def test_a_type_that_became_another_kind_of_type_keeps_nothing():
    original = types_payload(node("T", "STRUCT", node("A", "INT"),
                                  offsets="User"))

    (folder,) = writing.types([Type("T", content.UNION, members=(
        Member("A", type="INT"),))], original)

    assert folder.children[0].get("OffsetType") == ""


def test_types_keep_their_place_new_ones_follow_and_dropped_ones_go():
    original = types_payload(
        node("A", "STRUCT"), node("_sys", "STRUCT", controller="true"),
        node("B", "STRUCT"))

    (folder,) = writing.types([Type("New", content.UNION),
                               Type("B", content.STRUCT)], original)

    assert [child.get("Name") for child in folder.children] \
        == ["_sys", "B", "New"]


def test_a_member_that_is_an_array_is_refused_by_name():
    with pytest.raises(writing.Unwritable, match="member A of S is an array"):
        writing.types([Type("S", content.STRUCT, members=(
            Member("A", type="ARRAY[0..3] OF INT"),))], types_payload())


def test_a_member_s_initial_value_is_never_put_in():
    with pytest.raises(writing.Unwritable, match="take ':= 5' out"):
        writing.types([Type("S", content.STRUCT, members=(
            Member("A", type="INT", initial="5"),))], types_payload())


@pytest.mark.parametrize("initial, written", [("5", "5"), (None, "")])
def test_an_initial_value_the_project_holds_may_stay_or_go(initial, written):
    original = types_payload(node("S", "STRUCT",
                                  node("A", "INT", initial="5")))

    (folder,) = writing.types([Type("S", content.STRUCT, members=(
        Member("A", type="INT", initial=initial),))], original)

    assert folder.children[0].children[0].get("InitialValue") == written


def test_an_enumeration_that_does_not_say_its_type_is_refused():
    with pytest.raises(writing.Unwritable, match="stored as"):
        writing.types([Type("E", content.ENUM, members=(
            Member("Off", value="0"),))], types_payload())


def test_a_payload_that_is_not_one_folder_of_types_is_refused():
    with pytest.raises(writing.Unwritable, match="2 folders"):
        writing.types([], types_payload() + types_payload())
