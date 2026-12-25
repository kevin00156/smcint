"""`smcint setup`: register, or remove, the task the IDE helper is started
through (SPEC 4.1, D10, D17).

    smcint setup            install the helper and register the task
    smcint setup --remove   delete the task and the installed helper
    smcint setup --check    ask the installed helper which IDE windows it sees

The work is smcint/ide/install.py. It needs elevation, and a command line
that does not have it starts itself again with it: Windows asks, once, and
that run leaves what it did in a file for this one to report. `--check`
needs none; it goes the way every later command goes, through the task.
"""
import argparse
import contextlib
import json
import os
import secrets
import tempfile

from smcint.cli.exits import EXIT_FAILED, EXIT_NO_IDE, Stop
from smcint.sync.outcome import Outcome

ENDS_WITHIN_S = 300


def add_to(commands, json_flag):
    command = json_flag(commands.add_parser(
        "setup", help="register (or remove) the task the IDE helper is "
                      "started through; asks for elevation, once"))
    either = command.add_mutually_exclusive_group()
    either.add_argument("--remove", action="store_true",
                        help="delete the task and the installed helper")
    either.add_argument("--check", action="store_true",
                        help="ask the installed helper, through the task, "
                             "which IDE windows it sees")
    # What the run that is not elevated tells the elevated one it starts:
    # where to leave its account, and for which account it asks.
    command.add_argument("--report", help=argparse.SUPPRESS)
    command.add_argument("--asked-by", help=argparse.SUPPRESS)


def run(asked):
    ns = asked.ns
    if os.name != "nt":
        raise Stop("setup registers a Windows scheduled task, and this is "
                   "not Windows", code=EXIT_NO_IDE)
    # Not at the top: everything behind these loads Windows libraries, and
    # the rest of the command line works without them.
    from smcint.ide import call, install
    if ns.check:
        return _checked(call)
    if ns.report:
        return _reported(ns, install)
    if install.elevated():
        return Outcome(_done(_work, ns, install))
    return Outcome(_done(_through_elevation, ns, install))


def _work(ns, install):
    return install.remove() if ns.remove else install.install(ns.asked_by)


def _done(work, ns, install):
    try:
        return work(ns, install)
    except install.Declined as exc:
        raise Stop(str(exc), code=EXIT_NO_IDE) from exc
    except install.Refused as exc:
        raise Stop(str(exc), code=EXIT_FAILED) from exc


def _reported(ns, install):
    """The elevated run: do it, and leave what happened where the run that
    started this one will read it."""
    from smcint.ide.resultfile import ResultFile, Unwritable
    try:
        # Taken first, as the helper takes its result file: work whose
        # account has nowhere to go is not done.
        out = ResultFile(ns.report)
    except Unwritable as exc:
        raise Stop(str(exc)) from exc
    try:
        if not install.elevated():
            raise install.Refused("this run was to be elevated and is not")
        data = _work(ns, install)
    except install.Refused as exc:
        out.write({"error": str(exc)})
        raise Stop(str(exc)) from exc
    except BaseException as exc:
        out.write({"error": "%s: %s" % (type(exc).__name__, exc)})
        raise
    out.write({"data": data})
    return Outcome(data)


def _through_elevation(ns, install):
    # A name nobody can know beforehand, for a file the elevated run
    # creates new. Not in a folder made for it with `tempfile`: such a
    # folder is its owner's alone, a file an elevated run makes in it is
    # owned by the administrators, and this run could then not read it.
    report = os.path.join(tempfile.gettempdir(),
                          "smcint-setup-%s.json" % secrets.token_hex(16))
    # `-m smcint` from the folder this smcint is in: the elevated run is
    # this code whether or not it was ever installed as a package.
    here = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    arguments = ["-m", "smcint", "setup", "--report", report,
                 "--asked-by", install.current_user()]
    try:
        code = install.elevate(
            arguments + (["--remove"] if ns.remove else []), here,
            ENDS_WITHIN_S)
        try:
            with open(report, encoding="utf-8") as opened:
                said = json.load(opened)
        except (OSError, ValueError) as exc:
            raise install.Refused(
                "the elevated setup ended with exit code %d and left no "
                "account of what it did" % code) from exc
    finally:
        with contextlib.suppress(OSError):
            os.remove(report)
    if "data" not in said:
        raise install.Refused(said["error"])
    return said["data"]


def _checked(call):
    try:
        result = call.ask("find")
    except call.Unavailable as exc:
        raise Stop("%s (%s)" % (exc, exc.reason), code=EXIT_NO_IDE) from exc
    outcome = Outcome({"helper": result["code"],
                       "elapsed_s": result["elapsed_s"],
                       "windows": result["data"].get("windows", [])})
    if not result["ok"]:
        outcome.fail(result["error"])
    return outcome
