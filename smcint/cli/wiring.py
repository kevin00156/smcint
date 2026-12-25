"""The surroundings a command has when nobody hands it others
(smcint/reach/surroundings.py): the IDE's own store, and the real helper.

`SMCINT_STORE` names another folder for the store. It exists for the
tests: a command they run as a process of its own must not list the store
of whoever runs them, and an environment variable is what reaches such a
process.
"""
import os

from smcint.reach.errors import NoIde
from smcint.reach.surroundings import Surroundings
from smcint.store import entries

STORE_VARIABLE = "SMCINT_STORE"


def real():
    return Surroundings(
        ask=ask, store=os.environ.get(STORE_VARIABLE) or entries.DEFAULT)


def ask(operation, arguments=None, timeout=None):
    """Ask the helper, and turn "it cannot be started" into the refusal
    every command knows how to end on."""
    # Imported here and not above: only a command on a project an IDE has
    # open comes this way, and every other must run on a machine where
    # the helper's side of smcint has nothing to load.
    from smcint.ide import call
    try:
        return call.ask(operation, arguments, timeout)
    except call.Unavailable as exc:
        raise NoIde(str(exc)) from exc
