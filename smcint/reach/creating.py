"""store new: a project that was not there, made by an IDE (SPEC 4.1, 6.5).

Only an IDE makes a project: what a new one of a model and a version
holds is the IDE's to say. So an IDE is started for it, the project made
on its start page, and saved. The steps, in the order they are taken:

1. a name some project of the store already has is refused: `--store`
   means a project by its name, and a second one of the name would be
   told from the first only by its id;
2. the helper starts an IDE and has it make the project
   (smcint/ide/operations.py). A form that did not come to say what was
   asked for is not sent, and the IDE that was started for it is closed
   again;
3. the IDE saves, and the store is looked at: the run is ok only if it
   holds one project of the name that was not there before, held by that
   IDE, whose controller reads back as the model, the detail and the
   version that were asked for.

The IDE stays open on the project, as an IDE does in which an engineer has
just made one: the commands that follow find it there, and adding a slave
or an axis needs it (SPEC 6.1). It is the user's to close.
"""
from smcint.project.container import open_container
from smcint.project.errors import ProjectError
from smcint.project.index import Project
from smcint.reach import helper as helpers
from smcint.reach.errors import HelperFailed, ReachError, Refused
from smcint.reach.helper import SAVE, Helper
from smcint.reach.where import Ide
from smcint.store import entries
from smcint.sync.discover import discover
from smcint.sync.outcome import INFO, Outcome

_LEFT_OPEN = "the IDE that was started (process %d) is still open%s"


def create(name, model, detail, version, world, timeout=None, run=None):
    """Make the project; the outcome. `run` is the command being answered,
    which is told the IDE once there is one (smcint/cli)."""
    before = entries.entries(world.store, world.is_ide)
    same = [entry for entry in before if entry.name == name]
    if same:
        raise Refused("the IDE's list has a project named %r already (%s); "
                      "nothing was started and nothing made"
                      % (name, ", ".join(entry.id for entry in same)))
    asked = {"model": model, "detail": detail, "version": version}
    try:
        pid = helpers.created(world.ask, name, model, detail, version,
                              timeout)
    except HelperFailed as exc:
        raise _Left(exc, _left(exc.done, world, timeout)) from exc
    helper = Helper(world.ask, Ide(pid, name), timeout)
    if run is not None:
        run.helper = helper
    outcome = Outcome(dict(asked, name=name, id=None, pid=pid))
    try:
        helper.do(SAVE)
        entry = _made(name, pid, {each.id for each in before}, world)
        outcome.data["id"] = entry.id
        found = discover(Project(open_container(entry.path))).data["models"]
    except (ReachError, ProjectError) as exc:
        outcome.fail("%s; %s" % (exc, _LEFT_OPEN % (pid, " on the project")),
                     getattr(exc, "failure", None))
        return outcome
    said = [{key: row[key] for key in asked} for row in found]
    outcome.data["controllers"] = found
    if said != [asked]:
        outcome.fail("the project was made and saved, and its controller "
                     "does not read back as what was asked for: it says %s; "
                     % (said or "nothing")
                     + _LEFT_OPEN % (pid, " on the project"))
        return outcome
    outcome.say(INFO, "%s is open in an IDE that was started for it "
                "(process %d) and is left open: the commands that follow "
                "find it there" % (name, pid))
    return outcome


def _made(name, pid, before, world):
    """The one project of the store that was not there, has the name, and
    is held by the IDE that made it."""
    made = [entry for entry in entries.entries(world.store, world.is_ide)
            if entry.id not in before and entry.name == name
            and pid in entry.pids]
    if len(made) != 1:
        raise ReachError(
            "the IDE made and saved the project, and the store holds %d "
            "new projects named %r that this IDE has open, where one was "
            "expected" % (len(made), name))
    return made[0]


def _left(done, world, timeout):
    """What a run that failed in the helper leaves behind, said in words.

    An IDE that was not brought to press Create shows its start page and
    has nothing to lose: it is closed again. One that was is left as it
    is, with whatever it shows.
    """
    pid = done.get("pid")
    if pid is None:
        return []
    if done.get("created"):
        return [_LEFT_OPEN % (pid, " and may show the new project, which "
                              "was not saved")]
    try:
        if helpers.on_start_page(world.ask, pid, timeout):
            helpers.close_start_page(world.ask, pid, timeout)
    except ReachError:
        pass
    if world.is_ide(pid):
        return [_LEFT_OPEN % (pid, ", with no project made")]
    return ["no project was made, and the IDE that was started is closed "
            "again"]


class _Left(ReachError):
    """What stopped the command, with what of the started IDE is still
    there at the end of the message."""

    def __init__(self, cause, left):
        ReachError.__init__(self, "; ".join([str(cause)] + list(left)))
        self.failure = cause.failure
        self._data = cause.data

    @property
    def data(self):
        return self._data
