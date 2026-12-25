"""import, into a project no IDE has open (SPEC D9, D19, 6.1, 6.3).

The steps, in the order they are taken:

1. the project is read where it lies, and smcint/sync/direct.py says what
   to write and what it refuses. A refusal ends the run here: an import
   does all of what the text says, or none of it;
2. the project is looked at once more for an IDE, now and not when the
   command began, because the next step changes it;
3. the project is copied aside (SPEC D19);
4. the entries are written, if the project with them reads back as the
   text: a project file is made anew beside the old one and takes its
   place, a store project is changed where it lies;
5. the project is read once more, and the run is ok only if a new plan
   finds nothing left to do.

The record is that of an import through the IDE (smcint/reach/importing.py),
so that whoever reads one need not know which way it went.
"""
from smcint.project.container import open_container
from smcint.project.errors import ContainerError, ProjectError
from smcint.project.index import Project
from smcint.reach import where
from smcint.reach.errors import ReachError
from smcint.reach.importing import replaced, verdict
from smcint.sync import direct, taskruns
from smcint.sync.direct import plan
from smcint.sync.errors import SyncError
from smcint.sync.outcome import INFO

WRITTEN = "the project was written"
_PLACES = {where.FILE: direct.FILE, where.STORE: direct.STORE}


class ReadBackWrong(SyncError):
    """What was to be written does not read back as it was meant to:
    `undone` says of it what became of the project."""


class _NotAsMeant(ReadBackWrong):
    """What was written does not read back as the text."""


def import_directly(place, sync_dir, keep_copy, world):
    """Make the project say what the text says; the outcome.

    `keep_copy` makes the copy of step 3 and gives its path, and is None
    when the settings say to keep none.
    """
    kind = _PLACES[place.kind]
    made = plan(place.project(), sync_dir, kind)
    outcome, data = made.outcome, made.outcome.data
    data.update(replaced=replaced(data), backup=None, sent=[], deleted=[],
                left=None)
    if not outcome.ok:
        outcome.say(INFO, "nothing was written: an import does all of what "
                    "the text says, or none of it")
        return outcome
    if not made.changes:
        verdict(outcome, outcome, WRITTEN)
        return outcome
    try:
        where.still_closed(place, world)
        data["backup"] = keep_copy() if keep_copy else None
        open_container(place.path).write(
            made.changes,
            lambda written: as_meant(written, sync_dir, kind,
                                     tasks_sent(data)))
        data.update(sent=data["send"], deleted=data["delete"])
        for level, text in made.remarks:
            outcome.say(level, text)
        after = plan(place.project(), sync_dir, kind)
    except (ReachError, SyncError, ProjectError) as exc:
        outcome.fail(undone(place, exc, data["backup"]),
                     getattr(exc, "failure", None))
        return outcome
    verdict(outcome, after.outcome, WRITTEN)
    return outcome


def tasks_sent(data):
    """The names of the tasks whose programs a plan writes."""
    return [row["unit"] for row in data["send"]
            if row["kind"] == taskruns.KIND]


def as_meant(written, sync_dir, kind, tasks=()):
    """Raise unless the project as written is what the text says.

    `tasks` are the tasks whose programs were written. A plan asks no more
    of a task whose list is the text's, so each is looked at here for
    holding its programs as a task does: a list written wrongly reads
    back as the right names all the same.
    """
    project = Project(written)
    held = taskruns.held(project)
    wrong = ["%s: %s" % (name, held[name].problem) for name in tasks
             if held[name].problem]
    if wrong:
        raise _NotAsMeant("a task smcint wrote does not hold its programs "
                          "as a task does (%s)" % "; ".join(wrong))
    after = plan(project, sync_dir, kind).outcome
    left = after.data["send"] + after.data["delete"] + after.data["refused"]
    if left or not after.ok:
        raise _NotAsMeant(
            "what smcint wrote does not read back as the text says: "
            + (", ".join("%(unit)s (%(state)s)" % row for row in left)
               or after.error))


def undone(place, problem, backup, write="the import"):
    """What a write that did not go through left behind, for the record;
    `backup` is the copy made before it, None when none was, and `write`
    what wrote it.

    What would read back wrong is never written, and a project file is
    replaced whole or not at all. A store project is changed where it
    lies, a file at a time with the index last, so one whose writing
    stopped may hold some of the new files, and the copy is what puts it
    right. What did not fail in the writing says nothing of the project's
    files.
    """
    if not isinstance(problem, (ReadBackWrong, ContainerError)):
        return str(problem)
    if place.kind == where.FILE:
        return "%s; the project file was left as it was" % problem
    if isinstance(problem, ReadBackWrong):
        return "%s; the store project was left as it was" % problem
    left = ("the store project may hold some of the new files, each whole, "
            "and not the rest")
    if backup is None:
        return ("%s; %s, and no copy was made before %s"
                % (problem, left, write))
    return ("%s; %s. The copy made before %s, %s, is the project as it was"
            % (problem, left, write, backup))
