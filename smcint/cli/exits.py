"""What a command's outcome is worth as an exit code (SPEC 4.2).

The numbers mean what they mean in cdsint (SPEC D12). 3 and 4 are for the
commands that go through an IDE: it took too long, or there is none the
command can use.
"""
from smcint.reach import errors

EXIT_OK = 0
EXIT_FAILED = 1     # the command failed, or needs a flag it was not given
EXIT_USAGE = 2      # the command line is wrong, or the settings file is
EXIT_TIMEOUT = 3
EXIT_NO_IDE = 4

_FAILURES = {errors.TIMED_OUT: EXIT_TIMEOUT, errors.NO_IDE: EXIT_NO_IDE}


def of_failure(failure):
    """The code for a run that is not ok, by the kind of thing that went
    wrong (smcint/reach/errors.py)."""
    return _FAILURES.get(failure, EXIT_FAILED)


class Stop(Exception):
    """Something ended a command before it could produce a result.

    Carries the exit code because the reason and the code are one decision,
    and the question when the reason is a missing answer (`needs_input`).
    """

    def __init__(self, error, code=EXIT_FAILED, needs_input=None):
        Exception.__init__(self, error)
        self.error = error
        self.code = code
        self.needs_input = needs_input
