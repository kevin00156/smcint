"""When a build is over, and what its view says (SPEC 6.5).

The view keeps showing the previous result until the new one lands, and a
small build is over before anything else shows that it ran. So the only
sign is the view itself, read until it has stopped changing; and because
reading it is work for the IDE, how busy the IDE is says nothing.

A reading is what the desktop found in the view, as plain data:

    {"counts": (("1", "錯誤"), ("0", "警告")),
     "rows": (("1", "<description>", "<program>", "line 5, column 15"),)}

`counts` are the texts of the view's two toggle buttons, errors first, and
`rows` the text cells of each row of its grid. The labels and the column
titles are in the display language and are not read; the positions are.

A row's place is `line 5, column 15` in the body of a unit written in
Structured Text, and so in an inline box of a ladder section of one rung;
in a section of more rungs the IDE puts the rung's number in front,
`階梯圖:行 1, ST:line 3, column 17`, and the line and column are the
box's (SPEC 9.1 F112). The words around the rung's number are the display
language's, and only the number is read.
"""
import re

from smcint.ide.errors import IdeError

MINIMUM_S = 20
READINGS = 3

_PLACE = re.compile(r"(?:\D*(\d+),[^,]*?)?"
                    r"line\s+(-?\d+),\s*column\s+(-?\d+)$")
_ROW_CELLS = 4


class Settled:
    """The rule of SPEC 6.5, fed one reading at a time.

    A reading counts when no progress window is up and the minimum time has
    passed; the build is over when that many in a row were the same as the
    one before. A view that could not be read is a reading like no other,
    so it never counts.
    """

    def __init__(self, started, minimum=MINIMUM_S, readings=READINGS):
        self._started = started
        self._minimum = minimum
        self._wanted = readings
        self._last = None
        self._same = 0

    def take(self, now, progress, reading):
        """One reading. Is the build over?"""
        busy = progress or now - self._started < self._minimum
        unchanged = reading is not None and reading == self._last
        self._same = self._same + 1 if unchanged and not busy else 0
        self._last = reading
        return self._same >= self._wanted


def parse(reading):
    """A reading as the result carries it.

    `complete` is false when the view holds fewer rows than it counts: its
    grid only makes the rows it has room to show.
    """
    errors, warnings = (_count(reading, index) for index in (0, 1))
    rows = [_row(cells) for cells in reading["rows"]]
    return {"errors": errors, "warnings": warnings, "rows": rows,
            "complete": len(rows) == errors + warnings}


def _count(reading, index):
    counts = reading["counts"]
    if len(counts) != 2 or not counts[index] \
            or not counts[index][0].isdigit():
        raise IdeError("the build view's counts are not two numbers: %r"
                       % (counts,))
    return int(counts[index][0])


def _row(cells):
    """One message: what it says, in which program, where: the line and
    column, and the rung where the IDE names one."""
    if len(cells) != _ROW_CELLS:
        raise IdeError("a row of the build view does not have %d cells: %r"
                       % (_ROW_CELLS, cells))
    _number, description, program, location = cells
    place = _PLACE.match(location)
    rung, line, column = map(_integer, place.groups() if place
                              else (None,) * 3)
    return {"description": description, "program": program,
            "location": location, "line": line, "column": column,
            "rung": rung}


def _integer(text):
    return None if text is None else int(text)
