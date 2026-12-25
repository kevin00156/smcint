"""compare: what differs between the project and the text (SPEC 6.1).

Both sides are brought to content before they are compared (SPEC D6): a file
is parsed, a payload is decoded, and bytes are never set against bytes. Read
before an import, `differs` and `only_in_project` are what that import will
replace and delete.

Differences are the answer, not a failure. A file that does not parse is a
failure: it is missing from every count, which makes the answer wrong.

A settings file that differs is one row like a unit's, and each value it
changes is a row of `parameters` besides: the name, what the project holds
and what the file says. A wrong axis parameter builds without an error
(SPEC 9.1 F13), so reading this is the one check there is.
"""
from dataclasses import dataclass, replace

from smcint.sync import folder, ladderboxes, settingsfiles, settingstext, \
    taskruns
from smcint.sync.content import key, qualified
from smcint.sync.folder import stem
from smcint.sync.errors import TextError
from smcint.sync.outcome import WARNING, started
from smcint.sync.snapshot import FOLDERS, FORMS, GLOBAL_VARIABLES, PATHS, \
    Snapshot, one_controller

SAME = "same"
DIFFERS = "differs"
ONLY_ON_DISK = "only_on_disk"
ONLY_IN_PROJECT = "only_in_project"
STATES = (SAME, DIFFERS, ONLY_ON_DISK, ONLY_IN_PROJECT)
INLINE_BOXES = ladderboxes.INLINE_BOXES


@dataclass(frozen=True)
class Pair:
    """A synced unit and its file. Either can be missing, never both.

    `kind` is None for a file in a place the text tree has no kind for.
    """

    item: object
    path: str | None
    kind: str | None


def compare(project, sync_dir):
    snapshot = Snapshot(project)
    one_controller(snapshot)
    rows, unreadable, parameters = [], [], []
    for pair in pairs(snapshot, sync_dir):
        try:
            rows.append(_row(pair, sync_dir, parameters))
        except TextError as exc:
            unreadable.append({"path": pair.path, "line": exc.line,
                               "problem": exc.problem})
    rows.extend(_ladder_rows(snapshot, sync_dir, unreadable))
    notes = settingsfiles.on_disk(sync_dir).notes
    try:
        rows.extend(_task_rows(project, sync_dir, parameters, notes))
    except TextError as exc:
        unreadable.append({"path": taskruns.TASKS, "line": exc.line,
                           "problem": exc.problem})
    outcome = _report(snapshot, sync_dir, rows, unreadable, parameters)
    for note in notes:
        outcome.say(WARNING, note)
    return outcome


def _ladder_rows(snapshot, sync_dir, unreadable):
    """A row for each ladder unit whose file gives its inline boxes other
    text or declares other variables (smcint/sync/ladderboxes.py). A file
    that differs in anything else does not read back, as a `.st` file that
    does not parse; one that is gone, or the same, says nothing (SPEC D3,
    D24)."""
    for unit in snapshot.ladder_units:
        path = ladderboxes.path_of(unit)
        try:
            changed = ladderboxes.read(snapshot.project, sync_dir, unit)
        except TextError as exc:
            unreadable.append({"path": path, "line": exc.line,
                               "problem": exc.problem})
            continue
        if changed:
            yield {"unit": qualified(unit.namespace, unit.name),
                   "kind": unit.kind, "path": path, "state": DIFFERS,
                   "parts": changed.parts}


def _task_rows(project, sync_dir, parameters, notes):
    """A row for each task whose programs the tasks' file gives otherwise
    (smcint/sync/taskruns.py), and one for each task it names that the
    project lacks."""
    changed, said, missing = taskruns.differences(project, sync_dir)
    notes.extend(said)
    for task, runs in changed:
        parameters.append({"path": taskruns.TASKS,
                           "parameter": "%s/%s" % (task.name, taskruns.RUNS),
                           "project": ", ".join(task.runs),
                           "text": ", ".join(runs)})
        yield taskruns.row(task.name, runs, DIFFERS)
    for name in missing:
        yield {"unit": name, "kind": taskruns.KIND, "path": taskruns.TASKS,
               "state": ONLY_ON_DISK}


def pairs(snapshot, sync_dir):
    """Every synced unit with its file, then every file with no unit; then
    the same of the settings, of each kind whose folder counts
    (smcint/sync/settingsfiles.py).

    `compare` and the plan of an import (smcint/sync/plan.py) both walk
    this, so that the one cannot report a state the other does not act on.
    """
    on_disk = folder.st_files(sync_dir)
    found = [Pair(item, on_disk.pop(folder.key(item.path), None), item.kind)
             for item in snapshot.items]
    found.extend(Pair(None, path, _kind_at(path))
                 for path in sorted(on_disk.values()))
    settings = settingsfiles.on_disk(sync_dir)
    files = dict(settings.files)
    found.extend(Pair(item, files.pop(folder.key(item.path), (None, None))[1],
                      item.kind)
                 for item in snapshot.settings.items
                 if item.kind in settings.kinds)
    found.extend(Pair(None, path, kind)
                 for kind, path in sorted(files.values(),
                                          key=lambda pair: pair[1]))
    return found


def read(pair, sync_dir):
    """What the pair's file says. A file that does not parse raises.

    The global variables of the project's axes and axes groups are made
    with them (smcint/sync/plan.py), so a variables file that leaves one
    out says it as the project has it.
    """
    said = FORMS[pair.kind].parse(folder.read_text(sync_dir, pair.path))
    if pair.kind == GLOBAL_VARIABLES and pair.item is not None:
        named = {key(variable.name) for variable in said.variables}
        said = replace(said, variables=said.variables + tuple(
            variable for variable in pair.item.content.variables
            if key(variable.name) not in named
            and motion_variable(variable)))
    return said


def motion_variable(variable):
    """Is this the global variable an axis or an axes group is reached
    by? The IDE makes one with each (SPEC 9.1 F81)."""
    return variable.type in _MOTION_TYPES \
        and (variable.address or "").startswith(_MOTION_ADDRESS)


_MOTION_TYPES = ("_sAXIS_REF", "_sGROUP_REF")
_MOTION_ADDRESS = "MC://"


def _row(pair, sync_dir, parameters):
    if pair.item is None:
        return {"unit": stem(pair.path), "kind": pair.kind,
                "path": pair.path, "state": ONLY_ON_DISK}
    row = {"unit": pair.item.unit, "kind": pair.kind, "path": pair.item.path}
    if pair.path is None:
        return dict(row, state=ONLY_IN_PROJECT)
    said = read(pair, sync_dir)
    if pair.kind in settingsfiles.KINDS:
        return _setting_row(row, pair, said, parameters)
    parts = pair.item.content.differing(said)
    if not parts:
        return dict(row, state=SAME)
    return dict(row, state=DIFFERS, parts=parts)


def _setting_row(row, pair, said, parameters):
    """A settings file's row counts the values it changes; there may be
    hundreds, and each is a row of `parameters`."""
    changes = settingsfiles.changes(pair.item, said)
    if not changes:
        return dict(row, state=SAME)
    parameters.extend(
        {"path": pair.item.path, "parameter": settingstext.name_of(place),
         "project": old, "text": new} for place, old, new in changes)
    return dict(row, state=DIFFERS, differing=len(changes))


def _report(snapshot, sync_dir, rows, unreadable, parameters):
    outcome = started(
        snapshot, sync_dir=sync_dir, unreadable=unreadable,
        changes=[row for row in rows if row["state"] != SAME],
        parameters=parameters,
        **{state: sum(row["state"] == state for row in rows)
           for state in STATES})
    for row in unreadable:
        outcome.fail("%(path)s line %(line)d: %(problem)s" % row)
    return outcome


def _kind_at(path):
    """The kind a file at this path would be imported as, or None."""
    places = {folder.key(place): kind for kind, place in PATHS.items()}
    directories = {folder.key(place): kind for kind, place in FOLDERS.items()}
    return places.get(folder.key(path)) or directories.get(
        folder.key(path.rpartition("/")[0]))
