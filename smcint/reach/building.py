"""build, in an IDE that has the project open (SPEC 4.1, 4.3).

That is the IDE an engineer has it open in, or one started on a copy for
the length of the command (smcint/reach/started.py).

The IDE rebuilds and then checks all programs, and the helper reads its
build view after each (SPEC 9.1 F114). A row of the view names a program
and a line of that program's body; what the record gives is the file of
the text tree and the line in that file (SPEC 4.3), for every row whose
program is a unit the text tree holds. The body's line N is the file's
line N after the separator.

The file looked at is the one in the sync folder: that is what whoever
reads the record will open. Where the folder has no such file, the line
is the one in the file an export would write.
"""
from smcint.reach import saved
from smcint.reach.helper import REBUILD
from smcint.project.errors import ProjectError
from smcint.sync import exportonly, folder, ladderboxes
from smcint.sync.lines import INDENT, unix
from smcint.sync.reading import Unreadable
from smcint.sync.content import key, qualified
from smcint.sync.outcome import WARNING, Outcome
from smcint.sync.plan import tree_label
from smcint.sync.snapshot import FOLDERS, Snapshot
from smcint.sync.sttext import lines_before_body

SOURCE = "ide"


def build_through(place, helper, sync_dir, world, within=None):
    """Rebuild in the IDE; the outcome, ok when the build has no error.

    `sync_dir` may be None: a build needs no text, only its report does.
    """
    return rebuilt(helper, Snapshot(saved.fresh(place, helper, world,
                                                within)), sync_dir)


def rebuilt(helper, snapshot, sync_dir):
    """Rebuild in this IDE; the outcome, in the files of the text tree
    that `snapshot`'s project exports to.

    The counts are the Rebuild's, which says whether the build fails, and
    `check` the counts of Check All Programs after it, which lists
    warnings the Rebuild does not (SPEC 9.1 F114). The diagnostics are the
    rows of both, a row the check lists again given once."""
    built = helper.do(REBUILD)
    check = built["check"]
    units = _units(snapshot)
    sections = _sections(snapshot, sync_dir)
    listed = built["rows"] + [row for row in check["rows"]
                              if _said(row) not in map(_said, built["rows"])]
    outcome = Outcome({
        "errors": built["errors"], "warnings": built["warnings"],
        "complete": built["complete"], "seconds": built.get("seconds"),
        "check": {"errors": check["errors"], "warnings": check["warnings"],
                  "complete": check["complete"]},
        "diagnostics": [_diagnostic(row, units, sync_dir, sections)
                        for row in listed]})
    for view, after in ((built, ""), (check, " after Check All Programs")):
        if not view["complete"]:
            outcome.say(WARNING, "the IDE's build view counts %d messages%s "
                        "and listed %d; the others are not in diagnostics"
                        % (view["errors"] + view["warnings"], after,
                           len(view["rows"])))
    if built["errors"]:
        outcome.fail("the build reports %d error(s)" % built["errors"])
    return outcome


def _said(row):
    """What a row says, and of what and where: the same in both views."""
    return row["description"], row["program"], row["location"]


def _units(snapshot):
    """The units of the text tree, by every name a row may call one.

    What the view writes for a unit in a namespace has been seen for none,
    so the plain name, the name with its namespace in front and the label
    of the project tree all lead to the unit.
    """
    found = {}
    for item in snapshot.items:
        if item.kind not in FOLDERS:
            continue
        unit = item.content
        for name in {unit.name, qualified(unit.namespace, unit.name),
                     tree_label(unit.name, unit.namespace)}:
            found.setdefault(key(name), []).append(item)
    return found


def _sections(snapshot, sync_dir):
    """`{key of "<unit> <section>": (path, lines of the file)}` for every
    section of a ladder unit, as a row of the build view names one; the
    file the sync folder holds, or else the one export would write."""
    found = {}
    for unit in snapshot.ladder_units:
        path = ladderboxes.path_of(unit)
        on_disk = folder.read_bytes(sync_dir, path) if sync_dir else None
        try:
            text = on_disk.decode("utf-8", "replace") if on_disk \
                else exportonly.ladder_text(snapshot.project, unit)[0]
        except (ProjectError, Unreadable):
            continue
        for body in unit.bodies:
            found[key("%s %s" % (unit.name, body.name))] = \
                (path, unix(text).split("\n"), body.name)
    return found


def _in_box(row, section):
    """The row's place in a ladder file: in the one inline box of the rung
    the row names, or of its section where it names none (SPEC 9.1 F108,
    F112). The box's text starts on the line after `[ST]`, one step further
    in. A row whose rung or section holds more boxes than one, or none, is
    left as it is: which box the IDE means has not been seen."""
    path, lines, name = section
    if row["line"] is None:
        return None
    scope = _block(lines, range(len(lines)), "SECTION", name)
    if row.get("rung") is not None:
        scope = _block(lines, scope, "RUNG", str(row["rung"]))
    boxes = [number for number in scope if lines[number].strip() == "[ST]"]
    if len(boxes) != 1:
        return None
    indent = len(lines[boxes[0]]) - len(lines[boxes[0]].lstrip(" "))
    column = None if row["column"] is None \
        else row["column"] + indent + len(INDENT)
    return _shaped(path, boxes[0] + 1 + row["line"], dict(row, column=column),
                   row["description"])


def _block(lines, within, word, name):
    """The numbers of the lines, of those `within`, under the title
    `<word> <name>` and before the next title of that word: a section of
    a ladder file, or a rung of a section. A title is the line itself or
    the line and a label after a space (smcint/sync/laddertext.py). No
    lines where there is no such title, or more than one."""
    title = "%s %s" % (word, name)
    starts = [number for number in within
              if lines[number] == title or lines[number].startswith(
                  title + " ")]
    if len(starts) != 1:
        return range(0)
    ends = [number for number in within
            if number > starts[0] and lines[number].startswith(word + " ")]
    return range(starts[0] + 1, ends[0] if ends else within.stop)


def _diagnostic(row, units, sync_dir, sections=None):
    """One row of the build view in the shape of SPEC 4.3.

    A row that names no unit of the text tree, or a name two of them
    answer to, keeps the program's name in its message and the line the
    IDE gave, or its place as the IDE wrote it where that is no line (a
    global variable's name): there is no file to point into, and none is
    guessed. A row
    of a section of a ladder unit points into its file where its rung, or
    its section, holds one inline box (SPEC 9.1 F108, F112).
    """
    items = units.get(key(row["program"] or ""), [])
    section = (sections or {}).get(key(row["program"] or ""))
    placed = section and _in_box(row, section)
    if placed:
        return placed
    if len(items) != 1:
        place = row["location"] if row["line"] is None else None
        named = " ".join(filter(None, [row["program"], place]))
        message = ": ".join(filter(None, [named, row["description"]]))
        return _shaped(None, row["line"], row, message)
    line = None if row["line"] is None \
        else _before_body(items[0], sync_dir) + row["line"]
    return _shaped(items[0].path, line, row, row["description"])


def _shaped(path, line, row, message):
    return {"file": path, "line": line, "column": row["column"],
            "code": None, "message": message, "source": SOURCE}


def _before_body(item, sync_dir):
    on_disk = folder.read_bytes(sync_dir, item.path) if sync_dir else None
    return (on_disk and lines_before_body(on_disk.decode("utf-8", "replace"))
            ) or lines_before_body(item.text)
