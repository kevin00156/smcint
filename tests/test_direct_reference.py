"""A project written by smcint, judged by what the IDE wrote (SPEC D9).

Writing a project and reading it back with the same code proves that the
two halves of that code agree, and nothing about the IDE. So the judge here
is a pair of states the IDE itself saved (tests/fixtures/README.md): the
text of the later one, written onto the earlier one, must give what the IDE
gave. That is held to in the content, in the lines and nodes of every
payload the text decides, in the index nodes of every unit, and in the
entries each of them owns.

What is not compared is what no text decides: ids, dates, where a variable
that is not a pin stands among the others, and where a type stands.
"""
import os
import re
import shutil
from collections import Counter
from dataclasses import replace

import pytest

from smcint.project import datatypes, units, variables
from smcint.reach import where
from smcint.reach.direct import import_directly
from smcint.sync import direct
from smcint.sync.content import PINS, qualified
from smcint.sync.export import export
from smcint.sync.snapshot import Snapshot
from tests.projects import ROOT, open_project
from tests.worlds import world

STEPS = [("ide-saved.smc2", "ide-imported.smc2"),
         ("ide-imported.smc2", "ide-added.smc2"),
         ("ide-added.smc2", "ide-deleted.smc2")]
# An attribute of a data type that the IDE renumbers by a rule of its own
# when a structure is added; no text says it.
RENUMBERED = "Order"
HAS_RESULT = re.compile(r'<EntityBuildResult TrackingId="([^"]+)">.*?'
                        r"<HasResult>(\w+)</HasResult>", re.DOTALL)


def every_kind(monkeypatch):
    """Have every kind of change written everywhere, whatever the table
    says of it: what is judged here is the writing, not which of it is
    let out."""
    everywhere = frozenset({direct.FILE, direct.STORE, direct.LIBRARY})
    for name, kind in direct.KINDS.items():
        monkeypatch.setitem(direct.KINDS, name,
                            replace(kind, passed=everywhere))


class Step:
    """One pair of states: the earlier one written to with the later
    one's text, and the later one."""

    def __init__(self, before, after, tmp_path):
        self.reference = open_project(os.path.join(ROOT, "demo", after))
        text = str(tmp_path / "text")
        export(self.reference, text)
        path = str(tmp_path / "Line.smc2")
        shutil.copyfile(os.path.join(ROOT, "demo", before), path)
        surroundings = world(tmp_path / "store")
        place = where.place(path, None, surroundings)
        self.outcome = import_directly(place, text, None, surroundings)
        self.written = place.project()


@pytest.fixture(params=STEPS, ids=[after for _before, after in STEPS])
def step(request, tmp_path, monkeypatch):
    every_kind(monkeypatch)
    return Step(*request.param, tmp_path)


def root_of(project):
    (root,) = [root for root in units.program_roots(project.top)
               if not root.referenced]
    return root


def by_name(project):
    """Every unit of the controller by its qualified name."""
    return {qualified(unit.namespace, unit.name): unit
            for unit in root_of(project).units}


def shape(entity):
    """An entity as far as it can be compared: what it is, which
    attributes it has, and the same of everything under it."""
    return (entity.type, entity.subtype, sorted(entity.attributes),
            [shape(child) for child in entity.children])


def owned(project, entity):
    """The extensions of the entries an entity and each one under it own,
    in index order."""
    return [(node.type, node.subtype, sorted(project.entries_of(node)))
            for node in entity.walk()]


def lines(project, entity):
    """A variable table as it is compared: the lines that are not
    variables and the pins, in their order, and the other variables each
    for itself."""
    table = variables.decode(project.payload(entity))
    pins = [line.cells for line in table.variables()
            if line.get(variables.SECTION) in PINS]
    others = Counter(line.cells for line in table.variables()
                     if line.get(variables.SECTION) not in PINS)
    frame = [line.cells for line in table.lines
             if line.mark != variables.VARIABLE]
    return frame, pins, others


def types(project, entity):
    """The types of a payload by name, each with its attributes and its
    members' in order."""
    def plain(node):
        return ({name: value for name, value in node.attributes.items()
                 if name != RENUMBERED}, [plain(child)
                                          for child in node.children])
    (folder,) = datatypes.decode(project.payload(entity))
    return {node.get("Name"): plain(node) for node in folder.children}


def test_the_import_is_ok_and_leaves_nothing(step):
    assert step.outcome.ok, step.outcome.error
    assert step.outcome.data["left"] == []
    assert step.outcome.data["sent"] or step.outcome.data["deleted"]


def test_the_project_reads_as_the_ide_s_does(step):
    written, reference = Snapshot(step.written), Snapshot(step.reference)

    assert [item.path for item in written.items] \
        == [item.path for item in reference.items]
    assert [item.content.differing(theirs.content)
            for item, theirs in zip(written.items, reference.items)] \
        == [[] for _item in reference.items]
    assert written.not_synced == reference.not_synced


def test_every_unit_has_the_index_nodes_the_ide_gave_it(step):
    written, reference = by_name(step.written), by_name(step.reference)

    assert list(written) == list(reference)
    assert {name: shape(unit.entity) for name, unit in written.items()} \
        == {name: shape(unit.entity) for name, unit in reference.items()}


def test_every_unit_says_of_itself_what_the_ide_had_it_say(step):
    def said(unit):
        return {name: unit.entity.attributes.get(name)
                for name in ("name", "namespace", "usingNamespaces", "DN",
                             "comment", "version")}

    assert {name: said(unit) for name, unit
            in by_name(step.written).items()} \
        == {name: said(unit) for name, unit
            in by_name(step.reference).items()}


def test_every_unit_owns_the_entries_the_ide_gave_it(step):
    written, reference = by_name(step.written), by_name(step.reference)

    assert {name: owned(step.written, unit.entity)
            for name, unit in written.items()} \
        == {name: owned(step.reference, unit.entity)
            for name, unit in reference.items()}


def test_no_entry_is_left_without_an_owner_but_the_ones_the_ide_left(step):
    def ownerless(project):
        ids = {entity.id for entity in project.top.walk()}
        return sorted(name for name in project.container.names()
                      if "/" not in name
                      and name.rpartition(".")[0] not in ids)

    assert ownerless(step.written) == ownerless(step.reference)


def test_every_variable_table_holds_the_lines_the_ide_wrote(step):
    def tables(project):
        found = {name: lines(project, unit.tables[0])
                 for name, unit in by_name(project).items()
                 if unit.bodies[0].subtype == units.STRUCTURED_TEXT}
        found["global"] = lines(project, root_of(project).global_tables[0])
        return found

    assert tables(step.written) == tables(step.reference)


def test_every_body_and_setting_is_the_payload_the_ide_wrote(step):
    def payloads(project):
        return {(name, node.type): project.payload(node)
                for name, unit in by_name(project).items()
                for node in unit.entity.children if node.type != "Variables"}

    assert payloads(step.written) == payloads(step.reference)


def test_every_data_type_is_the_node_the_ide_wrote(step):
    (written,) = root_of(step.written).data_types
    (reference,) = root_of(step.reference).data_types

    assert types(step.written, written) == types(step.reference, reference)


def test_the_build_results_are_marked_as_the_ide_marks_them(step):
    def results(project):
        (name,) = [name for name in project.container.names()
                   if name.endswith(".NexBuildResults")]
        return dict(HAS_RESULT.findall(
            project.container.read(name).decode("utf-8")))

    written, reference = results(step.written), results(step.reference)

    assert {identity: has for identity, has in written.items()
            if identity in reference} \
        == {identity: has for identity, has in reference.items()
            if identity in written}
    assert set(reference.values()) == {"true", "false"}
