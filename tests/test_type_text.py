"""`Data Types.st`: SPEC 4.4, both ways.

Like tests/test_unit_text.py, this is the format written down a second time
(SPEC D15).
"""
import pytest

from smcint.sync import content, typetext
from smcint.sync.content import Member, Type
from smcint.sync.errors import TextError

TYPES = content.Types((
    Type("E_Mode", "ENUM", base="DINT", comment="operating mode", members=(
        Member("Idle", value="0"),
        Member("Run", value="1", comment="moving"),
        Member("Fault", value="2"))),
    Type("ST_Motor", "STRUCT", namespace="Line\\Drive", members=(
        Member("Speed", type="REAL", initial="1.5", comment="actual speed"),
        Member("Name", type="STRING[20]", initial="'a;b'"),
        Member("Words", type="ARRAY[0..1] OF WORD"))),
    Type("U_Word", "UNION", comment="one word seen two ways", members=(
        Member("Raw", type="WORD"),
        Member("Low", type="BYTE"))),
))

TEXT = "\r\n".join([
    "TYPE E_Mode : // operating mode",
    "(",
    "    Idle := 0,",
    "    Run := 1, // moving",
    "    Fault := 2",
    ") DINT;",
    "END_TYPE",
    "",
    "//% smcint.namespace=Line\\Drive",
    "TYPE ST_Motor :",
    "STRUCT",
    "    Speed : REAL := 1.5; // actual speed",
    "    Name : STRING[20] := 'a;b';",
    "    Words : ARRAY[0..1] OF WORD;",
    "END_STRUCT",
    "END_TYPE",
    "",
    "TYPE U_Word : // one word seen two ways",
    "UNION",
    "    Raw : WORD;",
    "    Low : BYTE;",
    "END_UNION",
    "END_TYPE",
    ""])


def test_types_are_written_as_type_blocks():
    assert typetext.render_types(TYPES) == TEXT


def test_types_read_back_as_what_was_written():
    assert typetext.parse_types(TEXT) == TYPES


def test_no_types_is_an_empty_file():
    assert typetext.render_types(content.Types(())) == ""
    assert typetext.parse_types("") == content.Types(())


def test_an_enumeration_may_leave_values_and_its_base_out():
    text = "TYPE E :\n(\n    A,\n    B // last\n);\nEND_TYPE\n"

    assert typetext.parse_types(text) == content.Types((
        Type("E", "ENUM", members=(Member("A"),
                                   Member("B", comment="last"))),))


def test_a_last_name_with_a_comment_reads_back():
    types = content.Types((Type("E", "ENUM", base="INT", members=(
        Member("A", value="-1", comment="first"),
        Member("B", value="16#FF", comment="last, with a comma")),),))

    assert typetext.parse_types(typetext.render_types(types)) == types


def test_any_difference_is_a_difference_in_the_declaration():
    edited = typetext.parse_types(TEXT.replace("Low : BYTE", "Low : USINT"))

    assert TYPES.differing(edited) == [content.DECLARATION]
    assert TYPES.differing(typetext.parse_types(TEXT)) == []


@pytest.mark.parametrize("lines, line, problem", [
    (["STRUCT"], 1, "TYPE Name"),
    (["TYPE T :", "CLASS", "END_TYPE"], 2, "STRUCT, UNION"),
    (["TYPE T :", "STRUCT", "    A : INT;", "END_UNION", "END_TYPE"], 4,
     "expected ':'"),
    (["TYPE T :", "STRUCT", "    A : INT;"], 3, "END_STRUCT"),
    (["TYPE T :", "STRUCT", "    A AT %W0 : INT;", "END_STRUCT"], 3,
     "address"),
    (["TYPE T :", "STRUCT", "END_STRUCT"], 3, "END_TYPE"),
    (["TYPE T :", "(", "    A := 1,"], 3, "enumeration is not closed"),
    (["TYPE T : stray", "STRUCT", "END_STRUCT", "END_TYPE"], 1, "stray"),
    (["//% smcint.namespace=A"], 1, "pragma"),
    (["//% smcint.using=A", "TYPE T :"], 1, "using"),
])
def test_a_file_that_does_not_parse_is_refused_at_its_line(
        lines, line, problem):
    with pytest.raises(TextError, match=problem) as refused:
        typetext.parse_types("\n".join(lines))

    assert refused.value.line == line
