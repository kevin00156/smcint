"""The project a folder's commands are about (SPEC 4.5).

A command line names its project with `--project P` or `--store NAME`. A
folder somebody works in is about one project, though, and a name with a
space, a `#` or a character outside ASCII in it has to be quoted anew on
every line, by a person or an agent, each time a chance to get it wrong. So
the folder can say it once: a file `smcint.json` in the current directory,

    {"store": "Line"}        or        {"project": "Line.smc2"}

and a command line that names no project means that one. A command line
that names one is about the one it names.

It holds that and nothing else. What a project's own settings are is in the
file named after the project (smcint/cli/settings.py), which cannot be found
before the project is known. Like that file it is written by hand, so an
unknown key, a wrong type or broken JSON refuses the command and says what
the file may hold (SPEC D12).
"""
import json
import os

FILE = "smcint.json"
PROJECT = "project"
STORE = "store"


class Invalid(ValueError):
    """The file cannot be used, and the message says how to fix it."""


def read(folder):
    """What the folder's file names, as (project file, store name) with one
    of the two None; None when the folder has no such file.

    A project file that is not given in full is in the folder the file is
    in: the only other folder on offer is the working directory, which is
    the same one today and would not be for a file found any other way.
    """
    path = os.path.join(folder, FILE)
    try:
        # utf-8-sig: Notepad saves with a byte order mark.
        with open(path, encoding="utf-8-sig") as handle:
            text = handle.read()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise Invalid(_refusal(path, "it cannot be read: %s" % exc)) from exc
    said = _parsed(path, text)
    if PROJECT in said:
        return os.path.normpath(os.path.join(folder, said[PROJECT])), None
    return None, said[STORE]


def _parsed(path, text):
    try:
        said = json.loads(text)
    except ValueError as exc:
        raise Invalid(_refusal(path, "it is not JSON: %s" % exc)) from exc
    if not isinstance(said, dict):
        raise Invalid(_refusal(path, "it is not a JSON object"))
    unknown = sorted(set(said) - {PROJECT, STORE})
    if unknown:
        raise Invalid(_refusal(path, "it holds %s, which is not a key of "
                               "this file" % ", ".join(unknown)))
    if len(said) != 1:
        raise Invalid(_refusal(path, "it names %s"
                               % ("no project" if not said else
                                  "a project file and a store project")))
    (key, value), = said.items()
    if not isinstance(value, str) or not value.strip():
        raise Invalid(_refusal(path, "%s is not a string with something in "
                               "it" % key))
    return said


def _refusal(path, problem):
    return ("%s cannot be used: %s. The file holds one key and no other: "
            "\"%s\", a project file (.smc2), or \"%s\", the name of a "
            "project in the IDE's list" % (path, problem, PROJECT, STORE))
