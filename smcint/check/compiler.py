"""The vendor compiler, asked about one file (SPEC 9.1 F11, F51).

It is given the name of a file in the folder it is started in, says nothing
and exits 0 when it takes the file, and otherwise prints a line for an
error, `file:line:-1: CODE: error`. A message is a code and a place, with
no words (SPEC 4.3). It stops at the first error of a unit.

The file it names is not to be trusted where one file includes another: an
error in a declaration file is as often reported under the name of the body
file that includes it, with the declaration file's line number (SPEC 9.1
F56). So a message is handed on as the compiler gave it, and the caller,
who laid the files out, says what the line is a line of.
"""
import re
import subprocess
from dataclasses import dataclass

INPUT = "--input-file"
# One file takes a fifth of a second (SPEC 5.3); a compiler still running
# after this long is not going to answer.
PATIENCE = 120.0

_MESSAGE = re.compile(r"^(.*?):(\d+):-?\d+: (\w+): error", re.MULTILINE)
# Windows: no console window for a compiler started from a program that
# has none.
_NO_WINDOW = 0x08000000


class CompilerFailed(Exception):
    """The compiler did not answer the question: it could not be started,
    it ran out of time, or it failed without naming an error. The message
    holds what it printed."""

    timed_out = False


class TimedOut(CompilerFailed):
    timed_out = True


class NotStarted(CompilerFailed):
    """There was no compiler to ask: the program is not there or cannot
    be run."""


@dataclass(frozen=True)
class Message:
    file: str
    line: int
    code: str


def compile_file(compiler, folder, name, timeout=None):
    """The errors the compiler finds in one file; none when it takes it."""
    try:
        done = subprocess.run(
            [compiler, INPUT, name], cwd=folder, capture_output=True,
            timeout=timeout or PATIENCE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            and _NO_WINDOW)
    except subprocess.TimeoutExpired as exc:
        raise TimedOut("the compiler had not answered for %s after %.0f s"
                       % (name, exc.timeout)) from exc
    except OSError as exc:
        raise NotStarted("the compiler %s could not be started: %s"
                             % (compiler, exc)) from exc
    said = (done.stdout + done.stderr).decode("utf-8", "replace").strip()
    messages = [Message(match.group(1), int(match.group(2)), match.group(3))
                for match in _MESSAGE.finditer(said)]
    if done.returncode != 0 and not messages:
        raise CompilerFailed("the compiler exited %d for %s and said: %s"
                             % (done.returncode, name,
                                said or "nothing"))
    return messages if done.returncode != 0 else []
