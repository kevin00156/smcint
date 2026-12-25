"""What the helper refuses, and how its caller is to tell the cases apart.

`failure` goes into the result as it is, so that the command that started
the helper can choose an exit code (SPEC 4.2) without reading the message.
"""

FAILED = "failed"
BAD_REQUEST = "request"
NOT_ELEVATED = "not_elevated"
NO_WINDOW = "no_window"
TIMED_OUT = "timeout"
DIALOG = "dialog"


class IdeError(Exception):
    """The helper could not do what it was asked; the message says what
    it saw."""

    failure = FAILED


class Disabled(IdeError):
    """The menu item is there and the IDE does not take it yet: it is
    greyed, or it does not offer the pattern a press goes through."""


class BadRequest(IdeError):
    """The request is not one of the things the helper does (SPEC D17)."""

    failure = BAD_REQUEST


class NotElevated(IdeError):
    failure = NOT_ELEVATED


class NoWindow(IdeError):
    """No IDE has the project the request names, or more than one has."""

    failure = NO_WINDOW


class TimedOut(IdeError):
    failure = TIMED_OUT


class UnexpectedDialog(IdeError):
    """The IDE shows a window the operation was not told to answer.

    It is left as it is for a person to look at (SPEC 6.5), and `shown` is
    its title, text and buttons for the result.
    """

    failure = DIALOG

    def __init__(self, shown, when):
        IdeError.__init__(
            self, "%s, the IDE shows a window that was not expected, "
            "titled %r, saying %r" % (when, shown["title"], shown["text"]))
        self.shown = shown
