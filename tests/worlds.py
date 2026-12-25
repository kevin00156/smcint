"""Surroundings for a command under test (smcint/reach/surroundings.py).

A store in a temporary folder, a clock that moves only when the command
sleeps, and for an IDE whatever the test hands in: by default none, and a
command that asks for one fails the test.
"""
from smcint.reach.surroundings import Surroundings
from tests.stores import running

STAMP = "20260102-030405"


def no_ide(operation, arguments=None, timeout=None):
    raise AssertionError("the command asked an IDE to %s, and the test "
                         "gave it none" % operation)


class Clock:
    def __init__(self):
        self.now = 0.0
        self.slept = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def world(store, ask=no_ide, ides=(), held=(), clock=None, installs=()):
    """`ides` are the process ids that are running IDEs; `held` the files
    some program holds against writing; `installs` the Sysmac Studio
    installs of the machine, none unless the test names some."""
    clock = clock or Clock()
    return Surroundings(
        ask=ask, store=str(store), is_ide=running(*ides),
        installs=lambda: list(installs),
        held=lambda path: str(path) in set(map(str, held)),
        sleep=clock.sleep, clock=clock.clock, timestamp=lambda: STAMP)
