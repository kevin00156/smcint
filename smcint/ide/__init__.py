"""The IDE helper: what drives a running Sysmac Studio (SPEC 6.5, D10).

It runs elevated, in the interactive session, for one request:

    python -m smcint.ide REQUEST.json RESULT.json

smcint/ide/helper.py is that run. A scheduled task cannot be given file
names, so the run a task starts finds its one request in a folder both
sides know (smcint/ide/task.py, smcint/ide/exchange.py).

The operations are in smcint/ide/operations.py and reach the IDE only
through the desktop they are handed (smcint/ide/desktop.py), which is where
UI Automation (smcint/ide/uia.py), window messages (smcint/ide/win32.py)
and the project tree (smcint/ide/treeview.py) are called.

Two modules are the other side of that, and run in a command that is not
elevated: smcint/ide/call.py asks the helper for an operation through the
task, and smcint/ide/install.py is `smcint setup`, which puts a copy of this
package where the task runs it from. They live here because that copy has to
be whole by itself: nothing in this package imports the rest of smcint, and
the rest imports only those two. Nothing else in smcint touches the IDE
(SPEC 5.2).
"""
