"""Put the repo root on sys.path so `import smcint` works under pytest, and
keep every test away from the IDE and the store of whoever runs it."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

NO_STORE = os.path.join(ROOT, "tests", "no-such-store")


def _no_ide(operation, arguments=None, timeout=None):
    raise AssertionError("a test asked the real IDE helper to %s"
                         % operation)


@pytest.fixture(autouse=True)
def nothing_real_within_reach(monkeypatch):
    """A command under test finds an empty store and no way to the helper.

    The store is set through the environment because some tests run a
    command as a process of its own. A test that needs a store or an IDE
    hands the command surroundings of its own (tests/worlds.py).
    """
    monkeypatch.setenv("SMCINT_STORE", NO_STORE)
    monkeypatch.setattr("smcint.cli.wiring.ask", _no_ide)
