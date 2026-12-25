"""The IDE that has the project open, asked one operation at a time
(SPEC 6.5).

`ask` is the way to the elevated helper: it takes an operation's name, its
arguments and a bound in seconds, and gives the helper's result as
smcint/ide/helper.py describes it. Each operation is a run of the helper,
which touches one window and exits.

Every operation but `find` says which window it means, by the project's
name as the title has it and by the IDE's process id: two store projects
can share a name, and the process is what the lock file gave (SPEC 6.5).
"""
from smcint.reach.errors import HelperFailed

FIND = "find"
SAVE = "save"
REBUILD = "rebuild"
IMPORT_XML = "import_xml"
IMPORT_SIZING = "import_sizing"
DELETE_UNITS = "delete_units"
DELETE_TYPES = "delete_types"
OPEN = "open"
CLOSE = "close"
CLOSE_PROJECT = "close_project"
OPEN_LISTED = "open_listed"
CLOSE_START_PAGE = "close_start_page"
NEW_PROJECT = "new_project"
ADD_RACK_UNITS = "add_rack_units"
SET_OPTION_BOARD = "set_option_board"


class Helper:
    """One IDE, for the length of a command.

    `ide` and `notes` are for the record (SPEC 4.3): which window was
    worked on, as the helper last described it, and every window the
    helper answered on the way, with what it said of its own accord.
    """

    def __init__(self, ask, ide, timeout=None):
        self._ask = ask
        self._which = {"project": ide.project, "pid": ide.pid}
        self._timeout = timeout
        self.ide = dict(self._which)
        self.notes = []

    def do(self, operation, **arguments):
        """Have the helper do this to the IDE; the data of its result."""
        asked = dict(arguments, **self._which)
        if self._timeout is not None:
            asked["timeout"] = self._timeout
        result = self._ask(operation, asked, self._timeout)
        self.ide = result.get("ide") or self.ide
        self.notes.extend(_notes(operation, result))
        return _data(operation, result)

    def on_start_page(self):
        """Does this IDE show its start page, and so no project?"""
        return on_start_page(self._ask, self._which["pid"], self._timeout)

    def close_start_page(self):
        """Have the helper close this IDE while it shows no project: its
        window is then named by its process alone."""
        result = close_start_page(self._ask, self._which["pid"],
                                  self._timeout)
        self.notes.extend(_notes(CLOSE_START_PAGE, result))
        return _data(CLOSE_START_PAGE, result)


def windows(ask, timeout=None):
    """Every IDE window on the desktop, and the project each shows."""
    return _data(FIND, ask(FIND, {}, timeout)).get("windows", [])


def on_start_page(ask, pid, timeout=None):
    """Does the IDE of this process show its start page?"""
    return any(window["pid"] == pid and window["start_page"]
               for window in windows(ask, timeout))


def close_start_page(ask, pid, timeout=None):
    """Have the helper close the IDE of this process, which shows no
    project; the helper's result, whatever it is."""
    asked = {"pid": pid} if timeout is None \
        else {"pid": pid, "timeout": timeout}
    return ask(CLOSE_START_PAGE, asked, timeout)


def created(ask, name, model, detail, version, timeout=None):
    """Have the helper start an IDE and make a project in it; the process
    that IDE is. The project is then in the IDE and not yet saved."""
    asked = {"name": name, "model": model, "detail": detail,
             "version": version}
    if timeout is not None:
        asked["timeout"] = timeout
    return _data(NEW_PROJECT, ask(NEW_PROJECT, asked, timeout))["pid"]


def started(ask, path, timeout=None):
    """Have the helper start an IDE on a project file; the process it is
    and the name it has the project under."""
    asked = {"path": path} if timeout is None \
        else {"path": path, "timeout": timeout}
    return _data(OPEN, ask(OPEN, asked, timeout))


def _data(operation, result):
    if not result.get("ok"):
        raise HelperFailed(operation, result)
    return result.get("data") or {}


def _notes(operation, result):
    """What the helper had to do: the windows it answered, then what it
    remarked. A window it only watched pass is not something it did."""
    answered = [window for window in result.get("windows") or ()
                if window.get("answer") is not None]
    return [_note(operation, **{key: window.get(key) for key in
                                ("meaning", "title", "text", "answer")})
            for window in answered] \
        + [_note(operation, text=remark)
           for remark in result.get("notes") or ()]


def _note(operation, meaning=None, title=None, text=None, answer=None):
    return {"operation": operation, "meaning": meaning, "title": title,
            "text": text, "answer": answer}
