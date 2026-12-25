"""Streams of .NET binary serialisation, made by hand.

The EtherCAT configuration is stored as one (SPEC 5.1), and no fixture's own
is small enough to say what a test means by it. These are the records of the
published format, [MS-NRBF], written out from that document: enough of them
for an object with members, strings, references, nulls and arrays.
"""
import itertools
import struct

END = b"\x0b"
NULL = b"\x0a"
LIBRARY = 2

_ids = itertools.count(1000)


def stream(root, *records):
    """A whole stream whose root object has this id."""
    head = b"\x00" + struct.pack("<iiii", root, -1, 1, 0)
    return head + library(LIBRARY, "Made, Version=1.0.0.0") \
        + b"".join(records) + END


def library(identity, name):
    """The record naming an assembly, which the serialiser writes before
    the first record of a class from it, wherever that record stands."""
    return b"\x0c" + _int(identity) + _string(name)


def instance(identity, name, members):
    """A class instance with its member types, as the serialiser writes
    one it has not written before.

    A member's value says how it is written: a `bool` or an `int` as a
    primitive in place, a `str` as a string record, and `bytes` as the
    record they already are (an instance, a reference, a null, an array).
    """
    kinds = [_kind(value) for _name, value in members]
    return (b"\x05" + _int(identity) + _string(name) + _int(len(members))
            + b"".join(_string(member) for member, _value in members)
            + bytes(kind[0] for kind in kinds)
            + b"".join(kind[1] for kind in kinds) + _int(LIBRARY)
            + b"".join(_value(value) for _name, value in members))


def another(identity, like):
    """The record that opens a second instance of a class already written:
    the id of the first stands for the class. Its member values follow,
    written by the caller."""
    return b"\x01" + _int(identity) + _int(like)


def text(value, identity=None):
    return b"\x06" + _int(next(_ids) if identity is None else identity) \
        + _string(value)


def reference(identity):
    return b"\x09" + _int(identity)


def nulls(count):
    return b"\x0d" + bytes([count])


def enumeration(name, number):
    return instance(next(_ids), name, [("value__", number)])


def numbers(identity, values):
    """An array of 32-bit integers."""
    return b"\x0f" + _int(identity) + _int(len(values)) + b"\x08" \
        + b"".join(_int(value) for value in values)


def octets(identity, data):
    """An array of bytes."""
    return b"\x0f" + _int(identity) + _int(len(data)) + b"\x02" + data


def objects(identity, length, *records):
    """An array of objects of this length; the records fill it, a run of
    nulls counting for as many elements as it says."""
    return b"\x10" + _int(identity) + _int(length) + b"".join(records)


def _kind(value):
    if isinstance(value, bool):
        return 0, b"\x01"
    if isinstance(value, int):
        return 0, b"\x08"
    return (1, b"") if isinstance(value, str) else (2, b"")


def _value(value):
    if isinstance(value, bool):
        return bytes([value])
    if isinstance(value, int):
        return _int(value)
    return text(value) if isinstance(value, str) else value


def _int(value):
    return struct.pack("<i", value)


def _string(value):
    data = value.encode("utf-8")
    length, prefix = len(data), b""
    while length >= 0x80:
        prefix += bytes([length & 0x7F | 0x80])
        length >>= 7
    return prefix + bytes([length]) + data
