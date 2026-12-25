"""delete, of units no text holds (smcint/sync/deleting.py), wherever the
project is (SPEC 4.1, 6.1).

With no IDE on the project the entries are written as an import writes a
deletion (smcint/reach/direct.py): looked at once more for an IDE, copied
aside, and written only if the project then reads back right.

With an IDE on it: the IDE saves and the project is read as saved, it is
copied aside, the helper deletes each unit in the project tree as it
deletes one for an import (SPEC D11), the IDE saves, and the project is
read once more.

Either way the run is ok only if the project read afterwards lacks every
unit named and holds every other unit's text as it did.
"""
from smcint.project.container import open_container
from smcint.project.errors import ProjectError
from smcint.project.index import Project
from smcint.reach import saved, where
from smcint.reach.direct import ReadBackWrong, undone
from smcint.reach.errors import HelperFailed, ReachError
from smcint.reach.helper import DELETE_UNITS
from smcint.sync import deleting, direct
from smcint.sync.errors import SyncError
from smcint.sync.outcome import INFO

_PLACES = {where.FILE: direct.FILE, where.STORE: direct.STORE}


class _NotDeleted(ReadBackWrong):
    """The project read afterwards is not the one it was less the units."""


_WRONG = "is not what it was less the units named"


def delete_directly(place, names, keep_copy, world):
    before = place.project()
    made = deleting.plan(before, names, _PLACES[place.kind])
    outcome, data = _opened(made)
    if not outcome.ok:
        return outcome
    was = deleting.units(before)
    try:
        where.still_closed(place, world)
        data["backup"] = keep_copy() if keep_copy else None
        open_container(place.path).write(
            made.changes, lambda written: _as_meant(was, Project(written),
                                                    names))
        data["deleted"] = list(data["delete"])
    except (ReachError, SyncError, ProjectError) as exc:
        outcome.fail(undone(place, exc, data["backup"], "the delete"),
                     getattr(exc, "failure", None))
    return outcome


def delete_through(place, names, helper, keep_copy, world, within=None):
    before = saved.fresh(place, helper, world, within)
    made = deleting.plan(before, names, _PLACES[place.kind])
    outcome, data = _opened(made)
    if not outcome.ok:
        return outcome
    rows = {row[deleting.LABEL]: row for row in data["delete"]}
    was = deleting.units(before)
    done = []
    try:
        data["backup"] = keep_copy() if keep_copy else None
        try:
            done = helper.do(DELETE_UNITS,
                             labels=list(rows)).get("deleted", [])
        except HelperFailed as exc:
            done = exc.done.get("deleted", [])
            raise
        finally:
            data["deleted"] = [rows[label] for label in done
                               if label in rows]
        _as_meant(was, saved.fresh(place, helper, world, within), names)
    except (ReachError, SyncError) as exc:
        outcome.fail(_saved_so(exc, data["backup"]),
                     getattr(exc, "failure", None))
        if getattr(exc, "dialog", None):
            data["dialog"] = exc.dialog
    return outcome


def _saved_so(problem, backup):
    """What a delete in the IDE that read back wrong left behind: by then
    the IDE has saved what it did."""
    if not isinstance(problem, _NotDeleted):
        return str(problem)
    if backup is None:
        return ("%s; Sysmac Studio has saved the project so, and no copy "
                "was made before the delete" % problem)
    return ("%s; Sysmac Studio has saved the project so. The copy made "
            "before the delete, %s, is the project as it was"
            % (problem, backup))


def _opened(made):
    outcome, data = made.outcome, made.outcome.data
    data.update(replaced=list(data["delete"]), backup=None, deleted=[])
    if not outcome.ok:
        outcome.say(INFO, "nothing was deleted: a delete takes every unit "
                    "it names, or none")
    return outcome, data


def _as_meant(was, after, names):
    problems = deleting.left(was, after, names)
    if problems:
        raise _NotDeleted("the project read after the delete " + _WRONG
                          + ": " + "; ".join(problems))
