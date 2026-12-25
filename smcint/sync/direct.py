"""direct: what an import writes into a project no IDE has open (SPEC D9,
6.1).

With no IDE on the project, the text reaches it as changed entries: a
payload rewritten, added or removed, and the index edited where a unit comes
or goes. This says which, for the same pairs and by the same steps as the
plan of an import through the IDE (smcint/sync/plan.py). It reads the
project and the text and writes nothing; smcint/reach/direct.py does the
writing.

The IDE is the judge of what may be written, not this code reading back its
own work. So every change is of a *kind*, and a kind is written only where
the IDE has taken it: `KINDS` says what that took, and for which of the
places a project can be in. A kind the IDE has not been seen to take is let
out only on a bet SPEC 9.2 names, and the import says so when it writes
one. A change of any other kind is refused by name, and one refusal means
nothing at all is written (SPEC D9).

Whatever is written, the controller's build results are taken away with it
(smcint/project/buildstate.py): the IDE's ordinary Build believes them.
"""
import contextlib
import uuid
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime
from functools import partial

from smcint.project import body, buildstate, creation, datatypes, index, \
    indexedit, tasks, units, variables
from smcint.project.container import INDEX_SUFFIX
from smcint.project.errors import CodecError
from smcint.sync import content, reading, settingsfiles, settingswrite, \
    taskruns, writing
from smcint.sync.compare import read
from smcint.sync.outcome import WARNING
from smcint.sync.plan import UNIT_AS_MADE, Refusal, drafted, tree_label
from smcint.sync.snapshot import DATA_TYPES, GLOBAL_VARIABLES

BODY = "body"
TABLE = "variable_table"
ATTRIBUTES = "unit_attributes"
GLOBALS = "global_variables"
TYPES = "data_types"
NEW_PROGRAM = "new_program"
NEW_FUNCTION_BLOCK = "new_function_block"
NEW_FUNCTION = "new_function"
DELETED_UNIT = "deleted_unit"
SLAVE_VALUES = "slave_values"
AXIS_PARAMETERS = "axis_parameters"
GROUP_PARAMETERS = "axes_group_parameters"
SETUP_VALUES = "controller_setup_values"
TASK_PROGRAMS = "task_programs"
INLINE_TEXT = "inline_text"
LADDER_TABLE = "ladder_variable_table"

# The places a project can be in when it is written.
FILE = "file"
STORE = "store"
LIBRARY = "library"
_PLACES = {FILE: "a project file", STORE: "a project of the IDE's store",
           LIBRARY: "a library project"}

LABEL = "DN"


@dataclass(frozen=True)
class Kind:
    """One kind of change. `what` is how a refusal names it, and `passed`
    the places where the IDE has taken it. A kind with a `bet` is let out
    where the IDE has not yet been seen to take it, on the bet of SPEC 9.2
    it names, and an import that writes it says so."""

    what: str
    passed: frozenset
    bet: str | None = None


_TAKEN = frozenset({FILE, STORE})

# What "passed" means, and where each kind did, on Sysmac Studio 1.63
# (SPEC 9.1 F45 to F48).
#
# A demo project that the IDE had built was written to with one change of
# every kind at once, and opened in the IDE. Its ordinary Build, the first
# thing asked of it, reported no error, and so did a Rebuild. After the IDE
# saved, `compare` found the project to be what the text says, and no entry
# smcint had written had been rewritten: what the IDE changed was its own
# bookkeeping. With an error seeded in a body, written into a project every
# build result of which stood, the first Build reported that error. What
# stands above each kind is what the text held of it.
#
# That was done in each place a project is opened from: a project file the
# IDE was given by path and copied into its store, a project file an IDE
# managing projects in their files opened through its own dialog, and an
# entry of the store opened from the IDE's project list.
#
# In a library project: nothing (SPEC 9.2 B11).
KINDS = {
    # A line changed in a program, a function and a function block.
    BODY: Kind("the body of a unit", _TAKEN),
    # A variable added, one removed, one made RETAIN and one no longer, a
    # comment changed; a pin put between two others, with an initial
    # value; ENO taken out of a function; a function's first internal
    # variable.
    TABLE: Kind("the variables of a unit", _TAKEN),
    # A function moved to another namespace and called from there; a
    # namespace imported, and one no longer. A name spelled otherwise is
    # refused: nothing was renamed.
    ATTRIBUTES: Kind("the namespace or imports of a unit", _TAKEN),
    # New ones with an address, a publication, an initial value, RETAIN,
    # CONSTANT and a type of the project's; a value and a comment changed;
    # two removed.
    GLOBALS: Kind("global variables", _TAKEN),
    # A new structure, enumeration and union; a member added, one removed,
    # a comment changed, a name added to an enumeration; a type removed.
    TYPES: Kind("data types", _TAKEN),
    # Each new unit once with its table and body named as a unit beside it
    # has them and once as creation.py names them. The build put its
    # output into the holders they came with.
    NEW_PROGRAM: Kind("a new program", _TAKEN),
    NEW_FUNCTION_BLOCK: Kind("a new function block", _TAKEN),
    NEW_FUNCTION: Kind("a new function", _TAKEN),
    # A program that no task runs, and a function block. The IDE took
    # their build results out of its lists by itself.
    DELETED_UNIT: Kind("the deletion of a unit", _TAKEN),
    # Opened and built in the IDE with no error, never seen read by it
    # (SPEC 9.2 B18, 9.1 F79): a slave's address, an axis's units numerator
    # and an axes group's axes, written into copies of a sample and of a
    # store project, exported again as the text that was given (F76).
    SLAVE_VALUES: Kind("the values of an EtherCAT slave", _TAKEN, "B18"),
    AXIS_PARAMETERS: Kind("the parameters of an axis", _TAKEN, "B18"),
    GROUP_PARAMETERS: Kind("the parameters of an axes group", _TAKEN,
                           "B18"),
    # Which memory areas for CJ-series units a controller has: written
    # into a project of the store, with global variables at addresses in
    # them. The IDE rebuilt it with no error with the areas on, and with
    # one turned off named each variable in it (SPEC 9.1 F102).
    SETUP_VALUES: Kind("the values of a page of the controller's setup",
                       _TAKEN),
    # Written as the IDE holds a task's programs (smcint/sync/taskruns.py).
    # An IDE has rebuilt a project so written, which does not show that it
    # runs them (SPEC 9.2 B20).
    TASK_PROGRAMS: Kind("the programs of a task", _TAKEN, "B20"),
    # A box changed and a line added to one, in a project file, on Sysmac
    # Studio 1.68 (SPEC 9.1 F108): Check All Programs and a Rebuild found
    # the error seeded in the box at its line and column and, for the
    # clean change, what they found before it; saved by the IDE, the body
    # was as smcint wrote it. Into a project of the store by import
    # --reopen, the IDE closing it around the writing: Build and Rebuild
    # the same, and saved back as written; with no IDE on it, a box
    # written and a Rebuild on a copy the same (SPEC 9.1 F115).
    INLINE_TEXT: Kind("the texts of the inline boxes of a ladder unit",
                      _TAKEN),
    # The variable table of a ladder program, written as a program's in
    # Structured Text is: its groups are the same. A variable added and
    # used in a box, a comment and an initial value changed, two removed,
    # in a project file, on Sysmac Studio 1.68: built and saved back (SPEC
    # 9.1 F109, F113). Into a project of the store by import --reopen:
    # the same (F115); with no IDE on it, not tried, the writing being the
    # same.
    LADDER_TABLE: Kind("the variables of a ladder unit", _TAKEN),
}

_NEW = {units.PROGRAM: NEW_PROGRAM,
        units.FUNCTION_BLOCK: NEW_FUNCTION_BLOCK,
        units.FUNCTION: NEW_FUNCTION}
_LISTED = {GLOBAL_VARIABLES: GLOBALS, DATA_TYPES: TYPES}
_SETTINGS = {settingsfiles.ETHERCAT_SLAVE: SLAVE_VALUES,
             settingsfiles.AXIS: AXIS_PARAMETERS,
             settingsfiles.AXES_GROUP: GROUP_PARAMETERS,
             settingsfiles.CONTROLLER_SETUP: SETUP_VALUES}
_NOTHING = {GLOBAL_VARIABLES: content.Globals(()),
            DATA_TYPES: content.Types(())}


@dataclass(frozen=True)
class Plan:
    """What to do, and the entries that do it.

    `outcome.data` holds `send`, `delete` and `refused` as the plan of an
    import through the IDE does. `changes` is `{entry name: bytes}`, with
    None for an entry that goes; it is empty when there is nothing to do
    and when anything was refused. `remarks` are what whoever writes the
    changes has to tell the user once they are written.
    """

    outcome: object
    changes: dict
    remarks: tuple = ()


def plan(project, sync_dir, place=FILE, now=None, new_id=None):
    """`place` is where the project is, `FILE` or `STORE`. `now` dates the
    entities that are made and `new_id` names them; a test hands in its
    own of both."""
    way = _Write(project, sync_dir, place, now or datetime.now(),
                 new_id or (lambda: str(uuid.uuid4())))
    outcome = drafted(project, sync_dir, way)
    if not outcome.ok:
        return Plan(outcome, {})
    return Plan(outcome, way.finished(), tuple(way.remarks))


def deletions(project, gone, place=FILE, now=None, new_id=None):
    """The entries that take these units (smcint/project/units.py) out of
    the project, as an import that deletes them writes them; for `delete`
    (smcint/sync/deleting.py), which has chosen them. Raises `Refusal`
    where no deletion is written."""
    way = _Write(project, None, place, now or datetime.now(),
                 new_id or (lambda: str(uuid.uuid4())))
    _allowed(DELETED_UNIT, way.place)
    for unit in gone:
        _drop_unit(way, unit)
    return way.finished()


def kinds_of(old, said):
    """The kinds of change that turn one unit's content into another's."""
    renamed = replace(old, name=said.name, namespace=said.namespace,
                      using=said.using)
    found = {ATTRIBUTES: renamed != old,
             TABLE: content.DECLARATION in renamed.differing(said),
             BODY: content.BODY in old.differing(said)}
    return [kind for kind, differs in found.items() if differs]


def _allowed(kind, place):
    if place not in KINDS[kind].passed:
        raise Refusal(
            "smcint does not yet write %s into %s that no IDE has open; "
            "open it in Sysmac Studio and import again, and it goes in "
            "through the IDE" % (KINDS[kind].what, _PLACES[place]))


@contextlib.contextmanager
def _refusing():
    """What a payload cannot take is a refusal of the thing it was for."""
    try:
        yield
    except (writing.Unwritable, CodecError) as exc:
        raise Refusal(str(exc)) from exc


class _Write:
    """The way that writes the project's entries.

    A unit is changed where it stands, its namespace and its variables
    too: no change needs the unit to be made again.
    """

    def remakes(self, _pair, _old, _said):
        return False

    def runs(self, task, runs, _gone):
        _allowed(TASK_PROGRAMS, self.place)
        programs = {unit.entity.name: (unit.entity.subtype,
                                       unit.entity.attributes.get(
                                           tasks.TRACKING_ID, ""))
                    for unit in self.root.units if unit.kind == units.PROGRAM}
        programs.update(self._made)
        missing = [name for name in runs if name not in programs]
        if missing:
            raise Refusal("%s is no program this import writes or the "
                          "project has, so no task can run it"
                          % missing[0])
        with _refusing():
            payload, edits, entries = taskruns.written(
                self.project, task, runs, programs, self.now, self.new_id)
            self._settings.renew_compare_id()
        self.put(task.entity, payload)
        self.changes.update(entries)
        self._index.extend(edits)
        remark = (WARNING, (
            "%s were written, and Sysmac Studio has not yet been seen to "
            "take that: open the project and build it before "
            "it goes to a controller" % "The programs of a task"))
        if remark not in self.remarks:
            self.remarks.append(remark)

    def add(self, _pair, _said):
        """The IDE adds a slave, an axis and an axes group, from a file of
        its own (smcint/sync/adding.py), and a unit of the CPU rack in the
        rack's editor (smcint/sync/rackunits.py). An IDE smcint started
        would save the project under the name of its copy (SPEC 9.1 F87),
        so a project no IDE has open gets none."""
        raise Refusal(
            "Sysmac Studio adds a slave, an axis, an axes group and a unit "
            "of the CPU rack, and smcint has it do so only in a project it "
            "has open: open the project in Sysmac Studio and import again")

    def settle(self, _snapshot, _added):
        return self._settings.clashes()

    def __init__(self, project, sync_dir, place, now, new_id):
        self.project = project
        self.sync_dir = sync_dir
        self.now = now
        self.new_id = new_id
        self.changes = {}
        self.remarks = []
        self._place = place
        self._index = []
        self._listed = {}
        self._entities = {entity.id: entity for entity in project.top.walk()}
        self._settings = settingswrite.Writer(project, new_id)
        # {name: (subtype, tracking id)} of the programs this import makes.
        self._made = {}
        self.runs_wanted = {}

    @property
    def place(self):
        """Where the project is, for `KINDS`. A library project's units
        hang from its top entity, whatever holds the project."""
        return LIBRARY if self.root.entity is self.project.top \
            else self._place

    @property
    def root(self):
        """The controller whose program the text is. The plan is drafted
        only for a project with one."""
        return next(root for root in units.program_roots(self.project.top)
                    if not root.referenced)

    def take(self, _slot, pair, said, _read_kept):
        if pair.kind in _LISTED:
            return self._listing(pair)
        wanted = [_NEW[pair.kind]] if pair.item is None \
            else kinds_of(pair.item.content, said)
        for kind in wanted:
            _allowed(kind, self.place)
        with _refusing():
            for kind in wanted:
                _WRITERS[kind](self, pair, said)

    def drop(self, pair, _row):
        if pair.kind in _LISTED:
            return self._listing(pair)
        _allowed(DELETED_UNIT, self.place)
        _delete_unit(self, pair)

    def change(self, pair, changes):
        if pair.kind == settingsfiles.RACK_UNIT:
            raise Refusal(UNIT_AS_MADE)
        kind = _SETTINGS[pair.kind]
        _allowed(kind, self.place)
        with _refusing():
            self._settings.change(pair.kind, pair.item, changes)
        self._bet(kind)

    def _bet(self, kind):
        """Say once that a kind the IDE has not been seen to take was
        written."""
        bet = KINDS[kind].bet
        remark = (WARNING, (
            "%s were written, and Sysmac Studio has not yet been seen to "
            "take that: open the project and build it before "
            "it goes to a controller" % (KINDS[kind].what[:1].upper()
                                           + KINDS[kind].what[1:])))
        if bet and remark not in self.remarks:
            self.remarks.append(remark)

    def ladder(self, _unit, changed):
        if changed.boxes:
            _allowed(INLINE_TEXT, self.place)
        if changed.table:
            _allowed(LADDER_TABLE, self.place)
        for entity, data in changed.boxes.items():
            self.put(entity, data)
        if changed.table:
            self.put(*changed.table)

    def _listing(self, pair):
        """Write one listing file's payloads, the first time one of its
        names comes by. Each of them has changed for the same reason, so
        each is refused for the reason the first was."""
        if pair.kind not in self._listed:
            self._listed[pair.kind] = self._written(pair)
        if self._listed[pair.kind] is not None:
            raise Refusal(self._listed[pair.kind])

    def _written(self, pair):
        """Why the file could not be written, or None when it was."""
        said = read(pair, self.sync_dir) if pair.path else _NOTHING[pair.kind]
        try:
            _allowed(_LISTED[pair.kind], self.place)
            with _refusing():
                _WRITERS[_LISTED[pair.kind]](self, pair, said)
        except Refusal as exc:
            return str(exc)
        return None

    def put(self, entity, data):
        self.changes[_entry(entity.id)] = data

    def edit(self, change):
        """An edit of the index, to be made after the ones before it."""
        self._index.append(change)

    def unit(self, pair):
        """The project's unit behind a pair, as smcint/project/units.py
        has it. The unit's own entity is the first the item was read
        from."""
        return units.Unit(pair.kind, self._entities[pair.item.sources[0]])

    def finished(self):
        """Every entry that changes: the payloads, the index when a unit
        came, went or changed its namespace or imports or a setting's label
        follows a value, and then the build results, which hold for nothing
        once anything has changed."""
        changes = dict(self.changes, **self._settings.payloads)
        container = self.project.container
        edits = self._index + self._settings.index
        if edits:
            name = container.solution_id + INDEX_SUFFIX
            text = container.read(name).decode("utf-8")
            for change in edits:
                text = change(text)
            changes[name] = text.encode("utf-8")
        name = buildstate.entry_of(self.root.entity)
        if changes and name in container.names():
            data = container.read(name)
            stale = buildstate.without_results(
                data, buildstate.program_of(self.root.entity))
            if stale != data:
                changes[name] = stale
        return changes


def _entry(identity):
    return "%s.%s" % (identity, index.CONTENT)


def _write_body(way, pair, said):
    (entity,) = way.unit(pair).bodies
    way.put(entity, body.splice(said.body, way.project.payload(entity)))


def _write_table(way, pair, said):
    (entity,) = way.unit(pair).tables
    payload = way.project.payload(entity)
    table = writing.unit_table(said, entity.subtype,
                               variables.decode(payload))
    way.put(entity, variables.encode(table, payload))


def _write_attributes(way, pair, said):
    entity = way.unit(pair).entity
    if said.name != entity.name:
        raise writing.Unwritable(
            "the text spells its name %s, and smcint does not yet rename a "
            "unit in a project no IDE has open" % said.name)
    wanted = dict(_attributes(said),
                  **{LABEL: tree_label(said.name, said.namespace)})
    way.edit(partial(
        indexedit.with_attributes, identity=entity.id,
        changes={name: wanted.get(name)
                 for name in (units.NAMESPACE, units.USING, LABEL)
                 if wanted.get(name) != entity.attributes.get(name)}))


def _attributes(said):
    """What the index says of a unit that its file says too, as it is
    written there: the imported namespaces one a line."""
    using = "".join(namespace + "\r\n" for namespace in said.using)
    return tuple((name, value) for name, value in (
        (units.NAMESPACE, said.namespace), (units.USING, using)) if value)


def _write_new(way, pair, said):
    groups = [group for parent in way.root.entity.child(units.GROUP,
                                                        units.POUS)
              for group in parent.child(units.GROUP,
                                        creation.GROUPS[pair.kind])]
    if len(groups) != 1:
        raise writing.Unwritable(
            "the project has %d folders for a %s, not one"
            % (len(groups), pair.kind.replace("_", " ")))
    made = creation.unit(
        pair.kind, said.name, tree_label(said.name, said.namespace),
        _attributes(said), creation.names_in(way.project.top), way.now,
        way.new_id)
    table = writing.unit_table(said, creation.table_subtype(pair.kind))
    way.changes[_entry(made.table)] = variables.encode(table, variables.MAGIC)
    way.changes[_entry(made.body)] = creation.body_of(said.body)
    way.changes.update((_entry(identity), data)
                       for identity, data in made.payloads.items())
    way.edit(partial(indexedit.appended, parent=groups[0].id,
                     node=made.node))
    if pair.kind == units.PROGRAM:
        way._made[said.name] = (dict(made.node.attributes)["subtype"],
                                dict(made.node.attributes)["trackingId"])
    if pair.kind == units.PROGRAM and not any(
            said.name in runs for runs in way.runs_wanted.values()):
        way.remarks.append((WARNING, (
            "%s is a new program and no task runs it: the text does not "
            "say which should. Assign it to a task in Sysmac Studio"
            % said.name)))


def _delete_unit(way, pair):
    unit = way.unit(pair)
    _run_by_no_task(way, unit)
    _drop_unit(way, unit)


def _drop_unit(way, unit):
    for entity in unit.entity.walk():
        way.changes.update(
            ("%s.%s" % (entity.id, extension), None)
            for extension in way.project.entries_of(entity))
    way.edit(partial(indexedit.removed, identity=unit.entity.id))


def _run_by_no_task(way, unit):
    """Refuse to delete a program that a task runs, unless the tasks' file
    takes it out of that task (smcint/sync/taskruns.py), which then writes
    the task without it.

    The task's settings name the program by its tracking id, and the task
    has an entity for it. The IDE, when it deletes such a program, takes
    both out, and gives the configuration's compare id a new value (F48),
    as every settings write here does. A task smcint cannot read is not
    written, so a program it runs is not deleted.
    """
    held = taskruns.held(way.project)
    for task in tasks.running(way.project, unit.entity):
        read = held.get(task.name)
        if read is not None and read.problem is None \
                and unit.entity.name in read.runs \
                and unit.entity.name not in way.runs_wanted.get(
                    task.name, read.runs):
            continue
        raise Refusal(
            "the task %s runs %s: take it out of the task's RUNS in %s as "
            "well, or delete it with the project open in Sysmac Studio"
            % (task.name, unit.name, taskruns.TASKS))


def _write_globals(way, pair, said):
    if pair.item is None:
        raise writing.Unwritable("the project has no global variable table "
                                 "to write them into")
    (entity,) = way.root.global_tables
    payload = way.project.payload(entity)
    table = writing.global_table(said, variables.decode(payload))
    way.put(entity, variables.encode(table, payload))


def _write_types(way, _pair, said):
    """Each namespace's types go into the payload of that namespace, and
    a payload whose types the text leaves as they are is not written."""
    spaces = {}
    for type_ in said.types:
        spaces.setdefault(type_.namespace, []).append(type_)
    tables = {entity.attributes.get(units.NAMESPACE, ""): entity
              for entity in way.root.data_types}
    homeless = sorted(set(spaces) - set(tables))
    if homeless or len(tables) != len(way.root.data_types):
        raise writing.Unwritable(
            "the project has no one data type table for the namespace %s, "
            "and smcint does not make one" % (", ".join(homeless) or "''"))
    for namespace, entity in tables.items():
        wanted = spaces.get(namespace, [])
        held = reading.data_types(way.project, [entity]).types
        if Counter(wanted) != Counter(held):
            payload = way.project.payload(entity)
            way.put(entity, datatypes.encode(
                writing.types(wanted, datatypes.decode(payload)), payload))


_WRITERS = {BODY: _write_body, TABLE: _write_table,
            ATTRIBUTES: _write_attributes, GLOBALS: _write_globals,
            TYPES: _write_types, NEW_PROGRAM: _write_new,
            NEW_FUNCTION_BLOCK: _write_new, NEW_FUNCTION: _write_new}
