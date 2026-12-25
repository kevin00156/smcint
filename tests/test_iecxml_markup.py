"""The bytes of the file: the same every time, and readable by any parser.

The layout is the one of tests/fixtures/demo/demo-source.xml, the file the
IDE imported: a declaration with no encoding, two spaces a level, LF, UTF-8
with no byte order mark, a space before `/>`.
"""
import xml.etree.ElementTree as ET

import pytest

from smcint.iecxml.errors import NoForm
from smcint.iecxml.markup import Element, render


def test_an_element_with_children_is_laid_out_one_a_line():
    tree = Element("A", (("x", "1"), ("b", "2")), (
        Element("B"), Element("C", text="t"), Element("D", children=(
            Element("E", (("k", "v"),)),))))

    assert render(tree) == (
        b'<?xml version="1.0"?>\n'
        b'<A x="1" b="2">\n'
        b'  <B />\n'
        b'  <C>t</C>\n'
        b'  <D>\n'
        b'    <E k="v" />\n'
        b'  </D>\n'
        b'</A>\n')


def test_text_keeps_its_own_lines_and_spaces():
    body = "IF a < b & c > d THEN\n    x := 'q';\n\nEND_IF;\n"

    data = render(Element("ST", text=body))

    assert b"<ST>IF a &lt; b &amp; c &gt; d THEN\n    x := 'q';" in data
    assert ET.fromstring(data).text == body


def test_empty_text_is_still_an_element_with_text():
    assert render(Element("ST", text="")).endswith(b"<ST></ST>\n")


def test_a_carriage_return_is_never_written():
    data = render(Element("A", (("v", "one\r\ntwo"),), text="a\r\nb\rc"))

    assert b"\r" not in data and b"&#xD;" not in data
    assert ET.fromstring(data).text == "a\nb\nc"
    assert ET.fromstring(data).get("v") == "one\ntwo"


@pytest.mark.parametrize("value", [
    'say "hi"', "a < b", "R&D", "tab\there", "ARRAY[0..3] OF LREAL",
    "ECAT://node#[3,1]/Port1 Input Data01", "計數 運轉", "  spaced  "])
def test_an_attribute_comes_back_as_it_went_in(value):
    data = render(Element("A", (("v", value),)))

    assert ET.fromstring(data).get("v") == value


def test_names_outside_ascii_are_written_as_utf8_without_a_mark():
    data = render(Element("A", (("name", "計數"),)))

    assert not data.startswith(b"\xef\xbb\xbf")
    assert "計數".encode("utf-8") in data


@pytest.mark.parametrize("bad", ["\x00", "\x0b", "\x1f", "￾"])
def test_a_character_xml_cannot_hold_is_refused_and_named(bad):
    with pytest.raises(NoForm, match="U\\+%04X" % ord(bad)):
        render(Element("A", text="x" + bad))
    with pytest.raises(NoForm):
        render(Element("A", (("v", bad),)))
