"""Where in a file of the text tree a thing the compiler names is (SPEC 4.3).

The compiler speaks of lines of the files it was given, and those were
generated. What a diagnostic gives is the file somebody will open and the
line in it: a line of Structured Text is found by counting from where its
piece starts (smcint/check/text.py), and a variable or a type by looking
for the line that declares it.
"""
import re

from smcint.sync import lines
from smcint.sync.exportonly import RUNGS
from smcint.sync.sttext import SEPARATOR

# What ends the declaration of a unit file: a `.st` file's separator, or
# the line a ladder unit's rungs start under.
_DECLARATION_ENDS = (SEPARATOR, RUNGS)


def piece_line(piece, number):
    """The file's line for the piece's line of this number, counted from
    one. A number past the piece's end, which is where the compiler puts
    something left open, is its last line."""
    return min(piece.line + number - 1, piece.last)


def variable_line(text, name):
    """The line of a unit file that declares this variable, or None."""
    rows = lines.unix(text).split("\n")
    end = next((number for number, row in enumerate(rows)
                if row.rstrip() in _DECLARATION_ENDS), 0)
    return _declaring(rows[:end], name)


def type_line(text, name, member=None):
    """The line of `Data Types.st` that opens this type, or the line of
    one of its members; None when the text has no such type."""
    rows = lines.unix(text).split("\n")
    opening = re.compile(r"\s*TYPE\s+%s\s*:" % re.escape(name),
                         re.IGNORECASE)
    start = next((at for at, row in enumerate(rows) if opening.match(row)),
                 None)
    if start is None:
        return None
    if member is None:
        return start + 1
    end = next((at for at, row in enumerate(rows[start:], start)
                if row.strip().upper() == "END_TYPE"), len(rows))
    found = _declaring(rows[start + 1:end], member)
    return start + 1 if found is None else start + 1 + found


_HEADER = re.compile(r"\s*(PROGRAM|FUNCTION_BLOCK|FUNCTION)\s", re.IGNORECASE)


def header_line(text):
    """The line of a unit file that names the unit, or None."""
    rows = lines.unix(text).split("\n")
    return next((number for number, row in enumerate(rows, start=1)
                 if _HEADER.match(row)), None)


def _declaring(rows, name):
    declares = re.compile(r"\s*%s(\s+AT\s|\s*:|\s*,|\s*$)" % re.escape(name),
                          re.IGNORECASE)
    return next((number for number, row in enumerate(rows, start=1)
                 if declares.match(row)), None)
