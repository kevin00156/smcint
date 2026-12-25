"""The command line: argument parsing, the record, exit codes (SPEC 5.2).

    smcint version
    smcint export   --project C:\\p\\Line.smc2
    smcint compare  --store Line --sync-dir C:\\p\\text
    smcint import   --store Line -y
    smcint delete   --store Line --unit Program0 -y
    smcint build    --store Line --json
    smcint check    --project C:\\p\\Line.smc2 --unit Conveyor
    smcint store list
    smcint store new --store Line --device NX1P2-1040DT --unit-version 1.40
    smcint sim read LS1 Programs.Comp.p106.autoStep

The work is elsewhere: smcint/cli/flags.py is the shape of the command line,
smcint/cli/settings.py reads the settings file, smcint/cli/report.py does the
printing, smcint/cli/exits.py holds the exit codes, smcint/sync does what
the commands are named after, and smcint/reach finds the project and the
IDE that has it open. This file is what becomes of a parsed command.

Every command on a project refuses in one order: the place, the settings
file, the sync folder, a missing `-y`, and only then is anything asked of
an IDE.
"""
import os
import platform
import sys
import time
from datetime import datetime
from functools import partial

from smcint import __version__
from smcint.check.run import NoCompiler, check
from smcint.cli import chosen, flags, installed, report, settings, setup, \
    sim, wiring
from smcint.cli.exits import EXIT_FAILED, EXIT_NO_IDE, EXIT_OK, EXIT_USAGE, \
    Stop, of_failure
from smcint.project.errors import ProjectError
from smcint.reach import backup, saved, started, where
from smcint.reach.building import build_through, rebuilt
from smcint.reach.creating import create
from smcint.reach.deleting import delete_directly, delete_through
from smcint.reach.direct import import_directly
from smcint.reach.errors import NO_IDE, ReachError
from smcint.reach.helper import Helper
from smcint.reach.importing import import_through
from smcint.reach.reopen import import_by_reopening
from smcint.store import entries
from smcint.store.errors import StoreError
from smcint.store.pack import pack
from smcint.sync.compare import compare
from smcint.sync.discover import discover
from smcint.sync.errors import SyncError
from smcint.sync.export import export
from smcint.sync.outcome import INFO, WARNING, Outcome
from smcint.sync.snapshot import Snapshot

SYNC_DIR_FLAG = "sync-dir"


class Run:
    """One command line being answered.

    `helper` is the IDE that has the project open, from the moment the
    command finds there is one. Whatever the command then comes to, the
    record says which window was worked on (SPEC 4.3).
    """

    def __init__(self, ns, world):
        self.ns = ns
        self.world = world
        self.helper = None

    @property
    def command(self):
        return " ".join(filter(None, [self.ns.command,
                                      getattr(self.ns, "action", None)]))

    def through(self):
        """What a command that went through the helper adds to its
        record."""
        if self.helper is None:
            return {}
        return {"ide": self.helper.ide, "notes": self.helper.notes}


def run_version(_run):
    return Outcome({"version": __version__,
                    "python": platform.python_version(),
                    "os": platform.platform()})


def run_export(run):
    place, path, values = _where(run)
    sync_dir = _sync_dir(run.ns, path, values)
    return export(_read(run, place), sync_dir,
                  delete_orphans=run.ns.delete_orphans
                  or values["auto_delete_orphans"])


def run_compare(run):
    place, path, values = _where(run)
    sync_dir = _sync_dir(run.ns, path, values)
    return compare(_read(run, place), sync_dir)


def run_discover(run):
    # No sync folder is not a reason to refuse: discover is what somebody
    # runs because the export did not work. A settings file that cannot be
    # read is a different thing, and refuses here as everywhere (SPEC 4.5).
    place, _path, _values = _where(run)
    return discover(_read(run, place))


def run_import(run):
    place, path, values = _where(run)
    sync_dir = _sync_dir(run.ns, path, values)
    _confirmed(run.ns, "import overwrites and deletes in the project "
               "whatever differs from the text; go ahead?")
    keep_copy = _keep_copy(run, place, path, values)
    if not _open(run, place):
        return import_directly(place, sync_dir, keep_copy, run.world)
    if getattr(run.ns, "reopen", False):
        return import_by_reopening(place, run.helper, sync_dir, keep_copy,
                                   run.world, run.ns.timeout)
    return import_through(place, run.helper, sync_dir, keep_copy,
                          run.world, run.ns.timeout)


def run_delete(run):
    place, path, values = _where(run)
    _confirmed(run.ns, "delete takes the units named out of the project; "
               "go ahead?")
    keep_copy = _keep_copy(run, place, path, values)
    if not _open(run, place):
        return delete_directly(place, run.ns.unit, keep_copy, run.world)
    return delete_through(place, run.ns.unit, run.helper, keep_copy,
                          run.world, run.ns.timeout)


def _keep_copy(run, place, path, values):
    """What copies the project aside before a change (SPEC D19); None when
    the settings say to keep no copy."""
    if not values["safety_backup"]:
        return None
    return partial(backup.keep, place,
                   settings.folder(values["backup_folder"], path),
                   values["backup_retention_count"], run.world.timestamp())


def run_build(run):
    place, path, values = _where(run)
    sync_dir = _text_folder(run.ns, path, values)
    if _open(run, place):
        return build_through(place, run.helper, sync_dir, run.world,
                             run.ns.timeout)
    snapshot = Snapshot(place.project())
    with started.on_a_copy(place, run.world, run.ns.timeout) as copy:
        run.helper = copy.helper
        outcome = rebuilt(copy.helper, snapshot, sync_dir)
    outcome.say(INFO, "no IDE had %s open: it was built as a copy named %s, "
                "in an IDE started for that and closed again"
                % (place.name, copy.name))
    for remark in copy.remarks:
        outcome.say(WARNING, remark)
    return outcome


def run_check(run):
    # The project is read where it lies, open in an IDE or not: the text
    # is what is checked, the command needs no desktop (SPEC 4.1), and
    # having an IDE save for it would make it need one.
    place, path, values = _where(run)
    sync_dir = _sync_dir(run.ns, path, values)
    try:
        return check(where.as_it_lies(place, run.world), sync_dir,
                     _install(run.world),
                     only=run.ns.unit, jobs=run.ns.jobs,
                     timeout=run.ns.timeout, keep=values["debug"])
    except NoCompiler as exc:
        raise Stop(str(exc), code=EXIT_NO_IDE) from exc


def _install(world):
    """The Sysmac Studio whose compiler `check` uses: the first that has
    one (SPEC 6.6)."""
    found = world.installs()
    for install in found:
        if install.compiler:
            return install
    if found:
        why = "none of the installs has it: " + ", ".join(
            install.path for install in found)
    else:
        why = "this machine has none installed"
    raise Stop("check needs the compiler of an installed Sysmac Studio, "
               "and " + why, code=EXIT_NO_IDE)


VERIFY = ("import", "export", "compare", "check")


def run_verify(run):
    """import, export, compare, check: ok only if all four are (SPEC 4.1).

    Each of the first three can report success having done nothing that
    matters. Asked one after the other they are a round trip that was
    looked at: the text went in, came out again as the project now has it,
    and the two no longer differ. `check` then says whether the vendor
    compiler takes what went in. A step that is not ok is the last one
    taken, and the record says how far the run came.

    The import is not undone by a later step that fails: the project then
    holds the text, and the record says which step did not agree. So what
    can be known beforehand is asked beforehand: a machine with no
    compiler is refused before anything is imported.
    """
    _confirmed(run.ns, "verify imports first, which overwrites and deletes "
               "in the project whatever differs from the text; go ahead?")
    _install(run.world)
    steps = []
    outcome = Outcome({"steps": steps})
    for name in VERIFY:
        try:
            made = COMMANDS[name](run)
        except Stop as stop:
            if not steps:
                # Nothing was done yet: the command line is what is wrong.
                raise
            steps.append({"step": name, "ok": False, "error": stop.error,
                          "data": None})
            outcome.fail("%s: %s" % (name, stop.error),
                         NO_IDE if stop.code == EXIT_NO_IDE else None)
            break
        except (ReachError, ProjectError, SyncError, StoreError) as exc:
            steps.append({"step": name, "ok": False, "error": str(exc),
                          "data": getattr(exc, "data", None)})
            outcome.fail("%s: %s" % (name, exc),
                         getattr(exc, "failure", None))
            break
        problem = made.error or _still_differs(name, made)
        steps.append({"step": name, "ok": problem is None,
                      "error": problem, "data": made.data})
        outcome.messages.extend(
            dict(message, text="%s: %s" % (name, message["text"]))
            for message in made.messages)
        if problem:
            outcome.fail("%s: %s" % (name, problem), made.failure)
            break
    return outcome


def _still_differs(name, made):
    """Why a compare that ran is not a pass: it found something."""
    if name != "compare" or not made.data["changes"]:
        return None
    return "after the import and the export, project and text differ in " \
        + ", ".join("%(unit)s (%(state)s)" % row
                    for row in made.data["changes"])


def run_store_list(run):
    world = run.world
    return Outcome({"store": world.store, "projects": [
        {"name": entry.name, "id": entry.id, "saved": _when(entry.saved),
         "open": bool(entry.pids), "pids": list(entry.pids)}
        for entry in entries.entries(world.store, world.is_ide)]})


def run_store_pull(run):
    ns, world = run.ns, run.world
    entry = entries.resolve(world.store, ns.store, world.is_ide)
    target = os.path.abspath(ns.project)
    if os.path.exists(target):
        _confirmed(ns, "%s exists; overwrite it?" % target)
    pack(entry.path, target)
    outcome = Outcome({"project": target, "name": entry.name,
                       "id": entry.id, "open": bool(entry.pids)})
    if entry.pids:
        outcome.say(WARNING, "an IDE has %s open: the file holds the "
                    "project as it was last saved, and what is not saved "
                    "in the IDE is not in it" % entry.name)
    return outcome


def run_store_new(run):
    ns = run.ns
    model, detail = ns.device
    return create(ns.store, model, detail, ns.unit_version, run.world,
                  ns.timeout, run)


COMMANDS = {
    "version": run_version,
    "export": run_export,
    "compare": run_compare,
    "discover": run_discover,
    "import": run_import,
    "delete": run_delete,
    "build": run_build,
    "check": run_check,
    "verify": run_verify,
    "store list": run_store_list,
    "store pull": run_store_pull,
    "store new": run_store_new,
    "setup": setup.run,
    "installs": installed.run,
    "sim read": partial(sim.answer, work=sim.run_read),
    "sim write": partial(sim.answer, work=sim.run_write),
    "sim trace": partial(sim.answer, work=sim.run_trace),
}


def main(argv=None, world=None):
    """Answer one command line; the exit code.

    `world` is the command's surroundings (smcint/reach/surroundings.py),
    for a caller that has its own; the real ones otherwise.
    """
    _unicode_output()
    ns = flags.build_parser().parse_args(argv)
    started = time.monotonic()
    run = Run(ns, world or wiring.real())
    code, result = _answer(run)
    report.show(report.record(run.command, time.monotonic() - started,
                              **result, **run.through()), ns.json)
    return code


def _answer(run):
    """One parsed command line, to its exit code and the record's fields."""
    try:
        outcome = COMMANDS[run.command](run)
    except Stop as stop:
        return stop.code, {"ok": False, "error": stop.error,
                           "needs_input": stop.needs_input}
    except ReachError as exc:
        return of_failure(exc.failure), {"ok": False, "error": str(exc),
                                         "data": exc.data}
    except (ProjectError, SyncError, StoreError) as exc:
        return EXIT_FAILED, {"ok": False, "error": str(exc)}
    return (EXIT_OK if outcome.ok else of_failure(outcome.failure),
            {"ok": outcome.ok, "data": outcome.data,
             "messages": outcome.messages, "error": outcome.error})


def _where(run):
    """The project's place, its settings file's path and what that says.

    Asks nothing of an IDE. The place comes first because a store
    project's settings file is named after the project, and the command
    line may have named the project by its id.
    """
    ns = run.ns
    if ns.project is None and ns.store is None:
        ns.project, ns.store = _chosen()
    place = where.place(ns.project, ns.store, run.world)
    path = ns.settings or (settings.path_for(ns.project) if ns.project
                           else settings.path_for_store(place.name))
    try:
        return place, path, settings.read(path)
    except settings.Invalid as exc:
        raise Stop(str(exc), code=EXIT_USAGE) from exc


def _chosen():
    """The project a command line that names none is about: the one the
    current directory's file names (smcint/cli/chosen.py)."""
    try:
        named = chosen.read(os.getcwd())
    except chosen.Invalid as exc:
        raise Stop(str(exc), code=EXIT_USAGE) from exc
    if named is None:
        raise Stop("the command line names no project: give --project P or "
                   "--store NAME, or put a file %s in this folder that "
                   "holds one of the two, as {\"store\": \"NAME\"}"
                   % chosen.FILE, code=EXIT_USAGE)
    return named


def _text_folder(ns, settings_path, values):
    """Where the text lives, or None when nothing says."""
    if ns.sync_dir:
        return os.path.abspath(ns.sync_dir)
    if values.get("sync_folder"):
        return settings.folder(values["sync_folder"], settings_path)
    return None


def _sync_dir(ns, settings_path, values):
    found = _text_folder(ns, settings_path, values)
    if found is None:
        question = ("where does the text live? Set sync_folder in %s"
                    % settings_path)
        raise Stop(question,
                   needs_input={"question": question, "arg": SYNC_DIR_FLAG})
    return found


def _confirmed(ns, question):
    """Stop unless the command line said yes to changing something."""
    if not ns.yes:
        raise Stop(question,
                   needs_input={"question": question, "arg": flags.YES})


def _open(run, place):
    """Find the IDE that has the project open. Is there one?"""
    ide = where.ide_on(place, run.world, run.ns.timeout)
    if ide is not None:
        run.helper = Helper(run.world.ask, ide, run.ns.timeout)
    return ide is not None


def _read(run, place):
    """The project to read: as an open IDE has just saved it (SPEC D18),
    or as it lies."""
    if _open(run, place):
        return saved.fresh(place, run.helper, run.world, run.ns.timeout)
    return place.project()


def _when(seconds):
    return datetime.fromtimestamp(seconds).isoformat(timespec="seconds")


def _unicode_output():
    """Print names as they are, whatever the console's code page is.

    Units and variables are named in the language of whoever wrote the
    project, and a record that cannot be printed is a command that crashed
    after doing its work.
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
