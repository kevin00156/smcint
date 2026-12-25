"""How a command and the helper a task starts find each other (SPEC 6.5).

A scheduled task has one fixed command line, so nobody can tell the helper
where its request is. Both sides know one folder of the user's and one name
in it:

    %LOCALAPPDATA%\\smcint\\helper\\request.json

    {"id": "0f3c...32 hex digits", "code": "9a41...the caller's helper",
     "request": {"operation": "save", "arguments": {"project": "Line"}}}

and the helper answers in `<id>.result.json`, which it creates new
(smcint/ide/resultfile.py). `request` is the request of
smcint/ide/request.py and is held to its rules; the rest is here.

One name, and not a folder of waiting requests: the helper never looks for
work, it reads the one file or does nothing. The id is what ties an answer
to its question, and a request whose answer is already there is spent.

`code` is the caller's own smcint/ide/version.py. A helper that is another
version does not act for it: the caller would be driving an IDE with code it
has not read.
"""
import json
import os
import re

from smcint.ide import request
from smcint.ide.errors import BadRequest

REQUEST = "request.json"
RESULT_SUFFIX = ".result.json"

# How old a request may be when the helper reads it, by the file's own time.
# A command that was killed leaves its request behind, and whatever triggers
# the task next, a minute or a week later, must not carry out that deletion.
# The task starts in under a second (SPEC 9.1 F19); this allows a machine
# that is busy, and it is also how long a command waits for the helper to
# start (smcint/ide/call.py), so a request nobody is waiting for any more is
# one the helper no longer takes.
MAX_AGE_S = 30

_ID = re.compile(r"[0-9a-f]{32}\Z")
_CODE = re.compile(r"[0-9a-f]{64}\Z")


def folder(environ=os.environ):
    """Where this user's requests and results go."""
    return os.path.join(environ["LOCALAPPDATA"], "smcint", "helper")


def is_id(value):
    """Is this an id a result file may be named after?

    The helper puts it into a file name, elevated: thirty-two hex digits
    hold no separator, no dot and no colon, and nothing else is taken.
    """
    return isinstance(value, str) and bool(_ID.match(value))


def result_name(ident):
    return ident + RESULT_SUFFIX


def written(ident, code, operation, arguments):
    """The bytes of the request file, for the command that asks."""
    return json.dumps({"id": ident, "code": code,
                       "request": {"operation": operation,
                                   "arguments": arguments}}).encode("utf-8")


def asked(said, age_s, code):
    """The request to act on, or `BadRequest` saying why this file is not
    one: `said` is the file as a JSON object, `age_s` how long ago it was
    written, `code` the helper's own version."""
    if abs(age_s) > MAX_AGE_S:
        # A time in the future is no better than one in the past: it says
        # as little about when somebody last wanted this.
        raise BadRequest(
            "the request was written %d s ago and only one of the last "
            "%d s is acted on: the command that wrote it has given up "
            "waiting" % (age_s, MAX_AGE_S))
    request.only(said, {"id", "code", "request"}, set(), "the request file")
    if not isinstance(said["code"], str) or not _CODE.match(said["code"]):
        raise BadRequest("code of the request file is not a helper version")
    if said["code"] != code:
        raise BadRequest(
            "the installed helper is not the one this smcint has: it is "
            "version %s and the request is from %s. Run `smcint setup` to "
            "install the helper again" % (code[:12], said["code"][:12]))
    return request.of(said["request"])
