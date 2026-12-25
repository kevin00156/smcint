"""The OPC UA binary encoding, as much of it as the services smcint asks
for need (OPC 10000-6, 5.2).

Only what the conversation of client.py sends and receives is here: the
built-in types, the few structures of those services, and a variant of any
scalar or one-dimensional array of the built-in types a variable of the
simulator can have. An extension object, the form a structure takes, is
read past whole and handed back as `Opaque`, never half-decoded.
"""
import struct
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)

# Variant type ids (OPC 10000-6, 5.1.2), and the struct format of the ones
# that are a fixed number of bytes.
BOOLEAN, SBYTE, BYTE, INT16, UINT16, INT32, UINT32, INT64, UINT64 = \
    range(1, 10)
FLOAT, DOUBLE, STRING, DATETIME, GUID, BYTESTRING = range(10, 16)
NODEID, EXPANDEDNODEID, STATUSCODE, QUALIFIEDNAME, LOCALIZEDTEXT, \
    EXTENSIONOBJECT = 17, 18, 19, 20, 21, 22

TYPE_NAMES = {
    BOOLEAN: "Boolean", SBYTE: "SByte", BYTE: "Byte", INT16: "Int16",
    UINT16: "UInt16", INT32: "Int32", UINT32: "UInt32", INT64: "Int64",
    UINT64: "UInt64", FLOAT: "Float", DOUBLE: "Double", STRING: "String",
    DATETIME: "DateTime", GUID: "Guid", BYTESTRING: "ByteString",
    NODEID: "NodeId", EXPANDEDNODEID: "ExpandedNodeId",
    STATUSCODE: "StatusCode", QUALIFIEDNAME: "QualifiedName",
    LOCALIZEDTEXT: "LocalizedText", EXTENSIONOBJECT: "ExtensionObject",
}

_FIXED = {BOOLEAN: "?", SBYTE: "b", BYTE: "B", INT16: "h", UINT16: "H",
          INT32: "i", UINT32: "I", INT64: "q", UINT64: "Q", FLOAT: "f",
          DOUBLE: "d", STATUSCODE: "I"}


class DecodeError(Exception):
    """The bytes are not what the protocol says comes there."""


@dataclass(frozen=True)
class NodeId:
    """A node's id: `ns` and either a number or a string."""

    ns: int
    id: int | str

    def __str__(self):
        kind = "s" if isinstance(self.id, str) else "i"
        return "ns=%d;%s=%s" % (self.ns, kind, self.id)


NULL_NODEID = NodeId(0, 0)


@dataclass(frozen=True)
class Opaque:
    """What a variant held that smcint does not decode: its type id and,
    for an extension object, the id of the structure's encoding."""

    type_id: int
    encoding: NodeId | None = None


@dataclass
class Variant:
    """A value and its built-in type. `value` is a list for an array."""

    type_id: int
    value: object
    is_array: bool = False


@dataclass
class DataValue:
    variant: Variant | None
    status: int
    source_time: datetime | None


class Writer:
    """Bytes of a message being built, in the order they are written."""

    def __init__(self):
        self.parts = []

    def bytes(self):
        return b"".join(self.parts)

    def raw(self, data):
        self.parts.append(data)

    def fixed(self, fmt, value):
        self.parts.append(struct.pack("<" + fmt, value))

    def byte(self, value):
        self.fixed("B", value)

    def boolean(self, value):
        self.fixed("?", value)

    def uint16(self, value):
        self.fixed("H", value)

    def int32(self, value):
        self.fixed("i", value)

    def uint32(self, value):
        self.fixed("I", value)

    def double(self, value):
        self.fixed("d", value)

    def string(self, text):
        self.bytestring(None if text is None else text.encode("utf-8"))

    def bytestring(self, data):
        if data is None:
            self.int32(-1)
            return
        self.int32(len(data))
        self.raw(data)

    def datetime(self, when):
        if when is None:
            self.fixed("q", 0)
            return
        self.fixed("q", (when - EPOCH) // timedelta(microseconds=1) * 10)

    def array(self, items, write_one):
        if items is None:
            self.int32(-1)
            return
        self.int32(len(items))
        for item in items:
            write_one(item)

    def nodeid(self, node):
        if isinstance(node.id, str):
            self.byte(3)
            self.uint16(node.ns)
            self.string(node.id)
        elif node.ns == 0 and node.id <= 0xFF:
            self.byte(0)
            self.byte(node.id)
        elif node.ns <= 0xFF and node.id <= 0xFFFF:
            self.byte(1)
            self.byte(node.ns)
            self.uint16(node.id)
        else:
            self.byte(2)
            self.uint16(node.ns)
            self.uint32(node.id)

    def qualifiedname(self, ns, name):
        self.uint16(ns)
        self.string(name)

    def localizedtext(self, text):
        if text is None:
            self.byte(0)
            return
        self.byte(0x02)
        self.string(text)

    def extensionobject(self, type_id=None, body=None):
        """An extension object: none at all, or a body already encoded."""
        if type_id is None:
            self.nodeid(NULL_NODEID)
            self.byte(0)
            return
        self.nodeid(type_id)
        self.byte(0x01)
        self.bytestring(body)

    def variant(self, variant):
        fmt = _FIXED.get(variant.type_id)
        one = (partial_fixed(self, fmt) if fmt
               else {STRING: self.string}.get(variant.type_id))
        if one is None:
            raise ValueError("smcint writes no %s"
                             % TYPE_NAMES.get(variant.type_id,
                                              variant.type_id))
        if variant.is_array:
            self.byte(variant.type_id | 0x80)
            self.array(variant.value, one)
        else:
            self.byte(variant.type_id)
            one(variant.value)

    def datavalue(self, variant):
        self.byte(0x01)
        self.variant(variant)


def partial_fixed(writer, fmt):
    return lambda value: writer.fixed(fmt, value)


class Reader:
    """Bytes of a message received, read from the front."""

    def __init__(self, data):
        self.data = memoryview(data)
        self.at = 0

    def left(self):
        return len(self.data) - self.at

    def take(self, count):
        if count < 0 or self.at + count > len(self.data):
            raise DecodeError("the message ends %d bytes too early"
                              % (self.at + count - len(self.data)))
        part = bytes(self.data[self.at:self.at + count])
        self.at += count
        return part

    def fixed(self, fmt):
        size = struct.calcsize("<" + fmt)
        return struct.unpack("<" + fmt, self.take(size))[0]

    def byte(self):
        return self.fixed("B")

    def boolean(self):
        return self.fixed("B") != 0

    def uint16(self):
        return self.fixed("H")

    def int32(self):
        return self.fixed("i")

    def uint32(self):
        return self.fixed("I")

    def double(self):
        return self.fixed("d")

    def bytestring(self):
        length = self.int32()
        return None if length < 0 else self.take(length)

    def string(self):
        data = self.bytestring()
        return None if data is None else data.decode("utf-8", "replace")

    def datetime(self):
        ticks = self.fixed("q")
        if ticks <= 0 or ticks >= 0x7FFFFFFFFFFFFFFF:
            return None
        return EPOCH + timedelta(microseconds=ticks // 10)

    def array(self, read_one):
        length = self.int32()
        if length < 0:
            return None
        if length > self.left():
            raise DecodeError("an array of %d in %d bytes" % (length,
                                                              self.left()))
        return [read_one() for _ in range(length)]

    def nodeid(self):
        kind = self.byte()
        return self._nodeid(kind & 0x3F)

    def _nodeid(self, kind):
        if kind == 0:
            return NodeId(0, self.byte())
        if kind == 1:
            ns = self.byte()
            return NodeId(ns, self.uint16())
        ns = self.uint16()
        if kind == 2:
            return NodeId(ns, self.uint32())
        if kind == 3:
            return NodeId(ns, self.string())
        if kind == 4:
            return NodeId(ns, self.take(16).hex())
        if kind == 5:
            return NodeId(ns, (self.bytestring() or b"").hex())
        raise DecodeError("a node id of encoding %d" % kind)

    def expandednodeid(self):
        kind = self.byte()
        node = self._nodeid(kind & 0x3F)
        if kind & 0x80:
            self.string()
        if kind & 0x40:
            self.uint32()
        return node

    def qualifiedname(self):
        ns = self.uint16()
        return ns, self.string()

    def localizedtext(self):
        mask = self.byte()
        if mask & 0x01:
            self.string()
        return self.string() if mask & 0x02 else None

    def extensionobject(self):
        """The id of the body's encoding and the body, undecoded."""
        type_id = self.nodeid()
        encoding = self.byte()
        if encoding == 0:
            return type_id, None
        if encoding in (1, 2):
            return type_id, self.bytestring()
        raise DecodeError("an extension object of encoding %d" % encoding)

    def diagnosticinfo(self):
        mask = self.byte()
        for bit in (0x01, 0x02, 0x04, 0x08):
            if mask & bit:
                self.int32()
        if mask & 0x10:
            self.string()
        if mask & 0x20:
            self.uint32()
        if mask & 0x40:
            self.diagnosticinfo()

    def variant(self):
        mask = self.byte()
        type_id = mask & 0x3F
        if mask & 0x80:
            value = self.array(lambda: self._scalar(type_id))
            if mask & 0x40:
                self.array(self.int32)
            return Variant(type_id, value or [], True)
        return Variant(type_id, self._scalar(type_id))

    def _scalar(self, type_id):
        fmt = _FIXED.get(type_id)
        if fmt:
            value = self.fixed(fmt)
            return bool(value) if type_id == BOOLEAN else value
        read = {STRING: self.string, DATETIME: self.datetime,
                BYTESTRING: self.bytestring,
                NODEID: self.nodeid, EXPANDEDNODEID: self.expandednodeid,
                LOCALIZEDTEXT: self.localizedtext}.get(type_id)
        if read:
            return read()
        if type_id == GUID:
            return Opaque(type_id) if self.take(16) else None
        if type_id == QUALIFIEDNAME:
            return self.qualifiedname()[1]
        if type_id == EXTENSIONOBJECT:
            encoding, _body = self.extensionobject()
            return Opaque(type_id, encoding)
        raise DecodeError("a variant of type %d" % type_id)

    def datavalue(self):
        mask = self.byte()
        variant = self.variant() if mask & 0x01 else None
        status = self.uint32() if mask & 0x02 else 0
        source = self.datetime() if mask & 0x04 else None
        if mask & 0x10:
            self.uint16()
        if mask & 0x08:
            self.datetime()
        if mask & 0x20:
            self.uint16()
        return DataValue(variant, status, source)
