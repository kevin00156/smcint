"""The index: the one entry that says what every other entry is (SPEC 5.1).

`<solution id>.oem` is an XML tree of entities. An entity's content, when it
has any, is in the entries named `<id>.<extension>`; the extension says nothing
reliable about the format (line-oriented text and JSON are both found under
`.xml`), so a payload is identified by the entity's type and subtype and never
by its name.

Everything is classified by `type` and `subtype`. The `name` of a folder or of
a table is whatever language the IDE that saved the project was running in.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from smcint.project.container import INDEX_SUFFIX
from smcint.project.errors import IndexFormatError

# The extension the payloads smcint decodes are stored under. An entity can
# own entries under other extensions as well (a body has its bookmarks next to
# it); those are carried and never read.
CONTENT = "xml"


@dataclass(eq=False)
class Entity:
    """One node of the index. Two nodes are never equal, only identical."""

    type: str
    subtype: str
    name: str
    id: str
    attributes: dict
    parent: "Entity | None" = None
    children: list = field(default_factory=list)

    def ancestors(self):
        node = self.parent
        while node is not None:
            yield node
            node = node.parent

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()

    def child(self, type_, subtype=None):
        """The children of one type, and of one subtype when given."""
        return [node for node in self.children if node.type == type_
                and (subtype is None or node.subtype == subtype)]


class Project:
    """A container read through its index."""

    def __init__(self, container):
        self.container = container
        self._entries = _entries_by_id(container.names())
        self.top = parse_index(
            container.read(container.solution_id + INDEX_SUFFIX))

    def payload(self, entity):
        """The entity's content, or None when it has none."""
        if CONTENT not in self.entries_of(entity):
            return None
        return self.container.read("%s.%s" % (entity.id, CONTENT))

    def entries_of(self, entity):
        """The extensions of every entry this entity owns."""
        return self._entries.get(entity.id, [])


def _entries_by_id(names):
    found = {}
    for name in sorted(names):
        owner, dot, extension = name.rpartition(".")
        if dot and "/" not in name:
            found.setdefault(owner, []).append(extension)
    return found


def parse_index(data):
    """The top entity of an index entry."""
    try:
        root = ET.fromstring(data.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise IndexFormatError("the index is not readable XML: %s"
                               % exc) from exc
    tops = root.findall("Entity")
    if len(tops) != 1:
        raise IndexFormatError("the index holds %d top entities, not one"
                               % len(tops))
    return _entity(tops[0], None)


def _entity(element, parent):
    attributes = dict(element.attrib)
    node = Entity(type=attributes.get("type", ""),
                  subtype=attributes.get("subtype", ""),
                  name=attributes.get("name", ""),
                  id=attributes.get("id", ""),
                  attributes=attributes, parent=parent)
    holder = element.find("ChildEntities")
    node.children = [_entity(child, node)
                     for child in (holder if holder is not None else ())]
    return node
