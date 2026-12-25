"""Ask the helper for one operation, from a command that is not elevated
(SPEC 6.5, D10).

    result = call.ask("save", {"project": "Line", "pid": 4242}, timeout=60)

The command writes its request where the helper looks
(smcint/ide/exchange.py), triggers the task that `smcint setup` registered,
waits for the result file and takes both files away again.

One request is under way at a time, for one user: there is one name for a
request and the task runs one helper. So commands take their turn on a lock
file in the folder, which Windows lets go of when its holder ends, however
it ends.

There are two waits. The first is for the result file to be there at all:
the helper creates it before it does anything else, so that says the task
started and the helper took the request. It lasts as long as a request
stays good (`exchange.MAX_AGE_S`); a helper that comes later refuses it, so
nothing is still to come. The second is for the helper to let go of the
file, which it holds to itself until the result is whole. A file that opens
and is empty was let go by a run that was stopped.

What `Unavailable` can and cannot say. `no_task`: the scheduler has no such
task. `stale_helper`: the helper that answered is not the code this smcint
has, and it did nothing. `no_session`: the task is there and no helper took
the request. That is what happens when the account is not signed in at the
desktop, and it is also what a disabled task looks like, or a helper that
found the folder to be a link, or one that was stopped before it started;
from here these cannot be told apart, and the message says so.

Everything else is a result: a helper that was stopped, or that is still at
work when the wait is over, is given in the shape of a result that failed
(`failed`, `timeout`), since to the command it is the operation that did
not get done.
"""
import contextlib
import json
import msvcrt
import os
import secrets
import time

from smcint.ide import errors, exchange, helper, request, scheduler, \
    taskxml, version

NO_TASK = "no_task"
NO_SESSION = "no_session"
STALE_HELPER = "stale_helper"

LOCK = "caller.lock"
LOOK_EVERY_S = 0.1

# What a helper spends beside the step that a timeout bounds: finding the
# window, opening a menu, waiting for a dialog to come up. A command that
# stopped waiting the moment its timeout ran out would miss the helper's own
# account of what timed out, which comes this much later at most.
MARGIN_S = 30


class Unavailable(Exception):
    """The helper could not be reached. `reason` is one of "no_task",
    "no_session", "stale_helper"; the message says what to do."""

    def __init__(self, reason, message=None):
        Exception.__init__(self, message or reason)
        self.reason = reason


class _Busy(Exception):
    """The helper is somebody else's for longer than this command waits."""


def ask(operation, arguments=None, timeout=None):
    """Run one helper operation through the task; the helper's result dict
    (the keys smcint/ide/helper.py documents).

    `timeout` is given to the operation, where it takes one, as the bound
    on each of its steps, and bounds the wait for the result at that plus
    `MARGIN_S`. Without one the operation keeps its own bounds and the
    wait ends when the scheduler would end the helper.
    """
    arguments = dict(arguments or {})
    shape = request.SHAPES.get(operation)
    if timeout is not None and shape and "timeout" in shape.optional:
        arguments.setdefault("timeout", timeout)
    patience = taskxml.RUNS_AT_MOST_S if timeout is None \
        else timeout + MARGIN_S
    folder = exchange.folder()
    os.makedirs(folder, exist_ok=True)
    started = _now()
    try:
        with _turn(folder, started + patience):
            _cleared(folder, started + patience)
            return _asked(folder, operation, arguments, patience)
    except _Busy as busy:
        return helper.unanswered(operation, errors.TIMED_OUT, str(busy),
                                 _now() - started)


def _now():
    return time.monotonic()


def _sleep(seconds):
    time.sleep(seconds)


def _trigger():
    scheduler.run(taskxml.NAME)


@contextlib.contextmanager
def _turn(folder, deadline):
    """Be the one command of this user that is asking."""
    lock = os.open(os.path.join(folder, LOCK), os.O_RDWR | os.O_CREAT)
    try:
        while True:
            try:
                msvcrt.locking(lock, msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if _now() >= deadline:
                    raise _Busy("another smcint command is using the IDE "
                                "helper and did not finish in time") \
                        from None
                _sleep(LOOK_EVERY_S)
        yield
    finally:
        os.close(lock)


def _cleared(folder, deadline):
    """Take away the results nobody came back for.

    A command that stopped waiting leaves its result behind. With the turn
    taken, every result in the folder is such a one. One that cannot be
    removed is still held by its helper, which is at work on a request
    whose command is gone; the task starts no second helper beside it, so
    it is waited for.
    """
    for name in os.listdir(folder):
        if not name.endswith(exchange.RESULT_SUFFIX):
            continue
        while not _removed(os.path.join(folder, name)):
            if _now() >= deadline:
                raise _Busy("the IDE helper is still at work on an "
                            "earlier request and did not finish in time")
            _sleep(LOOK_EVERY_S)


def _asked(folder, operation, arguments, patience):
    code = version.of()
    ident = secrets.token_hex(16)
    request_path = os.path.join(folder, exchange.REQUEST)
    result_path = os.path.join(folder, exchange.result_name(ident))
    _placed(request_path,
            exchange.written(ident, code, operation, arguments))
    try:
        try:
            _trigger()
        except scheduler.Absent:
            raise Unavailable(
                NO_TASK, "the task %r, which starts the IDE helper, is not "
                "registered. Run `smcint setup` once; it asks for "
                "elevation" % taskxml.NAME) from None
        except scheduler.Refused as exc:
            raise Unavailable(
                NO_SESSION, "the task %r is registered and the scheduler "
                "would not start it: %s" % (taskxml.NAME, exc)) from None
        result = _collected(result_path, operation, patience)
    finally:
        # The request first. With its result gone and the request still
        # there, whatever triggered the task next would carry it out a
        # second time.
        _removed(request_path)
        _removed(result_path)
    if result.get("code") != code:
        raise Unavailable(
            STALE_HELPER, "the installed IDE helper is not the one this "
            "smcint has (it is version %s, this is %s), and it did "
            "nothing. Run `smcint setup` to install it again"
            % (str(result.get("code"))[:12], code[:12]))
    return result


def _placed(path, data):
    """Put the request there whole or not at all: the helper may be
    started, by anything, while it is being written."""
    with open(path + ".new", "wb") as out:
        out.write(data)
    os.replace(path + ".new", path)


def _removed(path):
    """Take a file away; False while somebody holds it."""
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except PermissionError:
        return False
    return True


def _collected(path, operation, patience):
    started = _now()
    while not os.path.lexists(path):
        if _now() - started >= exchange.MAX_AGE_S:
            raise Unavailable(
                NO_SESSION, "the task %r was triggered and no helper took "
                "the request within %d s. It starts only on the desktop "
                "of the account that ran `smcint setup`, while that "
                "account is signed in there. A disabled task looks the "
                "same from here, and so does a helper that will not work "
                "in %s because a link leads there. `smcint setup` "
                "registers the task afresh"
                % (taskxml.NAME, exchange.MAX_AGE_S,
                   os.path.dirname(path)))
        _sleep(LOOK_EVERY_S)
    while True:
        try:
            with open(path, "rb") as opened:
                data = opened.read()
        except PermissionError:
            if _now() - started >= patience:
                return helper.unanswered(
                    operation, errors.TIMED_OUT,
                    "the IDE helper did not finish %s within %d s and is "
                    "still at work; the next command waits for it"
                    % (operation, patience), _now() - started)
            _sleep(LOOK_EVERY_S)
            continue
        try:
            return dict(json.loads(data))
        except (ValueError, TypeError):
            return helper.unanswered(
                operation, errors.FAILED,
                "the IDE helper's run on %s ended without a result: it "
                "was stopped, or failed where it could not say so"
                % operation, _now() - started)
