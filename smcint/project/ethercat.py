"""Reader for the EtherCAT configuration of a controller (SPEC 5.1).

The payload opens with one stream of .NET binary serialisation
(smcint/project/nrbf.py). Its root holds the master and the slaves as members
named `Device0`, `Device1` and so on, each an instance of a class that says
which of the two it is. A slave's own members are a flat list of names with
`/` in them, as the IDE's serialiser wrote them: `StationAddress`,
`PdoMapping1600/IsEnabled`, `Dc/Sync0Shift`, `SdoSettings/3001:01`
(SPEC 9.1 F62).

A slave is read into one `Node` a member, in that order and under those
names, with one thing put together: an entry of a PDO mapping is written as
`<index>:<subindex>:<id>` and its bit offset and length stand elsewhere in
the list under that id, which is of no use to a reader but for finding them.
So the entry's node holds them as children and the id is not shown.

After that stream the payload carries the device descriptions the project
embeds. They are not read.
"""
import re
import struct
import uuid
from collections import defaultdict

from smcint.project import nrbf
from smcint.project.errors import CodecError
from smcint.project.settings import Node

SLAVE = "EcatSlave"
NAME = "Discription"

_ENTRY = re.compile(r"PdoMapping[0-9A-Fa-f]+/Pdo\d+")
# How a .NET enumeration is serialised: an object holding its number.
ENUM_VALUE = "value__"
_GUID_BYTES = ("_d", "_e", "_f", "_g", "_h", "_i", "_j", "_k")


def slaves(data):
    """Every slave of the configuration: its name and its nodes."""
    return [(name, _nodes(device.members))
            for name, device in slave_objects(data)]


def slave_objects(data):
    """Every slave of the configuration: its name and its object."""
    root = nrbf.parse(data)
    if not isinstance(root, nrbf.Instance):
        raise CodecError("the EtherCAT configuration does not open with an "
                         "object")
    return [(_name(device), device) for device in root.members.values()
            if isinstance(device, nrbf.Instance) and device.short == SLAVE]


def guid(value):
    """A `System.Guid` object as the text a slave's `Guid` member holds,
    or None for anything else. The object keeps the GUID's fields as
    integers named `_a` to `_k`, which are its bytes as .NET orders them."""
    if not isinstance(value, nrbf.Instance):
        return None
    try:
        data = (struct.pack("<IHH", value.get("_a") & 0xFFFFFFFF,
                            value.get("_b") & 0xFFFF,
                            value.get("_c") & 0xFFFF)
                + bytes(value.get(name) & 0xFF for name in _GUID_BYTES))
    except (TypeError, struct.error):
        return None
    return str(uuid.UUID(bytes_le=data))


def _name(device):
    name = device.get(NAME)
    return name if isinstance(name, str) else ""


def _nodes(members):
    entries = _entries(members)
    spoken_for = {key for parts in entries.values() for key, _called in parts}
    return tuple(_node(key, value, members, entries.get(key))
                 for key, value in members.items() if key not in spoken_for)


def _entries(members):
    """For each PDO entry, the members that stand under its id: their keys
    and what each is called without the id."""
    under = defaultdict(list)
    for key in members:
        head, slash, rest = key.partition("/")
        if slash:
            under[head].append((key, rest))
    identities = {key: _identity(key, value)
                  for key, value in members.items()}
    return {key: under.get(identity, []) for key, identity
            in identities.items() if identity is not None}


def _identity(key, value):
    """The id a PDO entry's other members stand under, or None."""
    if not _ENTRY.fullmatch(key) or not isinstance(value, str):
        return None
    parts = value.split(":")
    return parts[2] if len(parts) == 3 and parts[2] else None


def _node(key, value, members, parts):
    if parts is None:
        return _plain(key, value)
    return Node(key, value.rpartition(":")[0], tuple(
        _plain(name, members[other]) for other, name in parts))


def _plain(key, value):
    if isinstance(value, nrbf.Instance):
        return _object(key, value)
    if isinstance(value, (bytes, bytearray)):
        return Node(key, "<%d bytes>" % len(value))
    if isinstance(value, list):
        return _list(key, value)
    return Node(key, said(value))


def _object(key, value):
    if list(value.members) == [ENUM_VALUE]:
        return Node(key, said(value.members[ENUM_VALUE]))
    return Node(key, problem="it is an object of class %s" % value.short)


def _list(key, value):
    if any(isinstance(item, (nrbf.Instance, list, bytes)) for item in value):
        return Node(key, problem="it is a list of %d objects" % len(value))
    return Node(key, ", ".join(said(item) for item in value))


def said(value):
    """A member's value as a slave's nodes show it."""
    return "null" if value is None else str(value)
