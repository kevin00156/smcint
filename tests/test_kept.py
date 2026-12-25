"""What the project holds of a unit that the text does not say (SPEC D5).

These are the fields an import through the IDE has to put into its file so
that they are still there afterwards. The fixtures hold a unit comment and
little else of the kind, so the rest is tried on projects built in memory.
"""
import pytest

from smcint.sync import kept, reading
from smcint.sync.snapshot import Snapshot
from tests import built
from tests.built import entity, program_root, unit
from tests.projects import DEMO, open_project

ELEMENTS = ('EC=<ECs><EC EK="[0]" C="first &amp; best" />'
            '<EC EK="Motor.Speed" C="rpm" /></ECs>')
TYPE_ROWS = """
    <DataType Name="ST_Word" BaseType="STRUCT" IsControllerDefinedType="false" OffsetType="User">
      <DataType Name="Low" BaseType="BOOL" OffsetChannel="0" OffsetBit="3" />
      <DataType Name="High" BaseType="INT" OffsetChannel="2" OffsetBit="" />
      <DataType Name="Free" BaseType="INT" OffsetChannel="" OffsetBit="" />
    </DataType>
    <DataType Name="ST_Plain" BaseType="STRUCT" IsControllerDefinedType="false" OffsetType="NJ">
      <DataType Name="A" BaseType="INT" />
    </DataType>
    <DataType Name="_sVENDOR" BaseType="STRUCT" IsControllerDefinedType="true" OffsetType="NJ" />"""


def items(*units, data=()):
    project = built.project(program_root("Device", "C", units, data))
    return {item.unit: item for item in Snapshot(project).items}


def test_the_demo_units_keep_their_comment_and_the_day_they_were_made():
    found = {item.unit: item.kept()
             for item in Snapshot(open_project(DEMO)).items}

    motor = found["Demo\\Drive\\FB_Motor"]
    assert motor.comment == "starts a motor after a delay and limits its speed"
    assert motor.created == "2026-11-29T17:17:53"
    assert (motor.author, motor.version, motor.variables) == (None, None, {})


def test_a_units_properties_are_read_off_its_index_entity():
    found = items(unit("FunctionBlock", "FB", comment="mixes", author="kc",
                       label="1.2.0", dateCreated="03/09/2021 08:05:01"))

    assert found["FB"].kept() == kept.Unit(
        comment="mixes", author="kc", version="1.2.0",
        created="2021-03-09T08:05:01")


def test_a_unit_with_none_of_them_keeps_nothing():
    assert items(unit("Program", "Main"))["Main"].kept() == kept.Unit()


@pytest.mark.parametrize("written", ["2021-03-09 08:05", "yesterday", ""])
def test_a_date_in_a_form_not_seen_before_is_left_out(written):
    found = items(unit("Program", "Main", dateCreated=written))

    assert found["Main"].kept().created is None


def test_member_comments_are_kept_by_variable_name_in_their_order():
    found = items(unit("Program", "Main", [
        "D=ARRAY[0..1] OF ST\tN=Axes\tG=VAR\t" + ELEMENTS,
        "D=INT\tN=Plain\tG=VAR"]))

    assert found["Main"].kept().variables == {"Axes": kept.Variable(
        elements=(("[0]", "first & best"), ("Motor.Speed", "rpm")))}


def test_a_comment_on_a_functions_return_row_is_kept():
    found = items(unit("Function", "Scale", [
        "D=LREAL\tN=Scale\tG=RETURN\tCom=scaled value"]))

    assert found["Scale"].kept().result_comment == "scaled value"


def test_member_comments_that_do_not_read_are_refused_by_variable_name():
    found = items(unit("Program", "Main", ["D=INT\tN=X\tG=VAR\tEC=<ECs>"]))

    with pytest.raises(reading.Unreadable, match="member comments of X"):
        found["Main"].kept()


def test_global_variables_keep_theirs_by_name():
    found = items(data=[entity("Variables", "Global", "g", payload=built.table(
        "D=ST\tN=g_A\tG=VAR_GLOBAL\t" + ELEMENTS,
        "D=INT\tN=g_B\tG=VAR_GLOBAL"))])

    held = found["Global Variables"].kept()

    assert list(held) == ["g_A"]
    assert held["g_A"].elements[1] == ("Motor.Speed", "rpm")


def test_a_structure_keeps_how_its_members_are_laid_out():
    found = items(data=[
        entity("DataType", "", "t", payload=built.TYPES % TYPE_ROWS),
        entity("DataType", "", "n", namespace="Line\\Types",
               payload=built.TYPES % TYPE_ROWS)])

    held = found["Data Types"].kept()

    assert sorted(held) == ["Line\\Types\\ST_Plain", "Line\\Types\\ST_Word",
                            "ST_Plain", "ST_Word"]
    assert held["ST_Word"] == kept.Type(
        offset_type="User", offsets={"Low": "0.3", "High": "2"})
    assert held["ST_Plain"] == kept.Type(offset_type="NJ")
