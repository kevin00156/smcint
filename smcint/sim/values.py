"""A variable's value as text, both ways (SPEC 6.7).

A value read is shown as JSON has it, but a BOOL, which is TRUE or FALSE
as Sysmac Studio writes it. A value written is parsed by the type the
variable already has: smcint reads it first and never guesses a type from
the text, because the simulator's server takes a value of the wrong type
and answers Good (SPEC 9.1 F98).
"""
import json
import math
import struct

from smcint.sim import wire

_INTEGERS = {wire.SBYTE: "b", wire.BYTE: "B", wire.INT16: "h",
             wire.UINT16: "H", wire.INT32: "i", wire.UINT32: "I",
             wire.INT64: "q", wire.UINT64: "Q"}
_REALS = {wire.FLOAT, wire.DOUBLE}
WRITABLE = {wire.BOOLEAN, wire.STRING} | set(_INTEGERS) | _REALS


class Unwritable(Exception):
    """The text cannot be a value of the variable's type."""


def native(variant):
    """The value as JSON holds it, or None for a type smcint does not
    show (the caller says why)."""
    if variant.is_array:
        return [_native_one(variant.type_id, each) for each in variant.value]
    return _native_one(variant.type_id, variant.value)


def _native_one(type_id, value):
    if isinstance(value, wire.Opaque) or isinstance(value, bytes):
        return None
    if type_id == wire.DATETIME:
        return value.isoformat() if value else None
    if isinstance(value, float) and not math.isfinite(value):
        return repr(value)
    return value


def shown(variant):
    """The value in one line of text: what a trace file holds."""
    if variant.type_id == wire.BOOLEAN and not variant.is_array:
        return "TRUE" if variant.value else "FALSE"
    return json.dumps(native(variant), ensure_ascii=False,
                      separators=(",", ":"))


def readable(variant):
    """Why a value cannot be shown, or None when it can."""
    if variant is None:
        return "the server gave no value"
    values = variant.value if variant.is_array else [variant.value]
    if any(isinstance(each, wire.Opaque) for each in values):
        return ("a structure: the server is asked not to expand them "
                "; read its members by name instead")
    if variant.type_id == wire.BYTESTRING:
        return "a byte string"
    return None


def parsed(text, current):
    """The variant `text` means for a variable whose value is `current`."""
    type_id = current.type_id
    if type_id not in WRITABLE:
        raise Unwritable("smcint writes no %s"
                         % wire.TYPE_NAMES.get(type_id, type_id))
    if not current.is_array:
        return wire.Variant(type_id, _one(type_id, text))
    try:
        items = json.loads(text)
    except ValueError:
        items = None
    if not isinstance(items, list):
        raise Unwritable("%r is not a JSON list, and the variable is an "
                         "array of %d" % (text, len(current.value)))
    if len(items) != len(current.value):
        raise Unwritable("a list of %d for an array of %d: the whole array "
                         "is written, every element"
                         % (len(items), len(current.value)))
    return wire.Variant(type_id, [_one(type_id, _as_text(each))
                                  for each in items], True)


def _as_text(item):
    if isinstance(item, bool):
        return "TRUE" if item else "FALSE"
    return item if isinstance(item, str) else json.dumps(item)


def _one(type_id, text):
    name = wire.TYPE_NAMES[type_id]
    if type_id == wire.BOOLEAN:
        word = text.strip().upper()
        if word in ("TRUE", "1"):
            return True
        if word in ("FALSE", "0"):
            return False
        raise Unwritable("%r is not TRUE or FALSE" % text)
    if type_id == wire.STRING:
        return text
    if type_id in _REALS:
        try:
            value = float(text)
        except ValueError:
            raise Unwritable("%r is not a number" % text) from None
        if type_id == wire.FLOAT and math.isfinite(value) \
                and abs(value) > 3.4028234663852886e38:
            raise Unwritable("%r is out of the range of a %s" % (text, name))
        return value
    try:
        value = int(text.strip(), 10)
    except ValueError:
        raise Unwritable("%r is not a whole number" % text) from None
    try:
        struct.pack("<" + _INTEGERS[type_id], value)
    except struct.error:
        raise Unwritable("%r is out of the range of a %s"
                         % (text, name)) from None
    return value
