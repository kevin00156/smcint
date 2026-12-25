"""One run of the helper: one request in, one result out (SPEC 6.5).

    python -m smcint.ide REQUEST.json RESULT.json

The result file is created first, empty, and the run ends by filling it:
whatever happens in between, a refusal, a dialog nobody expected, a call
to Windows that failed, lands in that file. The run keeps the file to
itself until then, so a caller that can open it and finds JSON has the
whole result; one that finds it empty has a run that was killed.

    {"ok": false, "operation": "rebuild", "failure": "dialog",
     "error": "...", "dialog": {"title": ..., "text": ..., "buttons": [...]},
     "ide": {"pid": ..., "title": ..., "project": ...},
     "windows": [...every window met, and what was answered...],
     "notes": [...], "data": {...}, "elapsed_s": 12.3, "code": "9a41..."}

`failure` is null when ok, and otherwise one of the words of
smcint/ide/errors.py; the exit code is the one SPEC 4.2 gives that case.
`code` is which helper answered (smcint/ide/version.py).

A task starts the helper with no file names at all; that run is
smcint/ide/task.py, and it answers through `respond` as this one does.
"""
import sys
import time
import traceback

from smcint.ide import errors, operations, request, version
from smcint.ide.resultfile import ResultFile, Unwritable

EXIT_OK, EXIT_FAILED, EXIT_USAGE, EXIT_TIMEOUT, EXIT_NO_IDE = 0, 1, 2, 3, 4

EXITS = {None: EXIT_OK, errors.FAILED: EXIT_FAILED,
         errors.DIALOG: EXIT_FAILED, errors.BAD_REQUEST: EXIT_USAGE,
         errors.TIMED_OUT: EXIT_TIMEOUT, errors.NOT_ELEVATED: EXIT_NO_IDE,
         errors.NO_WINDOW: EXIT_NO_IDE}

USAGE = "usage: python -m smcint.ide REQUEST.json RESULT.json"


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 2:
        print(USAGE, file=sys.stderr)
        return EXIT_USAGE
    request_path, result_path = arguments
    try:
        out = ResultFile(result_path)
    except Unwritable as exc:
        print(exc, file=sys.stderr)
        return EXIT_USAGE
    return respond(out, lambda: request.parse(_read(request_path)))


def respond(out, read):
    """Answer the request that `read` gives into a result file that is
    this run's already; the exit code."""
    result = answer(read, _desktop)
    out.write(result)
    return EXITS[result["failure"]]


def _desktop():
    # Imported here and nowhere above: the modules behind it load Windows
    # DLLs as they are imported, and reading a request must not need them.
    from smcint.ide.desktop import Desktop
    return Desktop()


def answer(read, open_desktop):
    """Do what the request asks; the result, whatever happened.

    `read` gives the request or raises saying why there is none, so that
    a request that cannot be read is answered like any other refusal.
    """
    record = operations.Record()
    started = time.monotonic()
    result = {"ok": False, "operation": None, "failure": None,
              "error": None, "dialog": None}
    desk = None
    try:
        asked = read()
        result["operation"] = asked.operation
        desk = open_desktop()
        if not desk.elevated():
            raise errors.NotElevated(
                "the helper is not elevated, and the IDE's windows give "
                "nothing to a process that is not")
        operations.OPERATIONS[asked.operation](desk, asked.arguments, record)
        result["ok"] = True
    except errors.IdeError as exc:
        result.update(failure=exc.failure, error=str(exc),
                      dialog=getattr(exc, "shown", None))
    except Exception as exc:
        # Not a case anybody foresaw. It still has to reach the caller,
        # who has no other way to learn why the run ended.
        result.update(failure=errors.FAILED,
                      error="%s: %s" % (type(exc).__name__, exc),
                      trace=traceback.format_exc())
    if desk is not None:
        operations.put_back(desk, record, result["ok"])
    operations.foreground_note(record)
    return _whole(result, record, time.monotonic() - started)


def unanswered(operation, failure, error, elapsed_s=0.0):
    """The result of a run that gave none, in the shape of one that did.

    For the command that waited (smcint/ide/call.py): a helper that was
    killed, or is still at work when the wait ends, is one more way for an
    operation to fail, and its caller reads one shape.
    """
    return _whole({"ok": False, "operation": operation, "failure": failure,
                   "error": error, "dialog": None}, operations.Record(),
                  elapsed_s)


def _whole(result, record, elapsed_s):
    return dict(result, ide=record.ide, windows=record.windows,
                notes=record.notes, data=record.data,
                elapsed_s=round(elapsed_s, 2), code=version.of())


def _read(path):
    """The request's bytes, and no more of the file than a request is."""
    if not path.lower().endswith(".json"):
        raise errors.BadRequest("the request file must be named *.json: %s"
                                % path)
    try:
        with open(path, "rb") as handle:
            return handle.read(request.MAX_BYTES + 1)
    except OSError as exc:
        raise errors.BadRequest("the request file cannot be read: %s"
                                % exc) from exc
