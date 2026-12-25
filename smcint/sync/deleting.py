"""delete: take out of a project a unit no text holds, named on the command
line (SPEC 4.1, 6.1).

An import makes the project what the text says, and the text never holds a
ladder unit: it is left out (SPEC D7), so the text cannot say it is gone,
and an export file that is missing is no deletion (D3). A ladder program
the IDE put into a new project fails every rebuild while its rung is empty
(SPEC 9.1 F91), so such a unit goes when somebody names it, and only then.

Only a unit `discover` lists as not synced for being ladder is deleted. A
unit with a file goes by deleting the file and importing, which is the
text's to say. A protected unit, a library's and a name the project lacks
are refused. A program a task runs is refused too: which task runs what is
what `Configurations/Tasks.txt` says (smcint/sync/taskruns.py), and a
second place to change it would be a second truth. One refusal and nothing
is deleted.

This reads the project and chooses; the entries that go are written as an
import that deletes a unit writes them (smcint/sync/direct.py), and the
deletion in an open IDE is the helper's (smcint/reach/deleting.py).
"""
from dataclasses import dataclass

from smcint.project import tasks
from smcint.sync import direct, taskruns
from smcint.sync.compare import ONLY_IN_PROJECT
from smcint.sync.content import qualified
from smcint.sync.outcome import started
from smcint.sync.plan import Refusal, tree_label
from smcint.sync.snapshot import Snapshot, one_controller

LABEL = "label"


@dataclass(frozen=True)
class Plan:
    """`outcome.data` holds `delete`, a row for each unit that goes, with
    the label the project tree shows it by, and `refused`. `changes` are
    the entries that delete them in a project no IDE has open, empty when
    anything was refused."""

    outcome: object
    changes: dict


def plan(project, names, place=direct.FILE, now=None, new_id=None):
    snapshot = Snapshot(project)
    one_controller(snapshot)
    outcome = started(snapshot, delete=[], refused=[])
    data = outcome.data
    ladder = {qualified(unit.namespace, unit.name): unit
              for unit in snapshot.ladder_units}
    files = {item.unit: item.path for item in snapshot.items}
    reasons = {row["unit"]: row["reason"] for row in snapshot.not_synced}
    gone = []
    for name in dict.fromkeys(names):
        unit = ladder.get(name)
        problem = _problem(project, name, unit, files, reasons)
        if problem:
            data["refused"].append({"unit": name, "reason": problem})
            continue
        gone.append(unit)
        data["delete"].append({"unit": name, "kind": unit.kind,
                               "state": ONLY_IN_PROJECT,
                               LABEL: tree_label(unit.name, unit.namespace)})
    if not data["refused"]:
        try:
            changes = direct.deletions(project, gone, place, now, new_id)
        except Refusal as exc:
            data["refused"].extend({"unit": row["unit"], "reason": str(exc)}
                                   for row in data["delete"])
    for row in data["refused"]:
        outcome.fail("%(unit)s: %(reason)s" % row)
    if not outcome.ok:
        data["delete"] = []
        return Plan(outcome, {})
    return Plan(outcome, changes)


def _problem(project, name, unit, files, reasons):
    """Why this unit is not deleted, or None."""
    if name in files:
        return ("it has the file %s: delete the file and import, and the "
                "import deletes it" % files[name])
    if unit is None and name in reasons:
        return ("it is not synced for being %s, and delete takes only "
                "ladder units" % reasons[name].replace("_", " "))
    if unit is None:
        return "the project has no unit of that name"
    running = [task.name for task in tasks.running(project, unit.entity)]
    if running:
        return ("the task %s runs it: take it out of that task's RUNS in %s "
                "and import, then delete it" % (running[0], taskruns.TASKS))
    return None


def left(was, after, names):
    """What keeps the project read after a delete from being the one read
    before less the units named: each named unit still there, and each
    other unit whose text, or whose being there, is not as it was. `was`
    is `units` of the project before, read before anything was written: a
    store project is written where it lies."""
    now = units(after)
    problems = ["%s is still there" % name for name in names if name in now]
    for name, text in was.items():
        if name in names:
            continue
        if name not in now:
            problems.append("%s is gone too" % name)
        elif now[name] != text:
            problems.append("%s changed" % name)
    problems.extend("%s came" % name for name in now if name not in was)
    return problems


def units(project):
    """Every unit by name: its text when it has a file, else the reason it
    has none."""
    snapshot = Snapshot(project)
    found = {item.unit: item.text for item in snapshot.items}
    found.update((row["unit"], row["reason"]) for row in snapshot.not_synced)
    return found
