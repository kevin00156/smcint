"""What the sync commands refuse."""


class SyncError(Exception):
    """The command cannot do what it was asked, and the message says why."""


class TextError(SyncError):
    """A file of the text tree does not parse (SPEC 6.1).

    Carries the line so that the caller can name the file and the place; the
    path is the caller's to add, because the parser is handed text and not a
    file.
    """

    def __init__(self, line, problem):
        SyncError.__init__(self, "line %d: %s" % (line, problem))
        self.line = line
        self.problem = problem
