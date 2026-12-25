"""The settings file next to the project (SPEC 4.5).

`Line.smc2` sits beside `Line.smcint.json`, and the store project `Line`
has its `Line.smcint.json` in the current directory. The file is written by
hand, so a typo in it is a certainty, and a misspelt key that quietly does
nothing is worse than a command that refuses to run: an unknown key, a wrong
type or broken JSON refuses the whole command and prints the table (SPEC
D12).

The schema below is the only one, and `read` is the only validator.
"""
import json
import ntpath
import os

TEXT = "a string"
FLAG = "true or false"
COUNT = "a whole number"

# `sync_folder` is the one setting with no default: there is no sensible
# guess for where somebody's files go.
NO_DEFAULT = object()

SCHEMA = (
    ("sync_folder", TEXT, NO_DEFAULT,
     "where the text lives; relative to the folder holding this file"),
    ("safety_backup", FLAG, True,
     "copy the project aside, as a project file, before an import"),
    ("backup_folder", TEXT, ".smcint-backup",
     "where those copies go; relative as above"),
    ("backup_retention_count", COUNT, 10, "how many of those to keep"),
    ("auto_delete_orphans", FLAG, False,
     "delete orphaned files on export without --delete-orphans"),
    ("debug", FLAG, False, "keep check's scratch directory and write logs"),
)
KINDS = {name: kind for name, kind, _default, _meaning in SCHEMA}
DEFAULTS = {name: default for name, _kind, default, _meaning in SCHEMA
            if default is not NO_DEFAULT}
SUFFIX = ".smcint.json"

# bool is listed apart from int because Python counts True as 1, and
# `"backup_retention_count": true` is a mistake worth naming.
_ACCEPTS = {TEXT: lambda value: isinstance(value, str),
            FLAG: lambda value: isinstance(value, bool),
            COUNT: lambda value: isinstance(value, int)
            and not isinstance(value, bool)}


class Invalid(ValueError):
    """The settings file cannot be used, and the message says how to fix it.

    Every refusal carries the whole table: the reader is looking at a file
    they wrote by hand, and the next thing they need is the list of names
    that are spelt that way.
    """


def path_for(project_path):
    """The settings file that belongs to this project file."""
    return os.path.splitext(os.path.normpath(project_path))[0] + SUFFIX


def path_for_store(name):
    """The settings file of the store project of this name.

    A store project has no folder of its user's to sit in, so its file is
    looked for where the command is run.
    """
    return os.path.abspath(name + SUFFIX)


def read(path):
    """Every setting, the file's where it has one and the default elsewhere.

    A file that is not there is the normal state of a project nobody has set
    up; it yields the defaults. `sync_folder` is absent until somebody sets
    it, for the reason at NO_DEFAULT.
    """
    try:
        # utf-8-sig: Notepad saves with a byte order mark, and a file
        # somebody wrote by hand must not be refused for it.
        with open(path, encoding="utf-8-sig") as handle:
            text = handle.read()
    except FileNotFoundError:
        return dict(DEFAULTS)
    except (OSError, UnicodeDecodeError) as exc:
        raise Invalid(_refusal(path, "it cannot be read: %s" % exc)) from exc
    return dict(DEFAULTS, **_checked(path, _parsed(path, text)))


def folder(setting, settings_path):
    """Where a folder setting points, absolute.

    A path that does not name its own root belongs to the folder holding the
    settings file. The only other base on offer is the working directory, and
    a setting that works or not depending on where the command was typed is
    not a setting.
    """
    raw = setting.strip().replace("\\", "/")
    if _anchored(raw):
        return os.path.normpath(raw)
    return os.path.normpath(os.path.join(
        os.path.dirname(os.path.abspath(settings_path)), raw))


def table():
    """The schema as lines a person can read, one setting a line."""
    lines = []
    for name, kind, default, meaning in SCHEMA:
        shown = ("no default" if default is NO_DEFAULT
                 else "default " + json.dumps(default))
        lines.append("  %-24s %-34s %s" % (name, kind + ", " + shown, meaning))
    return lines


def _parsed(path, text):
    try:
        found = json.loads(text)
    except ValueError as exc:
        raise Invalid(_refusal(path, "it is not valid JSON: %s"
                               % exc)) from exc
    if not isinstance(found, dict):
        raise Invalid(_refusal(path, "the top level is not an object"))
    return found


def _checked(path, found):
    for key, value in found.items():
        if key not in KINDS:
            raise Invalid(_refusal(path, "%s is not a setting smcint knows"
                                   % json.dumps(key)))
        if not _ACCEPTS[KINDS[key]](value):
            raise Invalid(_refusal(path, "%s wants %s, not %s"
                                   % (key, KINDS[key], json.dumps(value))))
    return found


def _anchored(path):
    """Does the path name its own root: a drive, a share, a leading slash?

    Read as Windows reads it, because the file sits beside a Windows project.
    """
    drive, rest = ntpath.splitdrive(path)
    return bool(drive) or rest[:1] in ("/", "\\")


def _refusal(path, problem):
    return "\n".join(["cannot use %s: %s" % (path, problem), "",
                      "The settings smcint knows:"] + table())
