"""import, into a project an IDE has open (SPEC D11, D19, 6.1).

The steps, in the order they are taken:

1. the IDE saves, and the project is read as saved (SPEC D18);
2. smcint/sync/plan.py says what to send, what to delete and what it
   refuses. A refusal ends the run here, before the IDE is changed: an
   import that does half of what the text says is not one anybody asked
   for. So does a plan with nothing in it that the IDE can be asked for;
3. the project is copied aside (SPEC D19);
4. the units the CPU rack lacks are inserted in the rack's editor and the
   option boards chosen on their page (smcint/ide/rack.py); then the
   slaves, axes and axes groups to add go into one file of motor
   sizing tool results, and the IDE imports it (smcint/sync/adding.py).
   That comes before the units, which may use the axes' variables and
   the ports of what was fitted. The
   IDE's word that it is done is not taken (SPEC 9.1 F81): an import that
   ends saying it skipped something stops the run here;
5. each unit to delete is deleted in the project tree. That comes before
   the sending because a unit the import cannot change into what the text
   says is deleted and sent anew (smcint/sync/plan.py), and the one sent
   has the name of the one that goes;
6. what is sent goes into one file, and the IDE imports it;
7. each data type to delete is deleted in the data type editor. That comes
   after the sending, when no unit that was sent still uses the type;
8. the IDE saves, the project is read once more, and the run is ok only
   if a new plan finds nothing left to do and, when anything was added,
   the IDE names nothing invalid (smcint/project/validation.py).

The first step the helper fails at is the last one taken. The IDE may be
showing a window nobody answered (SPEC 6.5), and whatever is asked of it
next would be asked of that. The record then says how far the run came:
the copy, what was deleted, what was sent. A unit deleted to be made anew
and not sent is, to the next run, a unit the project lacks.
"""
import os
import tempfile

from smcint.project import validation
from smcint.project.errors import CodecError
from smcint.reach import saved
from smcint.reach.errors import HelperFailed, ReachError
from smcint.reach.helper import ADD_RACK_UNITS, DELETE_TYPES, DELETE_UNITS, \
    IMPORT_SIZING, IMPORT_XML, SET_OPTION_BOARD
from smcint.sync import settingsfiles
from smcint.sync.compare import DIFFERS, ONLY_ON_DISK
from smcint.sync.errors import SyncError
from smcint.sync.outcome import INFO, WARNING
from smcint.sync.plan import DATA_TYPE, plan

XML_NAME = "import.xml"
SIZING_NAME = "sizing.xml"
LABEL = "label"
SAVED = "the IDE has saved"


def import_through(place, helper, sync_dir, keep_copy, world, within=None):
    """Make the open project say what the text says; the outcome.

    `keep_copy` makes the copy of step 3 and gives its path, and is None
    when the settings say to keep none.
    """
    made = plan(saved.fresh(place, helper, world, within), sync_dir)
    outcome, data = made.outcome, made.outcome.data
    data.update(replaced=replaced(data), backup=None, sent=[], deleted=[],
                added=[], fitted=[], left=None)
    if not outcome.ok:
        outcome.say(INFO, "nothing was changed in the IDE: an import does "
                    "all of what the text says, or none of it")
        return outcome
    _cannot_delete(outcome)
    if not (data["send"] or made.sizing or made.units or made.boards
            or _types_to_delete(data)
            or any(LABEL in row for row in data["delete"])):
        # Nothing the IDE can be asked for: what the plan holds is what
        # is left, and that is nothing at all when project and text agree.
        verdict(outcome, outcome, SAVED)
        return outcome
    try:
        data["backup"] = keep_copy() if keep_copy else None
        _fit(helper, made.units, made.boards, data)
        _add(helper, made.sizing, data)
        _delete(helper, data)
        _send(helper, made.xml, data)
        _delete_types(helper, data)
        project = saved.fresh(place, helper, world, within)
        after = plan(project, sync_dir)
        if made.sizing or made.units or made.boards:
            _valid(project, data)
    except (ReachError, SyncError) as exc:
        outcome.fail(str(exc), getattr(exc, "failure", None))
        if getattr(exc, "dialog", None):
            data["dialog"] = exc.dialog
        return outcome
    verdict(outcome, after.outcome, SAVED)
    return outcome


class NotAdded(SyncError):
    """The IDE did not add all of what the file of motor sizing tool
    results holds, or added it as invalid."""


def _added(data, of_rack):
    """The rows of what an import adds: the units of the CPU rack, or the
    slaves, axes and axes groups. Each is in the record only once the IDE
    was asked for it and did not fail at it."""
    return [row for row in data["send"]
            if row["kind"] in settingsfiles.KINDS
            and row["state"] == ONLY_ON_DISK
            and (row["kind"] == settingsfiles.RACK_UNIT) == of_rack]


def _fit(helper, units, boards, data):
    """Have the IDE insert the units of the CPU rack and choose the option
    boards, where an engineer does both (smcint/ide/rack.py). What the IDE
    named and numbered each unit is not taken from its word here: the
    project is read again at the end, and has to say what the files say.
    """
    if units:
        done = {}
        try:
            done = helper.do(ADD_RACK_UNITS, models=list(units))
        except HelperFailed as exc:
            done = exc.done
            raise
        finally:
            data["fitted"] = list(done.get("added", ()))
        data["added"] = _added(data, of_rack=True)
    for slot, board in sorted(boards.items()):
        helper.do(SET_OPTION_BOARD, slot=slot, board=board)


def _add(helper, sizing, data):
    if sizing is None:
        return
    with tempfile.TemporaryDirectory(prefix="smcint-import-",
                                     ignore_cleanup_errors=True) as folder:
        path = os.path.join(os.path.realpath(folder), SIZING_NAME)
        with open(path, "wb") as handle:
            handle.write(sizing)
        done = helper.do(IMPORT_SIZING, path=path)
    if done.get("resumed"):
        raise NotAdded(
            "the IDE was showing the end of an import of motor sizing tool "
            "results that an earlier run left up; that was answered and "
            "nothing was imported. Import again")
    if done.get("skipped"):
        lines = [line for texts in (done.get("output") or {}).values()
                 for line in texts if "\t" in line
                 and not line.startswith("Information")]
        raise NotAdded(
            "the IDE says it skipped some of the slaves, axes and axes "
            "groups it was given%s. What it did add is in the IDE and not "
            "saved: close the project in Sysmac Studio without saving to "
            "be rid of it, since the next command through the IDE saves "
            "first"
            % (": " + "; ".join(lines) if lines else ""))
    data["added"] = data["added"] + _added(data, of_rack=False)


def _valid(project, data):
    """Raise when the IDE holds a thing of the project invalid."""
    try:
        ids = validation.invalid(project) or []
    except CodecError as exc:
        raise NotAdded(str(exc)) from exc
    if not ids:
        return
    names = {entity.id: entity.name for entity in project.top.walk()}
    data["invalid"] = [names.get(id_, id_) for id_ in ids]
    raise NotAdded(
        "the IDE holds %s invalid after the import (its .ValidationResults); "
        "the project is saved so. Correct the values in the files and "
        "import again, or in Sysmac Studio" % ", ".join(data["invalid"]))


def replaced(data):
    """What the import takes out of the project (SPEC D19): every unit it
    overwrites and every one it deletes. A unit that is only new replaces
    nothing."""
    return [row for row in data["send"] if row["state"] == DIFFERS] \
        + data["delete"]


def _cannot_delete(outcome):
    """Say which deletions no step will make.

    A unit is deleted where the project tree has it, and a data type of
    the root namespace in the data type editor (SPEC D11). A global
    variable is a row of an editor that shows the helper nothing, and a
    type in a namespace is in a part of its editor nobody has measured
    (SPEC 9.2 B14). Those stay, the last step finds them, and the run is
    not ok.
    """
    for row in outcome.data["delete"]:
        if LABEL not in row and row not in _types_to_delete(outcome.data):
            outcome.say(WARNING, _why_it_stays(row))


def _send(helper, xml, data):
    if xml is None:
        return
    with tempfile.TemporaryDirectory(prefix="smcint-import-",
                                     ignore_cleanup_errors=True) as folder:
        # The helper takes a path written out in full, and reads the path
        # back from the import window to see that it arrived; a temporary
        # folder is often named in the short form, which would not match.
        path = os.path.join(os.path.realpath(folder), XML_NAME)
        with open(path, "wb") as handle:
            handle.write(xml)
        helper.do(IMPORT_XML, path=path)
    data["sent"] = list(data["send"])


def _delete(helper, data):
    rows = {row[LABEL]: row for row in data["delete"] if LABEL in row}
    if not rows:
        return
    done = []
    try:
        done = helper.do(DELETE_UNITS, labels=list(rows)).get("deleted", [])
    except HelperFailed as exc:
        done = exc.done.get("deleted", [])
        raise
    finally:
        data["deleted"] = [rows[label] for label in done if label in rows]


def _why_it_stays(row):
    if _in_its_editor(row):
        return ("%s is gone from the text and stays in the project for "
                "now: something else that is gone from the text cannot be "
                "deleted in an open IDE and may still use the type. Delete "
                "that in Sysmac Studio and import again" % row["unit"])
    return ("%s is gone from the text and stays in the project: smcint "
            "cannot delete a %s in an open IDE"
            % (row["unit"], row["kind"].replace("_", " ")
               + (" that is in a namespace" if row["kind"] == DATA_TYPE
                  else "")))


def _in_its_editor(row):
    """Can this deletion be made in the data type editor? It shows the
    types of the root namespace (smcint/ide/typeeditor.py)."""
    return row["kind"] == DATA_TYPE and "\\" not in row["unit"]


def _types_to_delete(data):
    """The data types this run deletes in their editor: all that can be,
    or none.

    None while the plan holds a deletion nobody can make, a global
    variable above all. That variable may be declared as one of the types,
    and a project saved with the type gone and the variable still there
    does not build; with both left it does. Once the variable has been
    deleted by hand the same import deletes the types.
    """
    rows = [row for row in data["delete"] if LABEL not in row]
    if not all(_in_its_editor(row) for row in rows):
        return []
    return rows


def _delete_types(helper, data):
    rows = {row["unit"]: row for row in _types_to_delete(data)}
    if not rows:
        return
    done = []
    try:
        done = helper.do(DELETE_TYPES, names=list(rows)).get("deleted", [])
    except HelperFailed as exc:
        done = exc.done.get("deleted", [])
        raise
    finally:
        data["deleted"] = data["deleted"] + [rows[name] for name in done
                                             if name in rows]


def verdict(outcome, after, done):
    """The run is ok when the project and the text now agree. `after` is
    the plan of the project as it is now, and `done` says what brought it
    there."""
    left = after.data["send"] + after.data["delete"] + after.data["refused"]
    outcome.data["left"] = left
    if left:
        outcome.fail("%s, and the project still differs from the text in: "
                     % done + ", ".join(
                         "%(unit)s (%(state)s)" % row for row in left))
    elif not after.ok:
        outcome.fail(after.error)
