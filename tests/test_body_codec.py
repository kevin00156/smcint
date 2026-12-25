"""The Structured Text body codec returns the bytes it was given (SPEC 8.2).

`encode` keeps the original whenever the text is unchanged (SPEC D4), which
would make a round trip through it pass for any writer at all. So the writer
itself, `splice`, is held to the same bytes: that is what says an edited body
differs from the original in its text and nowhere else.
"""
import pytest

from smcint.project import body
from smcint.project.errors import CodecError
from tests.projects import FIXTURES, every_fixture, payloads

OPEN = ('<StructuredTextModel xmlns="http://schemas.datacontract.org/2004/07/'
        'Omron.Cxap.Modules.StructuredText.Core" xmlns:i="http://www.w3.org/'
        '2001/XMLSchema-instance">')
CLOSE = "</StructuredTextModel>"
# A protected body, built here because no fixture may hold one
# (tests/fixtures/README.md): the outer element typed as a string, holding an
# escaped document instead of a Text element.
PROTECTED = ('<StructuredTextModel i:type="a:string" xmlns="http://schemas.'
             'datacontract.org/2004/07/Omron.Cxap.Modules.StructuredText.Core"'
             ' xmlns:a="http://www.w3.org/2001/XMLSchema" xmlns:i="http://www.'
             'w3.org/2001/XMLSchema-instance">&lt;?xml version="1.0" encoding='
             '"utf-16"?&gt;&#xD;\n&lt;EncryptedFile&gt;&#xD;\n  &lt;Data&gt;'
             'AAAA&lt;/Data&gt;&#xD;\n&lt;/EncryptedFile&gt;'
             + CLOSE).encode("utf-8")


def payload(inner):
    return (OPEN + inner + CLOSE).encode("utf-8")


def structured_text(path):
    return [data for data in payloads(path, "PouBody", "StructuredText")
            if not body.is_protected(data)]


@every_fixture
def test_every_body_comes_back_byte_for_byte(path):
    for data in structured_text(path):
        text = body.decode(data)

        assert body.encode(text, data) == data
        assert body.splice(text, data) == data


def test_the_fixtures_hold_bodies_to_check():
    assert sum(len(structured_text(path)) for path in FIXTURES) >= 7


def test_line_ends_and_escapes_decode_to_plain_text():
    data = payload("<Text>IF a &lt; b &amp;&amp; c &gt; d THEN&#xD;\n"
                   "    x := 1;&#xD;\nEND_IF;</Text>")

    assert body.decode(data) == ("IF a < b && c > d THEN\r\n    x := 1;\r\n"
                                 "END_IF;")


def test_an_edit_changes_the_text_and_nothing_else():
    data = payload("<Text>a := 1;</Text>")

    assert body.encode("IF a < 2 THEN\r\n    b := a & c;\r\nEND_IF;", data) \
        == payload("<Text>IF a &lt; 2 THEN&#xD;\n    b := a &amp; c;&#xD;\n"
                   "END_IF;</Text>")


def test_what_was_written_reads_back_as_what_was_meant():
    text = "a := '<&>';\r\n\tb := \"x\";\r\n"

    assert body.decode(body.encode(text, payload("<Text>old</Text>"))) == text


@pytest.mark.parametrize("empty", ["<Text></Text>", "<Text />", "<Text/>"])
def test_an_empty_body_is_empty_however_it_is_spelt(empty):
    data = payload(empty)

    assert body.decode(data) == ""
    assert body.encode("", data) == data
    assert body.encode("a := 1;", data) == payload("<Text>a := 1;</Text>")


def test_a_protected_body_is_recognised_and_not_decoded():
    assert body.is_protected(PROTECTED)
    with pytest.raises(CodecError):
        body.decode(PROTECTED)


def test_a_readable_body_is_not_protected():
    assert not body.is_protected(payload("<Text>a := 1;</Text>"))


def test_a_payload_that_is_not_xml_is_neither_readable_nor_protected():
    ladder = b'\xef\xbb\xbf{"Rungs": []}'

    assert not body.is_protected(ladder)
    with pytest.raises(CodecError):
        body.decode(ladder)
