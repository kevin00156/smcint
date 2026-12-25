"""plan: what an import through an open IDE would do (SPEC D11, 6.1).

While an engineer has the project open, a change reaches it in two ways only:
the IDE's own XML import, which adds, overwrites and merges, and a deletion
made in the IDE. This says which of each the text asks for and builds the one
file for the import. It reads the project and the text and changes neither;
driving the IDE is not done here.

A program, function block or function is sent whole when it is new or
differs, and deleted when its file is gone. One that the import cannot turn
into what the text says is deleted and sent as well, to be made anew: the
import adds to a unit's variables and takes none away (SPEC 9.1 F49), and to
the IDE a unit in another namespace is another unit. The global variables and the data
types are one file each in the text and many things to the IDE: its import
leaves alone whatever the file does not name (SPEC 9.1 F31). So those are
sent and deleted one by one, by name, and of an unchanged one nothing is said.

Nothing is planned for a pair `compare` calls the same. Every other pair gets
a send, a deletion, or a refusal that says why, and a refusal makes the plan
not ok (SPEC D11): whatever is refused stays in the project as it is.

A slave, an axis or an axes group is changed where its file gives other
values than the project has, and added where the project has none of that
name, by the IDE's import of motor sizing tool results
(smcint/sync/adding.py); every new one is checked with the others before
any is let through. One whose file is gone from a folder that counts is
refused: this stage of smcint deletes none. The global variable of an axis
or an axes group is made with it, by the IDE: the variables file need not
name it, and one it names that the project lacks goes in with its axis or
not at all.

A unit of the CPU rack the project lacks, and an option board put into a
slot, are the IDE's to make as well, where an engineer makes them
(smcint/sync/rackunits.py, smcint/ide/rack.py): the plan holds the models
to insert and the boards to choose. Every other value of the controller's
setup is a setting like an axis's, which this way does not carry.

Which pair gets which does not depend on how the change reaches the project.
What does is a *way*, handed to `drafted`: it is offered each thing to send
and each to delete, and refuses what it cannot carry. The way through the
IDE's import is here; the way that writes a project no IDE has open is
smcint/sync/direct.py, and it walks the same pairs through the same steps.
"""
from dataclasses import dataclass, field
from functools import cache, partial
from operator import attrgetter

from smcint.iecxml.document import document
from smcint.iecxml.errors import NoForm
from smcint.project import controller, tasks, units
from smcint.project.errors import CodecError
from smcint.sync import adding, importable, kept, ladderboxes, rackunits, \
    reading, settingsfiles, taskruns
from smcint.sync.compare import DIFFERS, ONLY_IN_PROJECT, ONLY_ON_DISK, \
    motion_variable, pairs, read, stem
from smcint.sync.content import BODY, DECLARATION, key, qualified
from smcint.sync.errors import SyncError, TextError
from smcint.sync.outcome import WARNING, started
from smcint.sync.snapshot import DATA_TYPES, GLOBAL_VARIABLES, LIBRARY, \
    Snapshot, one_controller

GLOBAL_VARIABLE = "global_variable"
DATA_TYPE = "data_type"


@dataclass(frozen=True)
class Plan:
    """What to do, and the file to do the sending with.

    `outcome.data` holds `send`, `delete` and `refused`, a row for each
    thing. `xml` is the file for the IDE's import, None when nothing is sent;
    `sizing` the file of motor sizing tool results that adds slaves, axes
    and axes groups, None when none is added. `units` are the models of
    the units to insert into the CPU rack, in their order, and `boards`
    the option board to choose for a slot, as {slot: board}; the IDE does
    both where an engineer does (smcint/ide/rack.py).
    """

    outcome: object
    xml: bytes | None
    sizing: bytes | None = None
    units: tuple = ()
    boards: dict = field(default_factory=dict)


INLINE_THROUGH_IDE = (
    "the IDE's import takes no ladder, so a ladder unit's inline boxes and "
    "variables are written only into a project the IDE does not have open: "
    "import again with --reopen, which has the IDE close the project and "
    "open it again around the writing, or close the project in Sysmac "
    "Studio, saving what it holds, and import again")


class Refusal(Exception):
    """A way cannot carry this, and the message says why."""


# Neither way changes a unit of the CPU rack that is there.
UNIT_AS_MADE = (
    "smcint does not yet change a unit of the CPU rack: what its file says "
    "is what Sysmac Studio made of its model. Change it in Sysmac Studio, "
    "and export")


class _Import:
    """The way through the IDE's import: one file that declares what is
    sent, each thing with what the project keeps of it (SPEC D5).

    `remarks` are what the plan has to say of a unit it sends and the
    import will not make into what the text says.
    """

    def __init__(self, project):
        self.project = project
        self.entries = {"units": [], "types": [], "variables": []}
        self.remarks = []
        self.sizing = None
        self.units = ()
        self.boards = {}

    def take(self, slot, _pair, said, read_kept):
        """It is built on its own first: what the file cannot say of one
        thing must not keep the rest from being sent."""
        entry = (said, read_kept())
        try:
            document(**{slot: [entry]})
        except NoForm as exc:
            raise Refusal(str(exc)) from exc
        self.entries[slot].append(entry)

    def drop(self, _pair, _row):
        """Deleting is the helper's to do, or to fail at, in the IDE."""

    def change(self, pair, changes):
        """The IDE's import takes no settings, and nothing else here
        writes into a project an IDE has open. A board put into a slot of
        the option board page is the exception: the IDE chooses it on
        that page, and makes the board's I/O with it."""
        if pair.kind == settingsfiles.RACK_UNIT:
            raise Refusal(UNIT_AS_MADE)
        if pair.kind == settingsfiles.CONTROLLER_SETUP \
                and pair.item.unit == settingsfiles.BOARD_PAGE:
            boards = settingsfiles.boards(changes)
            wrong = [board for board in (boards or {}).values()
                     if not settingsfiles.is_model(board)]
            if boards is None or wrong:
                # Not to be sent the other way either: without an IDE
                # nothing of this page is written (settingswrite.py).
                raise Refusal(
                    "smcint has Sysmac Studio put an option board into a "
                    "slot, named as a project names one (NX1W-MAB22110), "
                    "and changes nothing else of this page, nor takes a "
                    "board out%s: change it in Sysmac Studio, and export"
                    % ("; %r is no such name" % wrong[0] if wrong else ""))
            self.boards.update(boards)
            return
        raise Refusal(
            "smcint does not yet change %s while Sysmac Studio has the "
            "project open: save the project, close it, import again, and "
            "open it once more; if the project's values are the ones to "
            "keep, export instead" % _SETTING_NAMES[pair.kind])

    def ladder(self, _unit, _changed):
        raise Refusal(INLINE_THROUGH_IDE)

    def add(self, _pair, _said):
        """Each new thing is checked with the others, in `settle`."""

    def settle(self, snapshot, added):
        """{path: why} of the new things that are refused; the file that
        adds the rest is `sizing`."""
        if not added:
            return {}
        news = [adding.New(pair.kind, pair.path, said)
                for pair, said in added]
        of_rack = [new for new in news
                   if new.kind == settingsfiles.RACK_UNIT]
        refused, units = rackunits.checked(of_rack, snapshot.settings.items,
                                           snapshot.settings.rows)
        self.units = tuple(units)
        news = [new for new in news if new not in of_rack]
        if news:
            refused.update(self._sized(snapshot, news))
        return refused

    def _sized(self, snapshot, news):
        """`settle` for the slaves, axes and axes groups, which the IDE
        adds from one file of motor sizing tool results."""
        try:
            found = controller.decode(
                self.project.payload(_program_root(snapshot).entity) or b"")
        except CodecError as exc:
            return {new.path: "the controller's model is not read, and the "
                    "IDE's file names it: %s" % exc for new in news}
        refused, left = adding.checked(news, adding.taken(
            snapshot.settings.items, _variables(snapshot)))
        if left:
            self.sizing = adding.sizing_file(found, left)
        return refused

    def runs(self, task, runs, gone):
        """The IDE's import takes no task's programs. Its deletion of a
        program takes that one out of its task (SPEC 9.1 F48), so a list
        that lacks only what this import deletes needs nothing more."""
        if runs == tuple(name for name in task.runs if name not in gone):
            return
        raise Refusal(
            "smcint does not yet change which programs a task runs while "
            "Sysmac Studio has the project open: save the project, close "
            "it, import again, and open it once more; or assign them in "
            "Sysmac Studio")

    def remakes(self, pair, old, said):
        """Must the unit the project has be deleted for the one sent to
        be what the text says?

        A unit in another namespace is another unit to the IDE, so the one
        it has is then the one whose file is gone. And the import keeps a
        variable its file no longer declares, so a unit that loses one is
        made anew. Not a program that a task runs: the IDE takes a deleted
        program out of its task (SPEC 9.1 F48) and nothing here puts it
        back, so that one is sent as it is and keeps the variable.
        """
        if key(_name(old)) != key(_name(said)):
            return True
        declared = {key(variable.name) for variable in said.variables}
        gone = [variable.name for variable in old.variables
                if key(variable.name) not in declared]
        if not gone:
            return False
        entity = next(entity for entity in self.project.top.walk()
                      if entity.id == pair.item.sources[0])
        runners = tasks.running(self.project, entity)
        if runners:
            self.remarks.append(
                "%s still declares %s after this import: the IDE's import "
                "keeps a variable its file leaves out, and the program cannot "
                "be deleted and sent anew, because the task %s runs it. "
                "Remove it in the program's variable table in Sysmac Studio"
                % (_name(said), ", ".join(gone), runners[0].name))
        return not runners


def plan(project, sync_dir):
    way = _Import(project)
    outcome = drafted(project, sync_dir, way)
    for text in way.remarks:
        outcome.say(WARNING, text)
    sent = any(way.entries.values())
    return Plan(outcome, document(**way.entries) if sent else None,
                way.sizing, way.units, way.boards)


def drafted(project, sync_dir, way):
    """What the text asks of the project, as far as `way` can carry it:
    the outcome, with `send`, `delete` and `refused` in its data.

    `way.take(slot, pair, said, read_kept)` is offered each thing to send,
    `way.drop(pair, row)` each to delete, and `way.change(pair, changes)`
    each settings file that gives other values than the project has, as
    `Settings.changes` has them (smcint/sync/settingstext.py); each raises
    `Refusal`.
    `way.remakes(pair, old, said)` says whether a unit that is sent has to
    be deleted first, for the way to make it what the text says.
    `way.add(pair, said)` is offered each slave, axis, axes group and
    unit of the CPU rack the project lacks, and
    `way.settle(snapshot, [(pair, said)])` all of those
    it took, once, to give {path: why} of what it refuses after all, new
    or changed.
    """
    snapshot = Snapshot(project)
    one_controller(snapshot)
    found = pairs(snapshot, sync_dir)
    if not any(pair.path for pair in found
               if pair.kind not in settingsfiles.KINDS):
        raise SyncError("%s holds no .st file, and that is not the answer "
                        "'delete everything'" % sync_dir)
    draft = _draft(snapshot, way)
    draft.adding = {key(stem(pair.path)) for pair in found
                    if pair.item is None and pair.kind in _MADE_WITH}
    try:
        draft.runs = taskruns.on_disk(sync_dir)
    except TextError as exc:
        raise SyncError("%s line %d: %s" % (taskruns.TASKS, exc.line,
                                            exc.problem)) from exc
    way.runs_wanted = draft.runs.runs or {}
    for pair in found:
        _STEPS[pair.kind](draft, pair, _said(pair, sync_dir))
    _inline_boxes(draft, snapshot, sync_dir)
    draft.settle(snapshot)
    _tasks(draft, snapshot, found)
    return draft.finished(snapshot, sync_dir)


def _inline_boxes(draft, snapshot, sync_dir):
    """Offer the way the text of the inline boxes of each ladder unit whose
    file gives other text than the project holds (smcint/sync/
    ladderboxes.py). A file that differs in anything else is refused; one
    that is gone says nothing (SPEC D3, D24)."""
    for unit in snapshot.ladder_units:
        path = ladderboxes.path_of(unit)
        row = {"unit": qualified(unit.namespace, unit.name),
               "kind": unit.kind, "path": path, "state": DIFFERS}
        try:
            changed = ladderboxes.read(snapshot.project, sync_dir, unit)
        except TextError as exc:
            draft.refuse(row, "%s line %d: %s" % (path, exc.line,
                                                  exc.problem))
            continue
        if changed:
            draft.ladder(dict(row, parts=changed.parts), unit, changed)


def _tasks(draft, snapshot, found):
    """Each task whose programs the tasks' file gives otherwise: checked,
    then offered to the way (smcint/sync/taskruns.py)."""
    wanted = draft.runs.runs
    if wanted is None:
        return
    have = taskruns.held(snapshot.project)
    programs = {unit.entity.name for root in units.program_roots(
        snapshot.project.top) if not root.referenced
        for unit in root.units if unit.kind == units.PROGRAM}
    new = {stem(pair.path) for pair in found
           if pair.item is None and pair.kind == units.PROGRAM}
    gone = {pair.item.content.name for pair in found
            if pair.path is None and pair.kind == units.PROGRAM}
    runner = {}
    for name, task in have.items():
        for program in wanted.get(name, task.runs):
            runner.setdefault(program, []).append(name)
    for name, runs in wanted.items():
        task = have.get(name)
        row = {"unit": name, "kind": taskruns.KIND, "path": taskruns.TASKS}
        if task is None:
            draft.refuse(dict(row, state=ONLY_ON_DISK), (
                "the project has no task named %s, and smcint does not add "
                "one" % name))
            continue
        # The same list is still a problem when the import deletes one of
        # its programs.
        if runs == task.runs and gone.isdisjoint(runs):
            continue
        row = taskruns.row(name, runs, DIFFERS)
        problem = task.problem or _runs_problem(
            name, runs, programs | new, gone, runner)
        if problem:
            draft.refuse(row, problem)
            continue
        try:
            draft.way.runs(task, runs, gone)
        except Refusal as exc:
            draft.refuse(row, str(exc))
            continue
        draft.send.append(row)


def _runs_problem(name, runs, programs, gone, runner):
    """Why a task cannot run these programs, or None."""
    if not runs:
        return ("it would run no program, which no task smcint has seen "
                "does; take the task out in Sysmac Studio")
    for program in runs:
        if program in gone:
            return ("%s is deleted by this import, its file being gone: "
                    "take it out of the task's %s as well"
                    % (program, taskruns.RUNS))
        if program not in programs:
            return "%s is no program of the project or of the text" % program
        if runs.count(program) > 1:
            return "it names %s twice" % program
        others = [task for task in runner.get(program, ()) if task != name]
        if others:
            return "%s is run by the task %s too" % (program, others[0])
    return None


def _program_root(snapshot):
    return next(root for root in units.program_roots(snapshot.project.top)
                if not root.referenced)


def _variables(snapshot):
    return [variable.name for item in snapshot.items
            if item.kind == GLOBAL_VARIABLES
            for variable in item.content.variables]


def tree_label(name, namespace):
    """What the IDE's project tree calls a unit (SPEC 9.1 F24)."""
    return "%s {%s}" % (name, namespace) if namespace else name


@dataclass(frozen=True)
class _Listing:
    """One file of the text that the IDE holds as many things."""

    kind: str
    slot: str
    entries: object
    name: object
    nothing_kept: object


_LISTINGS = {
    GLOBAL_VARIABLES: _Listing(
        GLOBAL_VARIABLE, "variables", attrgetter("variables"),
        attrgetter("name"), kept.Variable),
    DATA_TYPES: _Listing(
        DATA_TYPE, "types", attrgetter("types"),
        lambda type_: qualified(type_.namespace, type_.name), kept.Type),
}


@dataclass
class _Draft:
    """The plan as it is put together.

    `taken` and `unread` are what is in the project and not synced, each
    with the reason: units by the key of their name, and the two listing
    files and the settings none of which could be read by their kind.
    """

    way: object
    taken: dict
    unread: dict
    send: list = field(default_factory=list)
    delete: list = field(default_factory=list)
    refused: list = field(default_factory=list)
    added: list = field(default_factory=list)
    # The keys of the names of the axes and axes groups the text adds.
    adding: set = field(default_factory=set)
    # What the tasks' file says (smcint/sync/taskruns.py).
    runs: object = None

    def offer(self, slot, row, pair, said, read_kept):
        """Send this, or refuse it if the way cannot carry it. Was it
        sent?"""
        try:
            self.way.take(slot, pair, said, read_kept)
        except (Refusal, reading.Unreadable) as exc:
            return self.refuse(row, str(exc))
        self.send.append(row)
        return True

    def drop(self, row, pair):
        """Delete this, or refuse it if the way cannot."""
        try:
            self.way.drop(pair, row)
        except Refusal as exc:
            self.refuse(row, str(exc))
            return
        self.delete.append(row)

    def change(self, row, pair, changes):
        """Change this, or refuse it if the way cannot."""
        try:
            self.way.change(pair, changes)
        except (Refusal, reading.Unreadable) as exc:
            self.refuse(row, str(exc))
            return
        self.send.append(row)

    def ladder(self, row, unit, changed):
        """Write what a ladder unit's file asks (smcint/sync/
        ladderboxes.py), or refuse it if the way cannot."""
        try:
            self.way.ladder(unit, changed)
        except Refusal as exc:
            self.refuse(row, str(exc))
            return
        self.send.append(row)

    def add(self, row, pair, said):
        """Add this, or refuse it if the way cannot."""
        try:
            self.way.add(pair, said)
        except Refusal as exc:
            self.refuse(row, str(exc))
            return
        self.send.append(row)
        self.added.append((row, pair, said))

    def settle(self, snapshot):
        """Refuse what the way refuses once it has seen all of it."""
        refused = self.way.settle(
            snapshot, [(pair, said) for _row, pair, said in self.added])
        for row in [row for row in self.send if row["path"] in refused]:
            self.send.remove(row)
            self.refuse(row, refused[row["path"]])

    def refuse(self, row, reason):
        self.refused.append(dict(row, reason=reason))
        return False

    def finished(self, snapshot, sync_dir):
        outcome = started(snapshot, sync_dir=sync_dir, send=self.send,
                          delete=self.delete, refused=self.refused)
        for note in settingsfiles.on_disk(sync_dir).notes \
                + (self.runs.notes if self.runs else []):
            outcome.say(WARNING, note)
        for row in self.refused:
            outcome.fail("%(unit)s: %(reason)s" % row)
        return outcome


def _draft(snapshot, way):
    """An empty plan that knows what an import must not overwrite.

    A unit of a referenced library is not the controller's and no file of
    the text can name it, so it is not in the way of anything.
    """
    rows = [row for row in snapshot.not_synced if row["reason"] != LIBRARY]
    return _Draft(
        way=way,
        taken={key(row["unit"]): row["reason"] for row in rows
               if row["kind"] not in _LISTINGS},
        unread=dict({row["kind"]: row["reason"] for row in rows
                     if row["kind"] in _LISTINGS},
                    **snapshot.settings.unread))


def _said(pair, sync_dir):
    """What the pair's file says; None when there is nothing to read it as."""
    if pair.path is None or pair.kind is None:
        return None
    try:
        return read(pair, sync_dir)
    except TextError as exc:
        raise SyncError("%s line %d: %s"
                        % (pair.path, exc.line, exc.problem)) from exc


def _path(pair):
    """The path `compare` reports this pair under."""
    return pair.item.path if pair.item else pair.path


def _unit(draft, pair, said):
    old = pair.item.content if pair.item else None
    if said is None:
        draft.drop(_deletion(pair, old, ONLY_IN_PROJECT), pair)
        return
    parts = old.differing(said) if old else [DECLARATION, BODY]
    sent = bool(parts) and _send_unit(draft, pair, said, parts)
    if sent and old and draft.way.remakes(pair, old, said):
        draft.drop(_deletion(pair, old, DIFFERS), pair)


def _send_unit(draft, pair, said, parts):
    """Offer the unit this file declares. Was it sent?"""
    row = {"unit": _name(said), "kind": pair.kind, "path": _path(pair),
           "state": DIFFERS if pair.item else ONLY_ON_DISK, "parts": parts}
    refusal = (importable.refusal(said, pair.kind, pair.path)
               or _overwrites(draft, said))
    if refusal:
        return draft.refuse(row, refusal)
    return draft.offer("units", row, pair, said,
                       pair.item.kept if pair.item else kept.Unit)


def _deletion(pair, old, state):
    return {"unit": _name(old), "kind": pair.kind, "path": _path(pair),
            "state": state, "label": tree_label(old.name, old.namespace)}


def _name(unit):
    return qualified(unit.namespace, unit.name)


def _overwrites(draft, said):
    """Why sending this would replace a unit the text does not hold."""
    reason = draft.taken.get(key(_name(said)))
    if reason is None:
        return None
    return ("the project has a unit of that name that is not synced (%s), "
            "and the import would overwrite it" % reason)


def _names(listing, draft, pair, said):
    """Plan one listing file: each name in it on its own."""
    new = listing.entries(said) if said is not None else ()
    whole = {"unit": stem(_path(pair)), "kind": pair.kind,
             "path": _path(pair),
             "state": DIFFERS if pair.item else ONLY_ON_DISK}
    refusal = _unread(draft, pair) or _twice(listing, new)
    if refusal:
        draft.refuse(whole, refusal)
        return
    old = listing.entries(pair.item.content) if pair.item else ()
    before = {key(listing.name(entry)): entry for entry in old}
    after = {key(listing.name(entry)): entry for entry in new}
    one = {"kind": listing.kind, "path": _path(pair)}
    read_kept = cache(pair.item.kept if pair.item else dict)
    for folded, entry in after.items():
        was = before.get(folded)
        if was == entry:
            continue
        row = dict(one, unit=listing.name(entry),
                   state=ONLY_ON_DISK if was is None else DIFFERS)
        made = _made_with(listing, draft, entry, was)
        if made is None:
            draft.offer(listing.slot, row, pair, entry,
                        partial(_kept_of, listing, read_kept, was))
        elif made:
            draft.refuse(row, made)
    for folded, entry in before.items():
        if folded not in after:
            draft.drop(dict(one, unit=listing.name(entry),
                            state=ONLY_IN_PROJECT), pair)


def _made_with(listing, draft, entry, was):
    """None for an entry that is no axis's or axes group's variable; for
    one that is, why it is refused, or "" when its axis is being added and
    the IDE makes it with that."""
    if listing.kind != GLOBAL_VARIABLE or not (
            motion_variable(entry) or (was and motion_variable(was))):
        return None
    if was is None and key(entry.name) in draft.adding:
        return ""
    return ("it is the variable of an axis or an axes group, which Sysmac "
            "Studio makes with it: add or change the file of the axis or "
            "the group under Configurations instead")


_MADE_WITH = (settingsfiles.AXIS, settingsfiles.AXES_GROUP)


def _kept_of(listing, read_kept, was):
    """What the project keeps of the entry that this one replaces."""
    if was is None:
        return listing.nothing_kept()
    return read_kept().get(listing.name(was), listing.nothing_kept())


def _unread(draft, pair):
    """Why sending this file's names would replace what the text lacks."""
    reason = draft.unread.get(pair.kind)
    if reason is None:
        return None
    return ("the project's own are not synced (%s), and the import would "
            "overwrite them" % reason)


def _twice(listing, entries):
    """Why the names in this file cannot be told apart, or None."""
    seen, twice = set(), []
    for name in map(listing.name, entries):
        if key(name) in seen:
            twice.append(name)
        seen.add(key(name))
    if not twice:
        return None
    return "it declares %s more than once" % ", ".join(twice)


_SETTING_NAMES = {settingsfiles.ETHERCAT_SLAVE: "an EtherCAT slave",
                  settingsfiles.AXIS: "an axis",
                  settingsfiles.AXES_GROUP: "an axes group",
                  settingsfiles.CONTROLLER_SETUP:
                  "a page of the controller's setup",
                  settingsfiles.RACK_UNIT: "a unit of the CPU rack"}


def _setting(draft, pair, said):
    """A slave, axis or axes group: changed or added, never deleted. A
    page of the controller's setup is changed, and neither of the other
    two: a controller has the pages it has."""
    row = {"unit": pair.item.unit if pair.item else stem(pair.path),
           "kind": pair.kind, "path": _path(pair)}
    if pair.kind == settingsfiles.CONTROLLER_SETUP and (
            said is None or pair.item is None):
        draft.refuse(dict(row, state=ONLY_IN_PROJECT if said is None
                          else ONLY_ON_DISK), (
            "its file is gone, and a page of the controller's setup is "
            "not deleted; put the file back" if said is None else
            "the project's controller has no setup page that is this "
            "file's; the pages with a file are %s" % ", ".join(
                sorted(settingsfiles.SETUP_PAGES.values()))))
        return
    if said is None:
        draft.refuse(dict(row, state=ONLY_IN_PROJECT), (
            "its file is gone, and smcint does not yet delete %s; put the "
            "file back, or delete it in Sysmac Studio"
            % _SETTING_NAMES[pair.kind]))
        return
    if pair.item is None:
        unread = draft.unread.get(pair.kind)
        if unread:
            draft.refuse(dict(row, state=ONLY_ON_DISK), unread)
        else:
            draft.add(dict(row, state=ONLY_ON_DISK), pair, said)
        return
    changes = settingsfiles.changes(pair.item, said)
    if changes:
        draft.change(dict(row, state=DIFFERS, differing=len(changes)),
                     pair, changes)


def _stray(draft, pair, _said):
    draft.refuse({"unit": stem(pair.path), "kind": None, "path": pair.path,
                  "state": ONLY_ON_DISK},
                 "it is not in a folder of the text tree")


_STEPS = {units.PROGRAM: _unit, units.FUNCTION_BLOCK: _unit,
          units.FUNCTION: _unit, None: _stray,
          **{kind: partial(_names, listing)
             for kind, listing in _LISTINGS.items()},
          **{kind: _setting for kind in settingsfiles.KINDS}}
