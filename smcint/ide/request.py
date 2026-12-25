"""The one request a helper run reads (SPEC 6.5, D17).

    {"operation": "rebuild", "arguments": {"project": "Line"}}

The helper runs elevated on the word of a file that anything running as the
user can write. So a request can only name one of a fixed list of
operations and give each the arguments listed for it here, of the type
listed; a key that is not listed refuses the whole request, as an unknown
key refuses a settings file (SPEC D12). Nothing in a request is a program,
a command line or code, and no value is ever treated as one.

Every operation but `find`, `open`, `new_project` and `close_start_page`
says which project it means: the name in the window's title, and the
process id when the caller knows it (the lock file of SPEC 9.1 F22 is named
after it). The helper touches no other window. `open` and `new_project`
have no window yet: one names a project file and the other a project to
make, and the window each then works on is the one the IDE it started puts
up. `close_start_page` names a process whose IDE shows no project, which is
the only window it touches.
"""
import json
import ntpath
import re
from dataclasses import dataclass

from smcint.ide.errors import BadRequest

FIND = "find"
SAVE = "save"
REBUILD = "rebuild"
IMPORT_XML = "import_xml"
IMPORT_SIZING = "import_sizing"
TREE = "tree"
DELETE_UNITS = "delete_units"
OPEN = "open"
CLOSE = "close"
DELETE_TYPES = "delete_types"
CLOSE_PROJECT = "close_project"
OPEN_LISTED = "open_listed"
CLOSE_START_PAGE = "close_start_page"
NEW_PROJECT = "new_project"
ADD_RACK_UNITS = "add_rack_units"
SET_OPTION_BOARD = "set_option_board"

PROJECT_FILE = ".smc2"
DISCARD = "discard"
REFUSE = "refuse"

# What a copy is called that a command has an IDE started on and closed
# again (smcint/reach/started.py). Only a window showing such a name may be
# closed on what is unsaved in it: that is nobody's work.
COPY = re.compile(r"smcint-build-[0-9a-f]{8}")

# A request is a few names and a path. One that is larger is not a request,
# and an elevated process does not read whatever it is pointed at.
MAX_BYTES = 1 << 20


@dataclass(frozen=True)
class Request:
    operation: str
    arguments: dict


def _text(value):
    if not isinstance(value, str) or not value.strip():
        return "must be text and not empty"
    return None


def _process_id(value):
    if type(value) is not int or value <= 0:
        return "must be a process id, a whole number above zero"
    return None


def _seconds(value):
    if type(value) not in (int, float) or not value > 0:
        return "must be a number of seconds above zero"
    return None


def _local_file(value):
    """A path on a drive of this machine, written out in full.

    The IDE is handed this text and opens it, elevated: a share on some
    other machine is not something to send it to on a request's word, and
    a relative path would be read against whatever folder the IDE is in.
    """
    if not isinstance(value, str):
        return "must be text"
    drive, rest = ntpath.splitdrive(value)
    if len(drive) != 2 or drive[1] != ":" or not rest.startswith("\\") \
            or "/" in value:
        # The system's file dialog takes no path written with `/`: it
        # puts a box of its own over itself and opens nothing (SPEC 9.1
        # F105).
        return ("must be a full path on a local drive written with \\, "
                "such as C:\\x\\y.xml")
    if any(ord(char) < 32 for char in value):
        return "must not hold control characters"
    return None


def _project_file(value):
    """A project file, by a path as `_local_file` wants one."""
    problem = _local_file(value)
    if problem is None and not value.lower().endswith(PROJECT_FILE):
        return "must name a project file, *%s" % PROJECT_FILE
    return problem


def _new_name(value):
    """What a new project is to be called: one line, as the title of the
    window that then shows it has to give it back (smcint/ide/titles.py)."""
    if not isinstance(value, str) or not value or value != value.strip() \
            or any(ord(char) < 32 for char in value):
        return "must be a name: text on one line, with no space at either end"
    return None


def _listed(pattern, what):
    """A check for a word that is typed into one of the start page's
    lists (smcint/ide/desktop.py): only what a controller's model, its
    detail or its version are written with, so that nothing typed there
    can be a key that does anything else."""
    def check(value):
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            return "must be %s" % what
        return None
    return check


_MODEL = _listed(r"[A-Z0-9]{1,16}", "capital letters and digits, as NX1P2")
_DETAIL = _listed(r"[A-Z0-9]{1,16}", "capital letters and digits, as 1040DT")
_VERSION = _listed(r"[0-9]{1,2}\.[0-9]{2}", "a unit version, as 1.40")
# How a unit's model and an option board are written. A plan checks both
# the same way before anything is asked (smcint/sync/settingsfiles.py).
UNIT_MODEL = r"[A-Z0-9]+(-[A-Z0-9]+)*"
MODEL_CHARS = 32


def _is_model(value):
    return isinstance(value, str) and len(value) <= MODEL_CHARS \
        and re.fullmatch(UNIT_MODEL, value) is not None


def _board(value):
    if not _is_model(value):
        return ("must be an option board as a project names it, as "
                "NX1W-MAB22110")
    return None


def _unit_models(value):
    """The models of the units to insert, in the order they go in; one
    may come more than once. Each is written into the toolbox's search
    box, and nothing but what a model is written with is."""
    if not isinstance(value, list) or not value:
        return "must be a list of models and not empty"
    for model in value:
        if not _is_model(model):
            return ("holds %r, which is not a unit's model, as NX-OC4633"
                    % (model,))
    return None


def _slot(value):
    if type(value) is not int or value not in (1, 2):
        return "must be 1 or 2"
    return None


def _unsaved(value):
    """What to answer an IDE that asks whether to save before it closes.

    There is no default: closing an IDE on changes nobody saved loses
    them, and whoever asks for that has to have said so. Saying so is not
    enough for an engineer's project: see `of`.
    """
    if value not in (DISCARD, REFUSE):
        return "must be %r or %r" % (DISCARD, REFUSE)
    return None


def _labels(value):
    """Tree labels, each exactly as the tree shows it.

    One line each: the confirmation lists what it deletes one item to a
    line (smcint/ide/deletion.py), and a label that held a line break
    could be read as two.
    """
    return _names(value, "tree label")


def _type_names(value):
    """Names of data types, each exactly as its editor's row shows it."""
    return _names(value, "data type name")


def _names(value, what):
    if not isinstance(value, list) or not value:
        return "must be a list of %ss and not empty" % what
    for name in value:
        if not isinstance(name, str) or not name \
                or name != name.strip() \
                or any(ord(char) < 32 for char in name):
            return ("holds %r, which is not a %s: text on one "
                    "line, with no space at either end" % (name, what))
    if len(set(value)) != len(value):
        return "names a %s more than once" % what
    return None


@dataclass(frozen=True)
class _Shape:
    """The arguments one operation takes: name to check, for each."""

    required: dict
    optional: dict


_WHICH = {"project": _text}
_NARROWED = {"pid": _process_id}
_BOUNDED = dict(_NARROWED, timeout=_seconds)

SHAPES = {
    FIND: _Shape({}, {}),
    TREE: _Shape(_WHICH, _NARROWED),
    SAVE: _Shape(_WHICH, _BOUNDED),
    REBUILD: _Shape(_WHICH, _BOUNDED),
    IMPORT_XML: _Shape(dict(_WHICH, path=_local_file), _BOUNDED),
    IMPORT_SIZING: _Shape(dict(_WHICH, path=_local_file), _BOUNDED),
    DELETE_UNITS: _Shape(dict(_WHICH, labels=_labels), _BOUNDED),
    OPEN: _Shape({"path": _project_file}, {"timeout": _seconds}),
    CLOSE: _Shape(dict(_WHICH, unsaved=_unsaved), _BOUNDED),
    DELETE_TYPES: _Shape(dict(_WHICH, names=_type_names), _BOUNDED),
    CLOSE_PROJECT: _Shape(_WHICH, _BOUNDED),
    # The window has no project in its title then: it is the process's.
    OPEN_LISTED: _Shape(dict(_WHICH, pid=_process_id), {"timeout": _seconds}),
    CLOSE_START_PAGE: _Shape({"pid": _process_id}, {"timeout": _seconds}),
    # No window yet either: the IDE is started for it.
    NEW_PROJECT: _Shape({"name": _new_name, "model": _MODEL,
                         "detail": _DETAIL, "version": _VERSION},
                        {"timeout": _seconds}),
    ADD_RACK_UNITS: _Shape(dict(_WHICH, models=_unit_models), _BOUNDED),
    SET_OPTION_BOARD: _Shape(dict(_WHICH, slot=_slot, board=_board),
                             _BOUNDED),
}


def parse(data):
    """The request these bytes are, or `BadRequest` saying why not."""
    return of(decode(data))


def decode(data):
    """The JSON object these bytes are, whatever it goes on to say."""
    if len(data) > MAX_BYTES:
        raise BadRequest("the request is larger than %d bytes" % MAX_BYTES)
    try:
        said = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise BadRequest("the request is not JSON in UTF-8: %s" % exc) \
            from exc
    if not isinstance(said, dict):
        raise BadRequest("the request is not a JSON object")
    return said


def of(said):
    """The request this object is, or `BadRequest` saying why not."""
    if not isinstance(said, dict):
        raise BadRequest("the request is not a JSON object")
    only(said, {"operation"}, {"arguments"}, "the request")
    operation = said["operation"]
    if not isinstance(operation, str) or operation not in SHAPES:
        raise BadRequest("unknown operation %r; the helper does: %s"
                         % (operation, ", ".join(SHAPES)))
    arguments = said.get("arguments", {})
    if not isinstance(arguments, dict):
        raise BadRequest("arguments is not a JSON object")
    shape = SHAPES[operation]
    only(arguments, set(shape.required), set(shape.optional),
         "the arguments of %s" % operation)
    for name, value in arguments.items():
        problem = {**shape.required, **shape.optional}[name](value)
        if problem:
            raise BadRequest("%s of %s %s" % (name, operation, problem))
    if arguments.get("unsaved") == DISCARD \
            and not COPY.fullmatch(arguments["project"]):
        raise BadRequest(
            "unsaved of %s may be %r only for a copy an IDE was started "
            "on, named like smcint-build-0a1b2c3d; %r is somebody's project"
            % (operation, DISCARD, arguments["project"]))
    return Request(operation, arguments)


def only(given, required, optional, what):
    """Refuse a key that is missing and a key nobody listed."""
    missing = sorted(required - set(given))
    if missing:
        raise BadRequest("%s lack %s" % (what, ", ".join(missing)))
    unknown = sorted(set(given) - required - optional)
    if unknown:
        raise BadRequest("%s hold %s, which the helper does not know"
                         % (what, ", ".join(unknown)))
