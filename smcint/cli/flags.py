"""The shape of the command line (SPEC 4.1).

Only what is built is accepted. A command or a flag that is not built is
refused as a usage error: a flag that is taken and then ignored would be a
silent failure with a help text.

Every command on a project says where the project is with exactly one of
`--project` and `--store` (SPEC D1).
"""
import argparse
import re

from smcint import __version__
from smcint.cli import installed, setup, sim

DESCRIPTION = ("Move the .st text of an OMRON Sysmac Studio project in and "
               "out of the project, whether an IDE has it open or not.")
YES = "yes"


def build_parser():
    parser = argparse.ArgumentParser(prog="smcint", description=DESCRIPTION)
    parser.add_argument("--version", action="version",
                        version="smcint " + __version__)
    commands = parser.add_subparsers(dest="command", required=True,
                                     metavar="COMMAND")
    _json(commands.add_parser(
        "version", help="which smcint this is, on what Python and Windows"))
    export = _syncing(commands.add_parser(
        "export", help="write the project out as text"))
    export.add_argument(
        "--delete-orphans", action="store_true",
        help="delete the files whose unit is gone, if the last export wrote "
             "them and nobody has touched them since")
    _syncing(commands.add_parser(
        "compare", help="list what differs between the project and the text; "
                        "change nothing but what an open IDE saves"))
    _where(commands.add_parser(
        "discover", help="name every unit and the kind it counted as, "
                         "synced or not"))
    importing = _yes(_syncing(commands.add_parser(
        "import", help="put the text into the project an IDE has open; "
                       "disk wins")),
        "overwrite and delete in the project whatever differs from the text")
    importing.add_argument(
        "--reopen", action="store_true",
        help="with an IDE on a project of its list, have it close the "
             "project, write what its own import cannot carry (settings, "
             "tasks' programs, deletions, a ladder unit's inline boxes and "
             "variables) and open it again; whether the "
             "IDE then shows what was written has not been seen")
    deleting = _yes(_where(commands.add_parser(
        "delete", help="take out of the project units no text holds, "
                       "ladder ones, by name")),
        "delete the units named")
    deleting.add_argument(
        "--unit", metavar="NAME", action="append", required=True,
        help="a unit discover lists as not synced for being ladder; may be "
             "given more than once")
    _syncing(commands.add_parser(
        "build", help="rebuild in the IDE that has the project open and "
                      "report its error list"))
    check = _syncing(commands.add_parser(
        "check", help="compile the text with the vendor compiler, no IDE "
                      "involved, and report errors by file and line"))
    check.add_argument(
        "--unit", metavar="NAME", action="append", default=[],
        help="compile only this unit; may be given more than once")
    check.add_argument(
        "--jobs", metavar="N", type=_count,
        help="how many units to compile at a time")
    verify = _yes(_syncing(commands.add_parser(
        "verify", help="import, export, compare and check, one after the "
                       "other; ok only if all four are")),
        "import first, which overwrites and deletes in the project "
        "whatever differs from the text")
    verify.add_argument(
        "--jobs", metavar="N", type=_count,
        help="how many units to compile at a time")
    # What its steps read and a verify does not offer: it exports without
    # deleting orphans and checks every unit.
    verify.set_defaults(delete_orphans=False, unit=[])
    _store(commands.add_parser(
        "store", help="the projects in the IDE's store"))
    setup.add_to(commands, _json)
    installed.add_to(commands, _json)
    sim.add_to(commands, _json, _seconds)
    return parser


def _store(command):
    actions = command.add_subparsers(dest="action", required=True,
                                     metavar="ACTION")
    _json(actions.add_parser(
        "list", help="name, id, last save, and whether an IDE has it open"))
    pull = _json(actions.add_parser(
        "pull", help="pack one store project's last saved state into a "
                     "project file"))
    pull.add_argument("--store", required=True, metavar="NAME",
                      help="the project's name in the IDE's list, or the "
                           "start of its id")
    pull.add_argument("--project", required=True, metavar="P",
                      help="the project file to write")
    _yes(pull, "overwrite P when it exists")
    new = _json(actions.add_parser(
        "new", help="have an IDE make a project for one controller, and "
                    "leave it open in that IDE"))
    new.add_argument("--store", required=True, metavar="NAME",
                     type=_new_name,
                     help="what the IDE's list is to call the project; a "
                          "name no project of the list has")
    new.add_argument("--device", required=True, metavar="MODEL-DETAIL",
                     type=_device,
                     help="the controller, as the IDE's lists have it: "
                          "NX1P2-1040DT")
    new.add_argument("--unit-version", required=True, metavar="V",
                     type=_unit_version,
                     help="the controller's unit version, as the IDE's "
                          "list has it: 1.40")
    new.add_argument(
        "--timeout", metavar="SECONDS", type=_seconds,
        help="how long one thing asked of the IDE may take")


def _json(command):
    command.add_argument("--json", action="store_true",
                         help="print the result as one JSON object")
    return command


def _yes(command, meaning):
    command.add_argument("-y", "--" + YES, action="store_true", help=meaning)
    return command


def _where(command):
    # Neither is required: a command line that names no project is about
    # the one the current directory's smcint.json names (SPEC 4.5).
    where = command.add_mutually_exclusive_group()
    where.add_argument("--project", metavar="P",
                       help="the project file (.smc2)")
    where.add_argument(
        "--store", metavar="NAME",
        help="a project of the IDE's store: its name in the IDE's list, or "
             "the start of its id when two share a name")
    command.add_argument(
        "--settings", metavar="F",
        help="the settings file; by default the one named after the "
             "project, beside a project file or in the current directory "
             "for a store project")
    command.add_argument(
        "--timeout", metavar="SECONDS", type=_seconds,
        help="how long one step may take: one thing asked of an open "
             "IDE, or the compiler on one file")
    return _json(command)


def _syncing(command):
    command.add_argument(
        "--sync-dir", metavar="D",
        help="where the text lives, for this run; overrides the settings "
             "file's sync_folder and is never written back")
    return _where(command)


def _new_name(text):
    if not text or text != text.strip() \
            or any(ord(char) < 32 for char in text):
        raise argparse.ArgumentTypeError(
            "%r is not a name for a project: text on one line, with no "
            "space at either end" % text)
    return text


def _device(text):
    """A controller as it is sold, in the two halves the IDE's lists have
    it in: (model, detail)."""
    found = re.fullmatch(r"([A-Z0-9]+)-([A-Z0-9]+)", text)
    if not found:
        raise argparse.ArgumentTypeError(
            "%r is not a controller's model and detail, as NX1P2-1040DT"
            % text)
    return found.groups()


def _unit_version(text):
    if not re.fullmatch(r"[0-9]{1,2}\.[0-9]{2}", text):
        raise argparse.ArgumentTypeError(
            "%r is not a unit version, as 1.40" % text)
    return text


def _count(text):
    if not (text.isascii() and text.isdigit() and int(text) > 0):
        raise argparse.ArgumentTypeError(
            "%r is not a whole number above zero" % text)
    return int(text)


def _seconds(text):
    try:
        seconds = float(text)
    except ValueError:
        seconds = 0
    if not 0 < seconds < float("inf"):
        raise argparse.ArgumentTypeError(
            "%r is not a number of seconds above zero" % text)
    return seconds
