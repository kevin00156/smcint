"""The file that declares every synced thing of a project.

Only for the tests: no command sends a whole project, since the import is
given only what differs. It is the shortest way from a project to the XML of
each of its units, with what the project keeps of them (SPEC D5) and with
nothing from a text tree in between.
"""
from smcint.iecxml.document import document
from smcint.sync import kept
from smcint.sync.content import qualified
from smcint.sync.snapshot import DATA_TYPES, GLOBAL_VARIABLES, Snapshot
from tests import xmltree


def whole(project):
    """The bytes of that file."""
    entries = {"units": [], "types": [], "variables": []}
    for item in Snapshot(project).items:
        _ENTRIES.get(item.kind, _unit)(entries, item.content, item.kept())
    return document(**entries)


def tree(project):
    return xmltree.parse(whole(project))


def _unit(entries, said, held):
    entries["units"].append((said, held))


def _global_variables(entries, said, held):
    entries["variables"].extend(
        (variable, held.get(variable.name, kept.Variable()))
        for variable in said.variables)


def _data_types(entries, said, held):
    entries["types"].extend(
        (type_, held[qualified(type_.namespace, type_.name)])
        for type_ in said.types)


_ENTRIES = {GLOBAL_VARIABLES: _global_variables, DATA_TYPES: _data_types}
