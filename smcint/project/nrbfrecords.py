""".NET binary serialisation, read so that it can be written back unchanged.

Writing a stream back needs everything about how it was written: which
object ids, which records, which runs of nulls. So this module reads the
records ([MS-NRBF]) into a flat list of tokens, one for each record and one
for each value written without a record of its own, and writes a list of
tokens back to bytes; smcint/project/nrbf.py builds the objects a stream
describes from the same tokens, so the format is parsed in one place.
Each token is written in the one way [MS-NRBF] allows, so a stream read
here and written again is the stream it was, byte for byte.

A token knows where it stands: the id of the object it is a member of and
the member's name, or the array and the place. That is what an edit looks
for, and an edit replaces value tokens' values and nothing else.
"""
import struct
from dataclasses import dataclass

from smcint.project.errors import CodecError

HEADER, CLASS_WITH_ID, SYSTEM_CLASS, CLASS = 0, 1, 2, 3
SYSTEM_CLASS_TYPED, CLASS_TYPED, STRING, ARRAY = 4, 5, 6, 7
PRIMITIVE, REFERENCE, NULL, END, LIBRARY = 8, 9, 10, 11, 12
NULLS_256, NULLS, PRIMITIVE_ARRAY = 13, 14, 15
OBJECT_ARRAY, STRING_ARRAY = 16, 17

BY_PRIMITIVE, BY_STRING, BY_OBJECT, BY_SYSTEM_CLASS = 0, 1, 2, 3
BY_CLASS, BY_OBJECT_ARRAY, BY_STRING_ARRAY, BY_PRIMITIVE_ARRAY = 4, 5, 6, 7

# The primitive types written as a fixed number of bytes, and how.
FIXED = {1: "?", 2: "B", 6: "d", 7: "h", 8: "i", 9: "q", 10: "b", 11: "f",
         12: "q", 13: "q", 14: "H", 15: "I", 16: "Q"}
CHAR, DECIMAL, NULL_PRIMITIVE, STRING_PRIMITIVE = 3, 5, 17, 18
_OFFSET_ARRAYS = (3, 4, 5)
CLASS_RECORDS = (CLASS_WITH_ID, SYSTEM_CLASS, CLASS, SYSTEM_CLASS_TYPED,
                 CLASS_TYPED)
ARRAY_RECORDS = (ARRAY, PRIMITIVE_ARRAY, OBJECT_ARRAY, STRING_ARRAY)
# Records that describe the stream rather than fill a member: one may stand
# before the record of any member, and takes no member's place.
_FRAMING = (HEADER, LIBRARY)


@dataclass(eq=False)
class Token:
    """One record, or one value written without a record.

    `kind` is the record type, or PRIMITIVE_VALUE for a bare value; `fields`
    is everything the record says, in the order it is written; `owner` and
    `key` are the object id and member name (or array place) it fills, None
    at the top level.
    """

    kind: int
    fields: tuple
    owner: int | None = None
    key: object = None


PRIMITIVE_VALUE = -1
_VALUES = (PRIMITIVE_VALUE, STRING, PRIMITIVE)


def read(data):
    """The tokens of a stream, and the bytes after its end record."""
    reader = _Reader(data)
    try:
        tokens = reader.read()
    except (struct.error, IndexError, KeyError, UnicodeDecodeError,
            OverflowError) as exc:
        raise CodecError("the payload is not the .NET binary serialisation "
                         "it should be, at byte %d: %s"
                         % (reader.at, exc.__class__.__name__)) from exc
    return tokens, data[reader.at:]


def write(tokens, rest=b""):
    out = bytearray()
    for token in tokens:
        _write(out, token)
    out += rest
    return bytes(out)


def members(tokens):
    """{(object id, member name): token} for every member value written
    as a bare value or a string record. A member written as a reference
    to a string another member holds is not among them."""
    return {(token.owner, token.key): token for token in tokens
            if token.owner is not None and token.kind in _VALUES}


def edited(tokens, changes):
    """The tokens with new values, `changes` being {token: value}; each is
    written as the old one was.

    The serialiser writes a string once and refers to it from every other
    member that holds the same string object (the slaves of one model share
    their `Profile`). Changing such a string would change all of them, so
    one that anything refers to is refused.
    """
    referred = {token.fields[0] for token in tokens if token.kind == REFERENCE}
    for token in changes:
        if token.kind not in _VALUES:
            raise CodecError("a record of type %d holds no value to change"
                             % token.kind)
        if token.kind == STRING and token.fields[0] in referred:
            raise CodecError("%s is a string other members refer to, and "
                             "changing it would change them too" % token.key)
    return [Token(token.kind, (token.fields[0], changes[token]), token.owner,
                  token.key) if token in changes else token
            for token in tokens]


def element_count(token):
    """How many elements an array record says follow it."""
    if token.kind == ARRAY:
        count = 1
        for length in token.fields[2]:
            count *= length
        return count
    return token.fields[1]


class _Reader:
    def __init__(self, data):
        self.data = data
        self.at = 0
        self.classes = {}
        self.tokens = []

    def read(self):
        while self.at < len(self.data):
            token, slots = self._record(None, None)
            self.tokens.append(token)
            if slots is not None:
                self._fill(slots)
            if token.kind == END:
                break
        return self.tokens

    def _fill(self, first):
        stack = [first]
        while stack:
            owner, slots = stack[-1]
            slot = next(slots, None)
            if slot is None:
                stack.pop()
                continue
            key, primitive = slot
            if primitive is not None:
                self.tokens.append(Token(
                    PRIMITIVE_VALUE, (primitive, self._primitive(primitive)),
                    owner, key))
                continue
            token, inner = self._record(owner, key)
            while token.kind in _FRAMING:
                self.tokens.append(token)
                token, inner = self._record(owner, key)
            self.tokens.append(token)
            if token.kind == END:
                raise CodecError("the payload ends inside an object, at "
                                 "byte %d" % self.at)
            if token.kind in (NULLS, NULLS_256):
                for _skipped in range(token.fields[0] - 1):
                    next(slots, None)
            if inner is not None:
                stack.append(inner)

    def _record(self, owner, key):
        kind = self._byte()
        if kind == HEADER:
            return Token(kind, struct.unpack_from("<iiii", self.data,
                                                  self._skip(16))), None
        if kind == LIBRARY:
            return Token(kind, (self._int(), self._string())), None
        if kind in (END, NULL):
            return Token(kind, (), owner, key), None
        if kind == NULLS_256:
            return Token(kind, (self._byte(),), owner, key), None
        if kind in (NULLS, REFERENCE):
            return Token(kind, (self._int(),), owner, key), None
        if kind == PRIMITIVE:
            primitive = self._byte()
            return Token(kind, (primitive, self._primitive(primitive)),
                         owner, key), None
        if kind == STRING:
            return Token(kind, (self._int(), self._string()), owner,
                         key), None
        if kind in CLASS_RECORDS:
            return self._instance(kind, owner, key)
        if kind in ARRAY_RECORDS:
            return self._array(kind, owner, key)
        raise CodecError("the payload holds a record of type %d at byte %d, "
                         "which is not one a serialised object has"
                         % (kind, self.at - 1))

    def _instance(self, kind, owner, key):
        identity = self._int()
        if kind == CLASS_WITH_ID:
            meta = self._int()
            members = self.classes[meta]
            fields = (identity, meta)
        else:
            name = self._string()
            names = tuple(self._string() for _member in range(self._int()))
            info = ()
            if kind in (SYSTEM_CLASS_TYPED, CLASS_TYPED):
                kinds = tuple(self._byte() for _name in names)
                info = tuple(self._additional(each) for each in kinds)
                info = tuple(zip(kinds, info))
            library = self._int() if kind in (CLASS, CLASS_TYPED) else None
            fields = (identity, name, names, info, library)
            members = list(zip(names, [self._slot(each) for each in info]
                               or [None] * len(names)))
        self.classes[identity] = members
        return (Token(kind, fields, owner, key),
                (identity, iter(members)))

    @staticmethod
    def _slot(info):
        kind, extra = info
        return extra if kind == BY_PRIMITIVE else None

    def _additional(self, kind):
        if kind in (BY_PRIMITIVE, BY_PRIMITIVE_ARRAY):
            return self._byte()
        if kind == BY_SYSTEM_CLASS:
            return self._string()
        if kind == BY_CLASS:
            return (self._string(), self._int())
        return None

    def _array(self, kind, owner, key):
        identity = self._int()
        if kind == PRIMITIVE_ARRAY:
            count = self._count(self._int())
            primitive = self._byte()
            values = self._primitives(primitive, count)
            return Token(kind, (identity, count, primitive, values), owner,
                         key), None
        if kind == ARRAY:
            shape = self._byte()
            rank = self._int()
            lengths = tuple(self._int() for _rank in range(rank))
            bounds = (tuple(self._int() for _rank in range(rank))
                      if shape in _OFFSET_ARRAYS else None)
            element_kind = self._byte()
            extra = self._additional(element_kind)
            count = 1
            for length in lengths:
                count = self._count(count * length)
            fields = (identity, shape, lengths, bounds, element_kind, extra)
            primitive = extra if element_kind == BY_PRIMITIVE else None
        else:
            count = self._count(self._int())
            fields = (identity, count)
            primitive = None
        return (Token(kind, fields, owner, key),
                (identity, ((place, primitive) for place in range(count))))

    def _count(self, count):
        if not 0 <= count <= len(self.data):
            raise CodecError("the payload declares an array of %d elements "
                             "at byte %d" % (count, self.at))
        return count

    def _primitives(self, primitive, count):
        if primitive == 2:
            return self.data[self._skip(count):self.at]
        return tuple(self._primitive(primitive) for _each in range(count))

    def _primitive(self, primitive):
        if primitive in FIXED:
            size = struct.calcsize(FIXED[primitive])
            return struct.unpack_from("<" + FIXED[primitive], self.data,
                                      self._skip(size))[0]
        if primitive in (STRING_PRIMITIVE, DECIMAL):
            return self._string()
        if primitive == CHAR:
            lead = self.data[self.at]
            width = 1 if lead < 0x80 else 2 if lead < 0xE0 else \
                3 if lead < 0xF0 else 4
            return self.data[self._skip(width):self.at].decode("utf-8")
        if primitive == NULL_PRIMITIVE:
            return None
        raise CodecError("the payload holds a value of primitive type %d"
                         % primitive)

    def _skip(self, count):
        start = self.at
        self.at += count
        if self.at > len(self.data):
            raise IndexError(count)
        return start

    def _byte(self):
        return self.data[self._skip(1)]

    def _int(self):
        return struct.unpack_from("<i", self.data, self._skip(4))[0]

    def _string(self):
        length = shift = 0
        while True:
            byte = self._byte()
            length |= (byte & 0x7F) << shift
            if byte < 0x80:
                break
            shift += 7
        return self.data[self._skip(length):self.at].decode("utf-8")


def _write(out, token):
    kind, fields = token.kind, token.fields
    if kind == PRIMITIVE_VALUE:
        _primitive(out, *fields)
        return
    out.append(kind)
    if kind == HEADER:
        out += struct.pack("<iiii", *fields)
    elif kind == LIBRARY:
        _int(out, fields[0])
        _string(out, fields[1])
    elif kind == NULLS_256:
        out.append(fields[0])
    elif kind in (NULLS, REFERENCE):
        _int(out, fields[0])
    elif kind == PRIMITIVE:
        out.append(fields[0])
        _primitive(out, *fields)
    elif kind == STRING:
        _int(out, fields[0])
        _string(out, fields[1])
    elif kind == CLASS_WITH_ID:
        _int(out, fields[0])
        _int(out, fields[1])
    elif kind in CLASS_RECORDS:
        _class(out, kind, *fields)
    elif kind == PRIMITIVE_ARRAY:
        identity, count, primitive, values = fields
        _int(out, identity)
        _int(out, count)
        out.append(primitive)
        if primitive == 2:
            out += values
        else:
            for value in values:
                _primitive(out, primitive, value)
    elif kind == ARRAY:
        identity, shape, lengths, bounds, element_kind, extra = fields
        _int(out, identity)
        out.append(shape)
        _int(out, len(lengths))
        for length in lengths:
            _int(out, length)
        for bound in bounds or ():
            _int(out, bound)
        out.append(element_kind)
        _additional(out, element_kind, extra)
    elif kind in (OBJECT_ARRAY, STRING_ARRAY):
        _int(out, fields[0])
        _int(out, fields[1])


def _class(out, kind, identity, name, names, info, library):
    _int(out, identity)
    _string(out, name)
    _int(out, len(names))
    for each in names:
        _string(out, each)
    if kind in (SYSTEM_CLASS_TYPED, CLASS_TYPED):
        for member_kind, _extra in info:
            out.append(member_kind)
        for member_kind, extra in info:
            _additional(out, member_kind, extra)
    if kind in (CLASS, CLASS_TYPED):
        _int(out, library)


def _additional(out, kind, extra):
    if kind in (BY_PRIMITIVE, BY_PRIMITIVE_ARRAY):
        out.append(extra)
    elif kind == BY_SYSTEM_CLASS:
        _string(out, extra)
    elif kind == BY_CLASS:
        _string(out, extra[0])
        _int(out, extra[1])


def _primitive(out, primitive, value):
    if primitive in FIXED:
        out += struct.pack("<" + FIXED[primitive], value)
    elif primitive in (STRING_PRIMITIVE, DECIMAL):
        _string(out, value)
    elif primitive == CHAR:
        out += value.encode("utf-8")
    elif primitive != NULL_PRIMITIVE:
        raise CodecError("no value of primitive type %d can be written"
                         % primitive)


def _int(out, value):
    out += struct.pack("<i", value)


def _string(out, value):
    encoded = value.encode("utf-8")
    length = len(encoded)
    while True:
        byte = length & 0x7F
        length >>= 7
        if length:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            break
    out += encoded
