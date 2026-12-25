"""The files `check` writes for the compiler (SPEC 6.4, 9.1 F51 to F56).

Each is pinned as text here, the demo's in full: these are the forms the
IDE's own files were seen to have, and a line of difference is a unit the
compiler refuses, or takes, for a reason that is not in the text.
"""
import pytest

from smcint.check import generate, literals
from smcint.check.errors import Unwritten
from smcint.check.names import Names
from smcint.sync import content
from smcint.sync.content import Member, Type, Unit, Variable
from smcint.sync.snapshot import Snapshot
from tests.projects import DEMO, open_project

NAMES = Names(["E_Mode", "ST_Motor", "U_Word", "Demo\\Drive\\FB_Motor",
               "Demo\\Math\\FC_Clamp"])
HEAD = ("VAR\r\n    _dmmy : BOOL;\r\nEND_VAR\r\n"
        "__VAR_SYSTEM CONSTANT\r\n    P_On : BOOL;\r\n    P_Off : BOOL;\r\n"
        "    P_CY : BOOL;\r\n    P_First_RunMode : BOOL;\r\n"
        "    P_First_Run : BOOL;\r\n__END_VAR\r\n"
        "__VAR_SYSTEM\r\n    P_PRGER : BOOL;\r\n__END_VAR\r\n")
TAIL = ("END_INTERFACE\r\nMODULE NX\r\nTYPE\r\n"
        " _dummy4 : (_dummydummy4 := 4);\r\nEND_TYPE\r\nEND_MODULE\r\n\r\n")


@pytest.fixture(scope="module")
def demo():
    """The demo's units, by name."""
    return {item.unit: item.content
            for item in Snapshot(open_project(DEMO)).items}


def unit(keyword=content.FUNCTION_BLOCK, name="FB", returns=None,
         namespace="", using=(), variables=(), body="A := A;"):
    return Unit(keyword, name, returns, namespace, tuple(using),
                tuple(variables), body)


def test_a_body_file_wraps_the_text_in_the_unit_and_its_namespaces(demo):
    written = generate.body(demo["Demo\\Math\\FC_Clamp"], "LV_1", NAMES,
                            "LV_1.cxil2")

    assert written.text == (
        "{INCLUDE<LV_1.cxil2>}\r\n"
        "MODULE NX END_MODULE {USING<\\\\NX>}\r\n"
        "MODULE Demo\r\n"
        "    MODULE Math\r\n"
        "FUNCTION {a<_n_o_t_d_i_v_i_d_e_d_!_>} FC_Clamp : REAL\r\n"
        "    IMP LV_1;\r\n"
        "\r\n"
        "{BEGIN<ST>}\r\n"
        "IF Value < Low THEN\r\n"
        "    FC_Clamp := Low;\r\n"
        "ELSIF Value > High THEN\r\n"
        "    FC_Clamp := High;\r\n"
        "ELSE\r\n"
        "    FC_Clamp := Value;\r\n"
        "END_IF;\r\n"
        "{END<ST>}\r\n"
        "END_FUNCTION\r\n"
        "    END_MODULE\r\n"
        "END_MODULE\r\n")
    assert written.first == 9


def test_a_namespace_a_unit_imports_is_declared_empty_and_then_used(demo):
    written = generate.body(demo["PRG_Demo"], "LV_1", NAMES, "LV_1.cxil2")

    assert written.text.split("\r\n")[1:4] == [
        "MODULE Demo   MODULE Drive   END_MODULE END_MODULE "
        "MODULE NX END_MODULE {USING<\\\\Demo\\Drive>}",
        "{USING<\\\\NX>}",
        "PROGRAM {a<_n_o_t_d_i_v_i_d_e_d_!_>} PRG_Demo"]
    assert written.first == 8


def test_two_imported_namespaces_share_the_one_line():
    written = generate.body(unit(using=["A\\B", "C"]), "LV_1", NAMES, "x")

    assert written.text.split("\r\n")[1] == (
        "MODULE A   MODULE B   END_MODULE END_MODULE MODULE C   END_MODULE "
        "MODULE NX END_MODULE {USING<\\\\A\\B>}{USING<\\\\C>}")


def test_blank_lines_before_the_text_move_its_first_line_down(demo):
    plain = generate.body(demo["PRG_Demo"], "LV_1", NAMES, "x")
    moved = generate.body(demo["PRG_Demo"], "LV_1", NAMES, "x", pad=40)

    assert moved.first == plain.first + 40
    assert moved.text.replace("\r\n" * 41, "\r\n") == plain.text


def test_a_text_with_unix_line_ends_is_as_many_lines_for_the_compiler():
    written = generate.body(unit(body="A := 1;\nB := 2;"), "LV_1", NAMES, "x")

    assert "{BEGIN<ST>}\r\nA := 1;\r\nB := 2;\r\n{END<ST>}" in written.text


def test_the_declaration_file_orders_variables_as_the_ide_does(demo):
    written = generate.declaration(demo["Demo\\Drive\\FB_Motor"], "LV_1",
                                   NAMES, "Units.cxip")

    assert written.text == (
        "{IMPORT<Units.cxip>}\r\n"
        "MODULE NX END_MODULE {USING<\\\\NX>}\r\n"
        "INTERFACE LV_1\r\n" + HEAD +
        "VAR_INPUT\r\n    Enable : BOOL;\r\n    Speed : REAL;\r\nEND_VAR\r\n"
        "VAR_OUTPUT\r\n    Running : BOOL;\r\n    Actual : REAL;\r\n"
        "END_VAR\r\n"
        "VAR_IN_OUT\r\n    Data : \\\\ST_Motor;\r\nEND_VAR\r\n"
        "VAR RETAIN\r\n    Starts : DINT;\r\nEND_VAR\r\n"
        "VAR CONSTANT\r\n    StartDelay : TIME := T#500ms;\r\n"
        "    MaxSpeed : REAL := REAL#100.0;\r\nEND_VAR\r\n"
        "VAR\r\n    StartTimer : TON;\r\n    LastEnable : BOOL;\r\n"
        "END_VAR\r\n" + TAIL)
    assert written.lines[18] == "Enable" and written.lines[32] == "StartDelay"


def test_external_variables_come_first_and_carry_no_initial_value(demo):
    written = generate.declaration(demo["PRG_Demo"], "LV_1", NAMES, "U")

    assert written.text.split("\r\n")[16:27] == [
        "VAR_EXTERNAL", "    g_Mode : \\\\E_Mode;",
        "    g_Motor : \\\\ST_Motor;", "    g_Enable : BOOL;",
        "    g_Speed : REAL;", "END_VAR",
        "VAR", "    Motor1 : \\\\Demo\\Drive\\FB_Motor;", "    計數 : DINT;",
        "END_VAR", "END_INTERFACE"]


def test_constant_external_variables_come_before_the_others():
    written = generate.declaration(unit(variables=[
        Variable("a", "INT", "VAR_EXTERNAL"),
        Variable("b", "INT", "VAR_EXTERNAL", constant=True)]), "LV", NAMES,
        "U")

    assert written.text.split("\r\n")[16:22] == [
        "VAR_EXTERNAL CONSTANT", "    b : INT;", "END_VAR",
        "VAR_EXTERNAL", "    a : INT;", "END_VAR"]


def test_en_and_eno_are_declared_in_neither_file(demo):
    clamp = demo["Demo\\Math\\FC_Clamp"]
    assert {"EN", "ENO"} <= {variable.name for variable in clamp.variables}

    declared = generate.declaration(clamp, "LV_1", NAMES, "U").text
    signature = generate.signature(clamp, NAMES)

    for written in (declared, signature):
        assert "EN :" not in written and "ENO :" not in written
        assert "Value : REAL;" in written


def test_a_signature_is_the_pins_inside_the_namespaces(demo):
    assert generate.signature(demo["Demo\\Drive\\FB_Motor"], NAMES) == (
        "MODULE NX END_MODULE {USING<\\\\NX>}\r\n"
        "MODULE Demo\r\n"
        "    MODULE Drive\r\n"
        "\r\n"
        "FUNCTION_BLOCK {a<_n_o_t_d_i_v_i_d_e_d_!_>} FB_Motor\r\n"
        "    VAR_INPUT\r\n"
        "        Enable : BOOL;\r\n"
        "        Speed : REAL;\r\n"
        "    END_VAR\r\n"
        "    VAR_OUTPUT\r\n"
        "        Running : BOOL;\r\n"
        "        Actual : REAL;\r\n"
        "    END_VAR\r\n"
        "    VAR_IN_OUT\r\n"
        "        Data : \\\\ST_Motor;\r\n"
        "    END_VAR\r\n"
        "END_FUNCTION_BLOCK\r\n"
        "    END_MODULE\r\n"
        "END_MODULE\r\n"
        "\r\n")


def test_an_edge_on_an_input_follows_its_type():
    said = unit(variables=[Variable("Go", "BOOL", "VAR_INPUT",
                                    edge="rising"),
                           Variable("Stop", "BOOL", "VAR_INPUT",
                                    edge="falling")])

    assert "Go : BOOL R_EDGE;" in generate.signature(said, NAMES)
    assert "Stop : BOOL F_EDGE;" in generate.declaration(
        said, "LV", NAMES, "U").text


def test_the_demo_s_types_are_listed_by_kind():
    types = (
        Type("E_Mode", content.ENUM, base="DINT", members=(
            Member("Idle", value="0"), Member("Run", value="1"),
            Member("Fault", value="2"))),
        Type("ST_Motor", content.STRUCT, members=(
            Member("Speed", "REAL"), Member("Running", "BOOL"))),
        Type("U_Word", content.UNION, members=(
            Member("Raw", "WORD"), Member("Low", "BYTE"))))

    written = generate.types_file(types, NAMES, ["{IMPORT<lib.cxip>}"])

    assert written.text == (
        "{IMPORT<lib.cxip>}\r\n"
        "MODULE NX END_MODULE {USING<\\\\NX>}\r\n"
        "    TYPE\r\n"
        "        E_Mode : (Idle := 0,Run := 1,Fault := 2);\r\n"
        "    END_TYPE\r\n"
        "    TYPE\r\n"
        "        U_Word : UNION\r\n"
        "            Raw : WORD;\r\n"
        "            Low : BYTE;\r\n"
        "        END_UNION;\r\n"
        "    END_TYPE\r\n"
        "    TYPE\r\n"
        "        ST_Motor : STRUCT\r\n"
        "            Speed : REAL;\r\n"
        "            Running : BOOL;\r\n"
        "        END_STRUCT;\r\n"
        "    END_TYPE\r\n")
    assert written.lines[4] == ("E_Mode", None)
    assert written.lines[14] == ("ST_Motor", "Speed")


def structure(name, *member_types, namespace=""):
    return Type(name, content.STRUCT, namespace=namespace, members=tuple(
        Member("m%d" % at, type_) for at, type_ in enumerate(member_types)))


def test_structures_are_listed_last_first_and_a_part_before_its_whole():
    types = (structure("A", "INT"), structure("B", "A"),
             structure("C", "INT"), structure("D", "INT"))

    assert [type_.name for type_ in generate.in_order(types)] == [
        "A", "D", "C", "B"]


def test_a_structure_waits_for_every_type_it_is_made_of():
    types = (structure("A", "ARRAY[0..3] OF B"), structure("B", "C"),
             structure("C", "INT"))

    assert [type_.name for type_ in generate.in_order(types)] == [
        "C", "B", "A"]


def test_types_that_follow_each_other_in_a_namespace_share_a_block():
    types = (structure("A", "INT", namespace="N\\M"),
             structure("B", "INT", namespace="N\\M"),
             structure("C", "INT", namespace="N"),
             structure("D", "INT"))

    written = generate.types_file(types, Names(()), [])

    assert [row for row in written.text.split("\r\n")
            if "m0" not in row and "STRUCT" not in row] == [
        "MODULE NX END_MODULE {USING<\\\\NX>}",
        "    TYPE", "    END_TYPE",
        "    MODULE N", "        TYPE", "        END_TYPE",
        "        MODULE M", "            TYPE", "            END_TYPE",
        "        END_MODULE", "    END_MODULE", ""]


def test_a_project_with_no_data_type_gets_a_placeholder():
    assert generate.types_file((), Names(()), []).text == (
        "MODULE NX END_MODULE {USING<\\\\NX>}\r\n"
        "TYPE\r\n"
        "    _dummyStruct : STRUCT\r\n"
        "        _dummyBool : BOOL;\r\n"
        "    END_STRUCT;\r\n"
        "END_TYPE\r\n")


def test_units_are_ordered_so_that_pins_follow_what_they_are_instances_of():
    user = unit(name="User", variables=[Variable("x", "Used", "VAR_INPUT")])
    used = unit(name="Used")
    other = unit(name="Other", variables=[Variable("x", "Used", "VAR")])

    ordered = generate.users_last([(user, 1), (other, 2), (used, 3)],
                                  Names(["User", "Used", "Other"]))

    assert [pair[1] for pair in ordered] == [2, 3, 1]


@pytest.mark.parametrize("type_text, written", [
    ("ST_Motor", "\\\\ST_Motor"), ("st_motor", "\\\\st_motor"),
    ("Demo\\Drive\\FB_Motor", "\\\\Demo\\Drive\\FB_Motor"),
    ("FB_Motor", "FB_Motor"), ("TON", "TON"), ("STRING[16]", "STRING[16]"),
    ("ARRAY[0..9] OF  INT", "ARRAY[0..9] OF INT"),
    ("ARRAY[0..5,0..3] OF ST_Motor", "ARRAY[0..5,0..3] OF \\\\ST_Motor"),
    ("ARRAY[*] OF U_Word", "ARRAY[*] OF \\\\U_Word"),
])
def test_a_type_of_the_project_s_own_is_written_from_the_root(type_text,
                                                             written):
    assert NAMES.written(type_text) == written


@pytest.mark.parametrize("one, other, same", [
    ("REAL", "real", True), ("REAL", "LREAL", False),
    ("ARRAY[0..5, 0..3] OF INT", "ARRAY[0..5,0..3] OF  int", True),
    ("ARRAY[0..5] OF INT", "ARRAY[0..6] OF INT", False),
    ("ARRAY[0..5] OF INT", "INT", False),
    ("ST_Motor", "\\\\ST_Motor", True),
    ("Demo\\Drive\\FB_Motor", "FB_Motor", True),
    ("Demo\\Drive\\FB_Motor", "Other\\FB_Motor", False),
    ("FB_Motor", "B_Motor", False),
])
def test_two_spellings_of_a_type_are_one_type(one, other, same):
    assert NAMES.same(one, other) is same
    assert NAMES.same(other, one) is same


def test_a_pin_named_without_its_namespace_is_not_written():
    said = unit(variables=[Variable("x", "FB_Motor", "VAR_INPUT")])

    with pytest.raises(Unwritten, match="FB_Motor is named without"):
        generate.signature(said, NAMES)


def test_a_function_that_returns_a_type_of_the_project_s_is_not_written():
    said = unit(keyword=content.FUNCTION, returns="ST_Motor")

    with pytest.raises(Unwritten, match="returns ST_Motor"):
        generate.signature(said, NAMES)


def test_a_variable_with_an_address_is_not_written():
    said = unit(variables=[Variable("x", "BOOL", "VAR", address="%W0.0")])

    with pytest.raises(Unwritten, match="x has an address"):
        generate.declaration(said, "LV", NAMES, "U")


def test_an_instruction_with_two_versions_goes_by_the_name_seen():
    said = unit(variables=[Variable("x", "MC_GearIn", "VAR"),
                           Variable("y", "ARRAY[0..1] OF mc_gearin", "VAR")])

    written = generate.declaration(said, "LV", NAMES, "U",
                                   {"mc_gearin": "MC_GearIn2"}).text

    assert "    x : MC_GearIn2;\r\n" in written
    assert "    y : ARRAY[0..1] OF MC_GearIn2;\r\n" in written


def test_an_instruction_with_two_versions_and_no_name_seen_is_not_written():
    said = unit(variables=[Variable("x", "CIPSend", "VAR")])

    with pytest.raises(Unwritten, match="x is a CIPSend"):
        generate.declaration(said, "LV", NAMES, "U", {"cipsend": None})


@pytest.mark.parametrize("value, type_text, written", [
    ("100.0", "REAL", "REAL#100.0"), ("100", "LREAL", "LREAL#100"),
    ("1", "UINT", "UINT#1"), ("True", "BOOL", "BOOL#True"),
    ("16#FF", "BYTE", "BYTE#16#FF"), ("UINT#502", "UINT", "UINT#502"),
    ("3s", "TIME", "TIME#3s"), ("T#500ms", "TIME", "T#500ms"),
    ("'a, b'", "STRING[16]", "'a, b'"), ("_ESTABLISHED", "_eSTATE",
                                         "_ESTABLISHED"),
    ("Run", "E_Mode", "Run"), ("D#2026-01-01", "DATE", "D#2026-01-01"),
    ("[0, 1]", "ARRAY[0..1] OF UINT", "[UINT#0, UINT#1]"),
    ("[3(16#FF),16#00]", "ARRAY[0..3] OF BYTE",
     "[3(BYTE#16#FF), BYTE#16#00]"),
    ("['a,b', 'c']", "ARRAY[0..1] OF STRING[4]", "['a,b', 'c']"),
])
def test_an_initial_value_says_its_type_as_the_compiler_wants(
        value, type_text, written):
    assert literals.typed(value, type_text) == written


@pytest.mark.parametrize("value, type_text", [
    ("2026-01-01", "DATE"), ("5", "ARRAY[0..1] OF INT"),
])
def test_an_initial_value_in_a_form_not_seen_is_not_written(value,
                                                            type_text):
    with pytest.raises(Unwritten):
        literals.typed(value, type_text)


MOTOR = Type("ST_Motor", content.STRUCT, members=(
    Member("Speed", "REAL"), Member("Running", "BOOL"),
    Member("Mode", "E_Mode")))
AXIS = Type("ST_Axis", content.STRUCT, namespace="Demo\\Drive", members=(
    Member("Name", "STRING[8]"), Member("Motors", "ARRAY[0..2] OF ST_Motor"),
    Member("Limits", "ARRAY[0..1] OF DINT")))
WORD = Type("U_Word", content.UNION, members=(
    Member("Raw", "WORD"), Member("Low", "BYTE")))
STRUCTURES = literals.Structures((MOTOR, AXIS, WORD))


@pytest.mark.parametrize("value, type_text, written", [
    ("(Speed := 1.5, Running := False, Mode := Run)", "ST_Motor",
     "(Speed := REAL#1.5, Running := BOOL#False, Mode := Run)"),
    ("(mode := Idle, speed := 0, running := TRUE)", "\\\\ST_Motor",
     "(mode := Idle, speed := REAL#0, running := BOOL#TRUE)"),
    ("[2((Speed := 1, Running := True, Mode := Run))]",
     "ARRAY[0..1] OF ST_Motor",
     "[2((Speed := REAL#1, Running := BOOL#True, Mode := Run))]"),
    ("(Name := 'a, (b)', Limits := [0, 10], Motors := [(Speed := 1, "
     "Running := True, Mode := Run), 2((Speed := 2, Running := False, "
     "Mode := Idle))])", "Demo\\Drive\\ST_Axis",
     "(Name := 'a, (b)', Limits := [DINT#0, DINT#10], Motors := [(Speed := "
     "REAL#1, Running := BOOL#True, Mode := Run), 2((Speed := REAL#2, "
     "Running := BOOL#False, Mode := Idle))])"),
])
def test_a_structure_s_value_gives_each_member_by_its_type(value, type_text,
                                                           written):
    assert literals.typed(value, type_text, STRUCTURES) == written


@pytest.mark.parametrize("value, type_text, reason", [
    ("(Speed := 1.0, Running := True)", "ST_Motor", "does not name each"),
    ("(Speed := 1.0, Running := True, Mode := Run, Speed := 2.0)",
     "ST_Motor", "does not name each"),
    ("(Speed := 1.0, Running := True, Fast := True)", "ST_Motor",
     "does not name each"),
    ("(1.0, True, Run)", "ST_Motor", "no member's name and value"),
    ("(Raw := 1)", "U_Word", "not seen to take that for a union"),
    ("(Speed := 1.0)", "ST_Nowhere", "names no one data type"),
])
def test_a_structure_s_value_not_seen_to_compile_is_not_written(
        value, type_text, reason):
    with pytest.raises(Unwritten, match=reason):
        literals.typed(value, type_text, STRUCTURES)


@pytest.mark.parametrize("namespaces", [("M", "N"), ("", "N")])
def test_a_structure_named_alike_in_two_namespaces_is_not_guessed(
        namespaces):
    twins = literals.Structures([Type(
        "ST_Motor", content.STRUCT, namespace=namespace,
        members=MOTOR.members) for namespace in namespaces])
    value = "(Speed := 1, Running := True, Mode := Run)"

    assert literals.typed(value, "N\\ST_Motor", twins).startswith(
        "(Speed := REAL#1")
    with pytest.raises(Unwritten, match="names no one data type"):
        literals.typed(value, "ST_Motor", twins)


def test_a_declaration_writes_a_structure_s_initial_value():
    said = unit(variables=[Variable(
        "m", "ST_Motor", "VAR",
        initial="(Speed := 1, Running := True, Mode := Run)")])

    assert ("    m : \\\\ST_Motor := (Speed := REAL#1, Running := BOOL#True, "
            "Mode := Run);") in generate.declaration(
                said, "LV", NAMES, "U", structures=STRUCTURES).text
