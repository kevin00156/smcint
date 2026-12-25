"""What stops a command on its way to a project, and how the cases differ.

`failure` is one of three words, and the command line turns it into an exit
code (SPEC 4.2) without reading the message: the command failed, it ran out
of time, or there is no IDE it can use.
"""

FAILED = "failed"
TIMED_OUT = "timeout"
NO_IDE = "no_ide"

# What each word of the helper's (smcint/ide/errors.py) means here. Any
# other is the helper having tried and failed.
_HELPER_SAYS = {"timeout": TIMED_OUT, "no_window": NO_IDE,
                "not_elevated": NO_IDE}


class ReachError(Exception):
    """The command cannot go on, and the message says what it met.

    `data` is what the record's `data` still has to carry, when anything.
    """

    failure = FAILED
    data = None


class Refused(ReachError):
    """The project is not where, or not as, the command line has it."""


class NoIde(ReachError):
    """The project is open in an IDE and that IDE cannot be reached."""

    failure = NO_IDE


class TimedOut(ReachError):
    failure = TIMED_OUT


class HelperFailed(ReachError):
    """The helper answered, and its answer is that it could not.

    `done` is the data of its result: an operation that fails halfway has
    still done the first half (smcint/ide/operations.py), and whoever
    asked has to report that. `dialog` is the window it stopped at, which
    it leaves up for a person to look at (SPEC 6.5).
    """

    def __init__(self, operation, result):
        ReachError.__init__(self, "%s in the IDE failed: %s" % (
            operation, result.get("error") or "the helper gave no reason"))
        self.operation = operation
        self.failure = _HELPER_SAYS.get(result.get("failure"), FAILED)
        self.dialog = result.get("dialog")
        self.done = result.get("data") or {}

    @property
    def data(self):
        return {"dialog": self.dialog} if self.dialog else None
