"""Which entities of the index are a program, and whose.

A *program root* is whatever owns a set of units: a controller in a project
file, the top entity in a library project, a referenced library inside either.
The index shows one as the parent of the POU group and of the data group.

Everything is found by type and subtype (see smcint/project/index.py).
"""
from dataclasses import dataclass

GROUP = "Group"
POUS = "IecPous"
DATA = "IecData"
# Every library a project references sits under one of these, its own units
# and data with it.
REFERENCED = "ReferredLibraries"

PROGRAM = "program"
FUNCTION_BLOCK = "function_block"
FUNCTION = "function"
KINDS = {"Program": PROGRAM, "FunctionBlock": FUNCTION_BLOCK,
         "Function": FUNCTION}

VARIABLES = "Variables"
GLOBAL = "Global"
BODY = "PouBody"
STRUCTURED_TEXT = "StructuredText"
DATA_TYPE = "DataType"

NAMESPACE = "namespace"
USING = "usingNamespaces"


@dataclass(frozen=True)
class Unit:
    """One program, function block or function."""

    kind: str
    entity: object

    @property
    def name(self):
        return self.entity.name

    @property
    def namespace(self):
        return self.entity.attributes.get(NAMESPACE, "")

    @property
    def using(self):
        """The namespaces the unit imports; the index keeps one a line."""
        listed = self.entity.attributes.get(USING, "")
        return tuple(line.strip() for line in listed.splitlines()
                     if line.strip())

    @property
    def tables(self):
        return self.entity.child(VARIABLES)

    @property
    def bodies(self):
        return self.entity.child(BODY)


@dataclass(frozen=True)
class ProgramRoot:
    entity: object
    referenced: bool
    units: tuple
    data_types: tuple
    global_tables: tuple


def program_roots(top):
    """Every program root in the index, in index order."""
    return [_root(entity) for entity in top.walk()
            if entity.child(GROUP, POUS) or entity.child(GROUP, DATA)]


def _root(entity):
    units = [Unit(KINDS[node.type], node)
             for group in entity.child(GROUP, POUS)
             for node in group.walk() if node.type in KINDS]
    data = [node for group in entity.child(GROUP, DATA)
            for node in group.children]
    return ProgramRoot(
        entity=entity,
        referenced=any(node.type == REFERENCED
                       for node in entity.ancestors()),
        units=tuple(units),
        data_types=tuple(node for node in data if node.type == DATA_TYPE),
        global_tables=tuple(node for node in data
                            if node.type == VARIABLES
                            and node.subtype == GLOBAL))
