"""Reader for .NET binary serialisation, the form of the EtherCAT payload.

The format is Microsoft's and published as [MS-NRBF]; this follows that
document's records and nothing else, so no vendor code is involved in reading
what a project says of its EtherCAT network (SPEC 5.1, 9.4).

A stream is a run of records: class instances with their members, strings,
arrays, and references from one to another by object id. What comes out is
those objects with every reference followed: an `Instance` per class
instance, a list per array, and plain values for the rest. Two members that
referred to one object hold the same Python object, and an object graph may
hold cycles.

The records are parsed once, by smcint/project/nrbfrecords.py, into tokens
that say which object and member each value fills; this only puts those
values in place. A token names its owner by id, so nothing here recurses
however deep the objects nest.
"""
from dataclasses import dataclass, field

from smcint.project import nrbfrecords as records
from smcint.project.errors import CodecError

_FILLED = (records.PRIMITIVE_VALUE, records.PRIMITIVE, records.STRING,
           records.NULL, records.REFERENCE) + records.CLASS_RECORDS \
    + records.ARRAY_RECORDS


@dataclass(eq=False)
class Instance:
    """One class instance: the class name as serialised, its members, and
    the object id the stream gave it, which is what the tokens of
    smcint/project/nrbfrecords.py name it by."""

    cls: str
    members: dict = field(default_factory=dict)
    identity: int | None = None

    @property
    def short(self):
        """The class name without namespace, assembly or type arguments."""
        return self.cls.split("[")[0].split(",")[0].rpartition(".")[2]

    def get(self, name, default=None):
        return self.members.get(name, default)


def parse(data):
    """The root object of a stream."""
    tokens, _rest = records.read(data)
    objects, containers, names = {}, {}, {}
    references = []
    root_id = first = None
    for token in tokens:
        if token.kind == records.HEADER:
            root_id = token.fields[0]
        if token.kind not in _FILLED:
            continue
        value = _value(token, objects, containers, names)
        if token.kind == records.REFERENCE:
            # Its object may come later; the member takes its place now so
            # that the members stay in the order the stream gives them.
            references.append((token, value))
            if token.owner is not None:
                containers[token.owner][token.key] = None
        elif token.owner is not None:
            containers[token.owner][token.key] = value
        elif first is None:
            first = value
    for token, wanted in references:
        if wanted not in objects:
            raise CodecError("the payload refers to object %d, which none of "
                             "its records holds" % wanted)
        if token.owner is not None:
            containers[token.owner][token.key] = objects[wanted]
    return objects.get(root_id, first)


def _value(token, objects, containers, names):
    """What a token stands for; an object or array is registered under its
    id, empty, for the tokens after it to fill."""
    kind, fields = token.kind, token.fields
    if kind in (records.PRIMITIVE_VALUE, records.PRIMITIVE):
        return fields[1]
    if kind == records.NULL:
        return None
    if kind == records.REFERENCE:
        return fields[0]
    if kind == records.STRING:
        made = fields[1]
    elif kind == records.CLASS_WITH_ID:
        made = Instance(names[fields[1]], identity=fields[0])
        containers[fields[0]] = made.members
    elif kind in records.CLASS_RECORDS:
        made = Instance(fields[1], identity=fields[0])
        containers[fields[0]] = made.members
    elif kind == records.PRIMITIVE_ARRAY:
        values = fields[3]
        made = values if isinstance(values, bytes) else list(values)
    else:
        made = [None] * records.element_count(token)
        containers[fields[0]] = made
    if kind in records.CLASS_RECORDS:
        names[fields[0]] = made.cls
    objects[fields[0]] = made
    return made
