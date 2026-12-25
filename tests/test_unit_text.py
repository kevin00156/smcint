"""A unit file and the global variable file: SPEC 4.4 and 9.3, both ways.

The format is the user's data (SPEC D15). These tests are the format written
down a second time, on purpose: a change to the writer that the reader
happens to follow still fails here.
"""
import pytest

from smcint.sync import content, sttext
from smcint.sync.content import Variable
from smcint.sync.errors import TextError

CONVEYOR = content.Unit(
    keyword="FUNCTION_BLOCK", name="Conveyor", returns=None,
    namespace="Line\\Feed", using=("Line\\Math", "Tools"),
    variables=(
        Variable("Run", "BOOL", "VAR_INPUT", comment="start request",
                 edge="rising"),
        Variable("Speed", "REAL", "VAR_INPUT", initial="1.5"),
        Variable("Busy", "BOOL", "VAR_OUTPUT"),
        Variable("Count", "DINT", "VAR", retain=True),
        Variable("Limit", "DINT", "VAR", constant=True, initial="10"),
        Variable("Sys", "SysType", "VAR_EXTERNAL"),
    ),
    body="IF Run THEN\r\n    Count := Count + 1;\r\nEND_IF;")

CONVEYOR_TEXT = "\r\n".join([
    "//% smcint.namespace=Line\\Feed",
    "//% smcint.using=Line\\Math;Tools",
    "FUNCTION_BLOCK Conveyor",
    "VAR_INPUT",
    "    //% smcint.edge=rising",
    "    Run : BOOL; // start request",
    "    Speed : REAL := 1.5;",
    "END_VAR",
    "VAR_OUTPUT",
    "    Busy : BOOL;",
    "END_VAR",
    "VAR RETAIN",
    "    Count : DINT;",
    "END_VAR",
    "VAR CONSTANT",
    "    Limit : DINT := 10;",
    "END_VAR",
    "VAR_EXTERNAL",
    "    Sys : SysType;",
    "END_VAR",
    "// === IMPLEMENTATION ===",
    "IF Run THEN",
    "    Count := Count + 1;",
    "END_IF;"])

GLOBALS = content.Globals((
    Variable("Axis", "_sAXIS_REF", "VAR_GLOBAL", constant=True,
             address="MC://_MC_AX[0]"),
    Variable("Lamp", "BOOL", "VAR_GLOBAL", address="%W0.01", publish="only",
             comment="ready"),
    Variable("Port", "ARRAY[0..1] OF BYTE", "VAR_GLOBAL",
             address="ECAT://node#[3,1]/Port1 Input Data01"),
    Variable("Total", "DINT", "VAR_GLOBAL", retain=True),
))

GLOBALS_TEXT = "".join(line + "\r\n" for line in [
    "VAR_GLOBAL CONSTANT",
    "    Axis AT MC://_MC_AX[0] : _sAXIS_REF;",
    "END_VAR",
    "VAR_GLOBAL",
    "    //% smcint.publish=only",
    "    Lamp AT %W0.01 : BOOL; // ready",
    "    Port AT ECAT://node#[3,1]/Port1 Input Data01 : ARRAY[0..1] OF BYTE;",
    "END_VAR",
    "VAR_GLOBAL RETAIN",
    "    Total : DINT;",
    "END_VAR"])


def unit_text(*declaration, body=""):
    return "\n".join(declaration + (sttext.SEPARATOR, body))


def test_a_unit_is_written_as_the_spec_lays_it_out():
    assert sttext.render_unit(CONVEYOR) == CONVEYOR_TEXT


def test_a_unit_reads_back_as_what_was_written():
    assert sttext.parse_unit(CONVEYOR_TEXT) == CONVEYOR


def test_the_global_variables_are_sections_and_nothing_else():
    assert sttext.render_globals(GLOBALS) == GLOBALS_TEXT
    assert sttext.parse_globals(GLOBALS_TEXT) == GLOBALS


def test_a_function_names_its_return_type_on_the_first_line():
    scale = content.Unit("FUNCTION", "Scale", "ARRAY[0..3] OF REAL", "", (),
                         (), "Scale[0] := 1.0;")

    text = sttext.render_unit(scale)

    assert text.startswith("FUNCTION Scale : ARRAY[0..3] OF REAL\r\n")
    assert sttext.parse_unit(text) == scale


def test_a_section_comes_back_as_often_as_the_table_goes_back_to_it():
    pins = (Variable("EN", "BOOL", "VAR_INPUT"),
            Variable("ENO", "BOOL", "VAR_OUTPUT"),
            Variable("Value", "REAL", "VAR_INPUT"))
    unit = content.Unit("FUNCTION", "F", "REAL", "", (), pins, "")

    text = sttext.render_unit(unit)

    assert text.count("VAR_INPUT\r\n") == 2
    assert sttext.parse_unit(text).variables == pins


def test_the_body_is_written_byte_for_byte():
    body = "a := 1;\r\n\r\n\tb := '// === IMPLEMENTATION ===';  \r\n"
    unit = content.Unit("PROGRAM", "Main", None, "", (), (), body)

    text = sttext.render_unit(unit)

    assert text == "PROGRAM Main\r\n" + sttext.SEPARATOR + "\r\n" + body
    assert sttext.parse_unit(text).body == body


def test_a_file_saved_with_other_line_ends_is_the_same_unit():
    saved = "﻿" + CONVEYOR_TEXT.replace("\r\n", "\n")

    assert sttext.parse_unit(saved).differing(CONVEYOR) == []


def test_layout_inside_a_declaration_is_not_content():
    aligned = unit_text(
        "PROGRAM Main",
        "",
        "VAR",
        "\tRun:BOOL;                 // start request",
        "    Speed   :   REAL:=1.5 ;",
        "END_VAR",
        "")

    assert sttext.parse_unit(aligned).variables == (
        Variable("Run", "BOOL", "VAR", comment="start request"),
        Variable("Speed", "REAL", "VAR", initial="1.5"))


@pytest.mark.parametrize("initial", [
    "'a;b // c'", "'it$'s; here'", '"w;x"',
    "(A := 3, B := [5(16#FF)], C := 'x;y')", "[0, 1]", "T#500ms"])
def test_an_initial_value_may_hold_what_ends_a_declaration(initial):
    variable = Variable("V", "T", "VAR", initial=initial, comment="; // ;")
    text = sttext.render_globals(content.Globals((variable,)))

    assert sttext.parse_globals(text).variables == (variable,)


@pytest.mark.parametrize("comment", [" leading space", "tab\there",
                                     "ends in space ", "a // b", "://"])
def test_a_comment_reads_back_exactly(comment):
    variable = Variable("V", "INT", "VAR", comment=comment)
    text = sttext.render_globals(content.Globals((variable,)))

    assert sttext.parse_globals(text).variables == (variable,)


def test_an_empty_comment_is_no_comment():
    text = "VAR\n    V : INT; //\n    W : INT; // \nEND_VAR\n"

    assert [v.comment for v in sttext.parse_globals(text).variables] \
        == [None, None]


@pytest.mark.parametrize("declaration, line, problem", [
    (["PROGRAM Main", "VAR", "    x : INT", "END_VAR"], 3, "';'"),
    (["PROGRAM Main", "VAR", "    x INT;", "END_VAR"], 3, "':'"),
    (["PROGRAM Main", "VAR", "    x : ;", "END_VAR"], 3, "no type"),
    (["PROGRAM Main", "VAR", "    x : INT; stray", "END_VAR"], 3, "stray"),
    (["PROGRAM Main", "VAR", "    x AT %W0 :INT;", "END_VAR"], 3, "AT"),
    (["PROGRAM Main", "VAR", "    x : INT;"], 3, "END_VAR"),
    (["PROGRAM Main", "x : INT;"], 2, "VAR section"),
    (["PROGRAM Main", "// a note", "VAR", "END_VAR"], 2, "VAR section"),
    (["PROGRAM Main : INT"], 1, "return type"),
    (["FUNCTION Scale"], 1, "return type"),
    (["CLASS Main"], 1, "PROGRAM"),
    ([], 1, "PROGRAM"),
    (["//% smcint.colour=red", "PROGRAM Main"], 1, "colour"),
    (["//% smcint.using=A", "//% smcint.using=B", "PROGRAM Main"], 2,
     "twice"),
    (["PROGRAM Main", "VAR", "    //% smcint.namespace=A", "    x : INT;",
      "END_VAR"], 3, "namespace"),
    (["PROGRAM Main", "VAR", "    //% smcint.edge=rising", "END_VAR"], 4,
     "pragma"),
])
def test_a_file_that_does_not_parse_is_refused_at_its_line(
        declaration, line, problem):
    with pytest.raises(TextError, match=problem) as refused:
        sttext.parse_unit(unit_text(*declaration))

    assert refused.value.line == line


def test_a_unit_file_without_the_separator_is_refused():
    with pytest.raises(TextError, match="IMPLEMENTATION"):
        sttext.parse_unit("PROGRAM Main\nVAR\nEND_VAR\n")


def test_a_difference_is_named_by_its_half():
    edited_body = sttext.parse_unit(CONVEYOR_TEXT + "\r\nCount := 0;")
    edited_declaration = sttext.parse_unit(
        CONVEYOR_TEXT.replace("Speed : REAL := 1.5;", "Speed : REAL := 2.5;"))

    assert CONVEYOR.differing(edited_body) == [content.BODY]
    assert CONVEYOR.differing(edited_declaration) == [content.DECLARATION]
    assert CONVEYOR.differing(sttext.parse_unit(
        CONVEYOR_TEXT.replace("Line\\Feed", "Line\\Other")
        + " ")) == [content.DECLARATION, content.BODY]


@pytest.mark.parametrize("comment", ["// ours", "(* ours *)"])
def test_a_comment_on_a_line_of_its_own_says_where_a_comment_goes(comment):
    with pytest.raises(TextError, match="after a variable") as refused:
        sttext.parse_unit("PROGRAM P\nVAR\n    %s\n    n : INT;\nEND_VAR\n"
                          "%s\n" % (comment, sttext.SEPARATOR))

    assert refused.value.line == 3
