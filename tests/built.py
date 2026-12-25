"""Projects made in memory, for what no fixture may hold.

tests/fixtures/README.md lists what the published fixtures do not cover: a
protected unit, a referenced library, a library project, the XML form of a
variable table. A test that needs one builds the index and the payloads here,
from nothing but the format.
"""
import itertools
import xml.etree.ElementTree as ET

from smcint.project.index import Project

SOLUTION = "00000000-0000-0000-0000-000000000000"
BODY = ('<StructuredTextModel xmlns="http://schemas.datacontract.org/2004/07/'
        'Omron.Cxap.Modules.StructuredText.Core" xmlns:i="http://www.w3.org/'
        '2001/XMLSchema-instance"><Text>%s</Text></StructuredTextModel>')
PROTECTED = ('<StructuredTextModel i:type="a:string" xmlns="http://schemas.'
             'datacontract.org/2004/07/Omron.Cxap.Modules.StructuredText.Core"'
             ' xmlns:a="http://www.w3.org/2001/XMLSchema" xmlns:i="http://www.'
             'w3.org/2001/XMLSchema-instance">&lt;EncryptedFile&gt;AAAA&lt;/'
             'EncryptedFile&gt;</StructuredTextModel>')
TABLE_HEAD = ("[SLWD version=1.0]\r\n_EN=Variables\r\n"
              "+GN=VAR\tGVT=DefaultGroup\r\n")
TYPES = ('﻿<?xml version="1.0" encoding="utf-8"?>\r\n<data Version="1">'
         '\r\n  <DataType Name="Types" BaseType="">%s\r\n  </DataType>\r\n'
         '</data>')

_ids = itertools.count(1)


class MemoryContainer:
    """A container that was never on disk."""

    def __init__(self, entries):
        self.solution_id = SOLUTION
        self._entries = entries

    def names(self):
        return list(self._entries)

    def read(self, name):
        return self._entries[name]


def entity(type_, subtype="", name="", children=(), payload=None,
           entries=None, **attributes):
    """One index entity, as a nested description `project` turns into XML.

    `payload` is the text of its content entry. `entries` are the entries
    it owns under other extensions, as `{extension: bytes}`.
    """
    return {"type": type_, "subtype": subtype, "name": name,
            "children": list(children), "payload": payload,
            "entries": entries or {}, "attributes": attributes}


def table(*rows):
    """A line-format variable table holding these `++` rows."""
    return TABLE_HEAD + "".join("++" + row + "\r\n" for row in rows)


def unit(type_, name, rows=(), text="", body_subtype="StructuredText",
         body=None, **attributes):
    """A program, function block or function with one table and one body."""
    return entity(type_, body_subtype, name, **attributes, children=[
        entity("Variables", body_subtype, "v", payload=table(*rows)),
        entity("PouBody", body_subtype, "b",
               payload=BODY % text if body is None else body)])


def program_root(type_, name, units=(), data=()):
    """Whatever owns units: a controller, or a library."""
    return entity(type_, "", name, children=[
        entity("Group", "IecPous", "p", children=[
            entity("Group", "IecPrograms", "g", children=units)]),
        entity("Group", "IecData", "d", children=data)])


def library(name, units=()):
    """A referenced library, to be put among a controller's children."""
    return entity("ReferredLibraries", "Nex", "r", children=[
        program_root("Library", name, units)])


def project(*children, top_type="Solution"):
    """A project whose top entity holds these."""
    entries = {}
    root = ET.Element("sysmac", schemaVersion="1")
    _emit(root, entity(top_type, "", "Built", children=children), entries)
    entries[SOLUTION + ".oem"] = ET.tostring(root, encoding="utf-8")
    return Project(MemoryContainer(entries))


def _emit(parent, described, entries):
    identity = "e%d" % next(_ids)
    node = ET.SubElement(parent, "Entity", type=described["type"],
                         subtype=described["subtype"], id=identity,
                         name=described["name"], **described["attributes"])
    holder = ET.SubElement(node, "ChildEntities")
    if described["payload"] is not None:
        entries[identity + ".xml"] = described["payload"].encode("utf-8")
    for extension, data in described["entries"].items():
        entries["%s.%s" % (identity, extension)] = data
    for child in described["children"]:
        _emit(holder, child, entries)
