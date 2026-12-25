"""Codec for a Structured Text body (SPEC 5.1).

The payload is one XML element holding one `Text` element, written by a
serialiser that escapes the three characters XML needs escaped and writes a
carriage return as a character reference, so a CRLF line end arrives as
`&#xD;` followed by a real newline.

A password-protected body is the same outer element holding ciphertext and no
`Text`. It is not decoded; `is_protected` is how a caller tells it from a
payload that is simply not understood.
"""
import re
import xml.etree.ElementTree as ET

from smcint.project.errors import CodecError

_TEXT = re.compile(r"<Text>.*</Text>|<Text\s*/>", re.DOTALL)
_ESCAPES = (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ("\r", "&#xD;"))
_CIPHERTEXT = "<EncryptedFile"


def decode(data):
    """The body's text, with the line ends the project holds."""
    node = _text_node(_root(data))
    if node is None:
        raise CodecError("the body holds no Text element")
    return node.text or ""


def is_protected(data):
    """Is this a body the IDE encrypted under a password?"""
    try:
        root = _root(data)
    except CodecError:
        return False
    return _text_node(root) is None and _CIPHERTEXT in (root.text or "")


def encode(text, original):
    """The payload for this text. Unchanged text keeps its bytes (SPEC D4)."""
    if decode(original) == text:
        return original
    return splice(text, original)


def splice(text, original):
    """The original payload with its text replaced and nothing else touched."""
    raw = original.decode("utf-8")
    match = _TEXT.search(raw)
    if match is None:
        raise CodecError("the body holds no Text element")
    return (raw[:match.start()] + "<Text>" + _escape(text) + "</Text>"
            + raw[match.end():]).encode("utf-8")


def _root(data):
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise CodecError("the body is not XML: %s" % exc) from exc


def _text_node(root):
    for child in root:
        if child.tag.rpartition("}")[2] == "Text":
            return child
    return None


def _escape(text):
    for plain, escaped in _ESCAPES:
        text = text.replace(plain, escaped)
    return text
