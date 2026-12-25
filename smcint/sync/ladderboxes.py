"""ladderboxes: what a ladder unit's file asks of the project: the text
of its inline Structured Text boxes and its variables (SPEC 4.4, 6.1,
D24).

A ladder unit's file is written for reading (smcint/sync/exportonly.py)
and is no form a rung can be parsed back from. Two things in it can be.
Its declaration, the lines above `// === RUNGS ===`, is a `.st` file's
declaration, and is read as one is: by what it declares, whatever the
layout. And the text of an inline box, which the rungs show as the lines
under `[ST]`, each one indented one step further than that title, and
nothing else.

So nothing here parses a rung. The rungs of the file are set against the
rungs the project gives, line by line; where those have a box, the file's
lines at the box's indentation are taken as its text. Then the project's
rungs, with those texts put in, are written out again, and that has to be
the rungs of the file as they are, every line. Anything else that
differs, a rung, a section, a contact, is a file the project cannot be
made to match, and is refused at the first line that differs.

A box whose text the file leaves as it is keeps the text the project
holds, line ends and all (SPEC D4); the file holds none of either. A box
that is changed gets the line ends its text had, and the ones it closed
with.

A unit is read only where its file is there and differs from what export
would write. A file that is gone says nothing of its unit (SPEC D3).
"""
import json
from dataclasses import dataclass, replace

from smcint.project import inlinetext, ladder, variables
from smcint.project.errors import CodecError, ProjectError
from smcint.sync import content, exportonly, folder, reading, sttext, writing
from smcint.sync.errors import TextError
from smcint.sync.lines import unix
from smcint.sync.snapshot import FOLDERS

_MARK = "\x00"
# The part of a ladder unit that differs: the text of its inline boxes.
INLINE_BOXES = "inline_boxes"
_DIFFERS = ("the file differs from the project's rungs outside the text of "
            "an inline box, and smcint writes nothing of a ladder unit's "
            "rungs but that text")
# Every header export has written to a ladder file starts so.
_HEADER = "// Written by smcint export"


def path_of(unit):
    return "%s/%s%s" % (FOLDERS[unit.kind], unit.name,
                        exportonly.LADDER_EXTENSION)


def read(project, sync_dir, unit):
    """What the unit's file asks of the project (`Changes`). A file that
    is gone asks nothing (SPEC D3). The file wins, as a `.st` file does:
    one nobody edited since the last export here, under a project changed
    since, gives its boxes and variables back all the same. Only where it
    no longer reads back, the rungs having changed under it in the IDE, is
    such a file taken as stale and passed over rather than refused (SPEC
    D24)."""
    path = path_of(unit)
    data = folder.read_bytes(sync_dir, path)
    if data is None:
        return NOTHING
    try:
        return changes(project, unit, data.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise TextError(1, "the file is not UTF-8: %s" % exc) from exc
    except TextError:
        if folder.read_cache(sync_dir).get(path) == folder.digest(data):
            return NOTHING
        raise


def given_on_disk(project, sync_dir, unit):
    """`given` of the unit's file as it lies, None when it is gone. A file
    that is stale, which `read` passes over, is refused all the same, and
    says so: its boxes are no longer the unit's, and where the project's
    are is in no file."""
    data = folder.read_bytes(sync_dir, path_of(unit))
    if data is None:
        return None
    try:
        return given(project, unit, data.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise TextError(1, "the file is not UTF-8: %s" % exc) from exc
    except TextError as exc:
        if folder.read_cache(sync_dir).get(path_of(unit)) \
                != folder.digest(data):
            raise
        raise TextError(exc.line, "%s; the file is as the last export here "
                        "left it, and the project's rungs have changed "
                        "since: export again" % exc.problem) from exc


@dataclass(frozen=True)
class Changes:
    """What a ladder unit's file asks of the project: `boxes` is
    `{body entity: payload}` for the bodies whose boxes it gives other
    text, and `table` the unit's variable table entity and its payload
    when it declares other variables, else None."""

    boxes: dict
    table: tuple | None = None

    def __bool__(self):
        return bool(self.boxes) or self.table is not None

    @property
    def parts(self):
        return ([content.DECLARATION] if self.table else []) \
            + ([INLINE_BOXES] if self.boxes else [])


NOTHING = Changes({})


def changes(project, unit, text):
    """What the file asks of the project (`Changes`), nothing when it is
    what export writes. Its declaration is read as a `.st` file's is, by
    what it declares; its rungs, line by line. Raises `TextError` at the
    first line the project cannot be made to match."""
    text = _unheaded(text)
    current, problems = exportonly.ladder_text(project, unit)
    if text == _unheaded(current):
        return NOTHING
    declared, rungs, before = _halves(text)
    table = _table(project, unit, declared)
    if rungs == _halves(_unheaded(current))[1]:
        return Changes({}, table)
    boxes, texts = _read_back(project, unit, rungs, before, problems)[:2]
    try:
        return Changes(boxes.payloads(texts), table)
    except CodecError as exc:
        raise TextError(1, str(exc)) from exc


@dataclass(frozen=True)
class Box:
    """An inline box as its unit's file shows it: the file's line its
    text starts on, and its lines, without the indentation the file gives
    them. The box's line N is the file's line `line + N - 1`."""

    line: int
    lines: tuple


@dataclass(frozen=True)
class Given:
    """A ladder unit as its file gives it, which is what an import would
    make of it: `unit` is what its declaration says, with no body;
    `boxes` its inline boxes (`Box`), in the order the file shows them;
    `rungs` the file's line the rungs start under. `unread` says why the
    project's rungs, and so the boxes, could not be read, None when they
    were."""

    unit: content.Unit
    boxes: tuple
    rungs: int
    unread: str | None = None


def given(project, unit, text):
    """The unit as its file gives it (`Given`). Raises `TextError` where
    the file does not read back, as `changes` does. A file whose rungs
    are what export writes is never wrong: where its boxes cannot be read
    from it, that is the project's rungs, and it gives none."""
    text = _unheaded(text)
    declared, rungs, before = _halves(text)
    said = _said(project, unit, declared)
    current, problems = exportonly.ladder_text(project, unit)
    try:
        boxes, _texts, taken = _read_back(project, unit, rungs, before,
                                          problems)
    except TextError as exc:
        if rungs != _halves(_unheaded(current))[1]:
            raise
        return Given(said, (), before + 1, exc.problem)
    return Given(said, tuple(taken[number]
                             for number in range(len(boxes.places))),
                 before + 1)


def _read_back(project, unit, rungs, before, problems):
    """The unit's boxes, the text the file gives each, and where the file
    has them (`{box number: Box}`), from rungs that must read back as the
    project's with those texts put in."""
    if problems:
        raise TextError(1, "the project's rungs of this unit do not all "
                        "show in its file (%s), so no box of it is read "
                        "back" % problems[0])
    try:
        boxes = _Boxes(project, unit)
    except (ProjectError, reading.Unreadable) as exc:
        raise TextError(1, "its rungs are not read: %s" % exc) from exc
    marked = exportonly.ladder_text(project, unit, boxes.marked)[0]
    taken = _taken(_halves(_unheaded(marked))[1], rungs, before)
    if sorted(taken) != list(range(len(boxes.places))):
        raise TextError(1, "the file shows %d inline boxes where the "
                        "project has %d" % (len(taken), len(boxes.places)))
    texts = [_text(old, list(taken[number].lines))
             for number, old in enumerate(boxes.texts)]
    again = exportonly.ladder_text(project, unit, boxes.given(texts))[0]
    _same(_halves(_unheaded(again))[1], rungs, before)
    return boxes, texts, taken


def _halves(text):
    """The declaration and the rungs of a file, and the number of lines
    before the rungs."""
    lines = text.split("\n")
    if exportonly.RUNGS not in lines:
        raise TextError(len(lines), "there is no '%s' line"
                        % exportonly.RUNGS)
    at = lines.index(exportonly.RUNGS)
    return "\n".join(lines[:at]), "\n".join(lines[at:]), at


def _table(project, unit, declared):
    """The variable table entity and its payload for what the file
    declares, or None when it declares what the project has."""
    said = _said(project, unit, declared)
    old = exportonly.declared_unit(project, unit)
    if content.DECLARATION not in old.differing(said):
        return None
    (entity,) = unit.tables
    payload = project.payload(entity)
    try:
        table = writing.unit_table(said, entity.subtype,
                                   variables.decode(payload))
        return entity, variables.encode(table, payload)
    except (writing.Unwritable, CodecError) as exc:
        raise TextError(1, str(exc)) from exc


def _said(project, unit, declared):
    """The unit as the file's declaration says it, with no body. Only the
    variables are the file's to say: the unit's name, kind, namespace and
    imports are the project's."""
    try:
        old = exportonly.declared_unit(project, unit)
    except (ProjectError, reading.Unreadable) as exc:
        raise TextError(1, "its variables are not read: %s" % exc) from exc
    said = sttext.parse_unit(declared + "\n" + sttext.SEPARATOR + "\n")
    said = replace(said, body="")
    if replace(said, variables=()) != replace(old, variables=()):
        raise TextError(1, "the declaration names the unit otherwise than "
                        "the project, and smcint writes only the "
                        "variables of a ladder unit")
    return said


class _Boxes:
    """The inline boxes of a unit's bodies, numbered in the order its
    file shows them."""

    def __init__(self, project, unit):
        self._project = project
        self._rungs = {}
        self._data = {}
        self.places = []
        self.texts = []
        for body in unit.bodies:
            data = project.payload(body)
            if data is None or ladder.is_xml(data):
                raise reading.Unreadable(
                    "section %s is not a ladder body in the JSON form"
                    % body.name)
            self._data[body.id] = (body, data)
            self._rungs[body.id] = exportonly.rungs_of_body(project, body)
            held = inlinetext.texts(data)
            beside = {child.name for child in body.children
                      if project.payload(child) is not None}
            for number, rung in enumerate(self._rungs[body.id]):
                cells = _cells(data, number)
                places = [place for place, _name in cells]
                for element in rung.elements:
                    if element.kind != ladder.INLINE:
                        continue
                    if element.place not in places:
                        raise reading.Unreadable(
                            "an inline box of section %s holds no text"
                            % body.name)
                    box = places.index(element.place)
                    if cells[box][1] in beside:
                        raise reading.Unreadable(
                            "an inline box of section %s has a payload "
                            "beside the body as well, which smcint does "
                            "not write" % body.name)
                    self.places.append((body.id, number, box))
                    self.texts.append(held[number][box])

    def marked(self, body):
        """The body's rungs with each box's text a mark of its number."""
        return self._rungs_with(body, lambda index: "%s%d" % (_MARK, index))

    def given(self, texts):
        return lambda body: self._rungs_with(body, texts.__getitem__)

    def payloads(self, texts):
        wanted = {}
        for place, old, new in zip(self.places, self.texts, texts):
            if new != old:
                wanted.setdefault(place[0], {})[place[1:]] = new
        return {self._data[identity][0]: inlinetext.splice(
                    self._data[identity][1], changed)
                for identity, changed in wanted.items()}

    def _rungs_with(self, body, text_of):
        index = iter(number for number, place in enumerate(self.places)
                     if place[0] == body.id)
        return [replace(rung, elements=tuple(
                    replace(element, text=text_of(next(index)))
                    if element.kind == ladder.INLINE else element
                    for element in rung.elements))
                for rung in self._rungs[body.id]]


def _cells(data, number):
    """Where each inline box of a rung is drawn, as an element's `place`
    has it, and the entity it names, in the order the rung lists them."""
    row = json.loads(inlinetext.rows(data)[number].decode("utf-8-sig"))
    return [((cell.get("Y", 0), cell.get("X", 0)), cell.get("EID"))
            for cell in row["CLs"]
            if cell.get("__type") == "IST" and "TXT" in cell]


def _unheaded(text):
    """The file with one kind of line end and its first line blank when
    that is a header export writes: it says what reads the file, not what
    the project holds, and exports of other versions wrote others
    (smcint/sync/settingstext.py). Blank, and not gone, so that a line
    keeps its number."""
    lines = unix(text).split("\n")
    if lines[0].startswith(_HEADER):
        lines[0] = ""
    return "\n".join(lines)


def _taken(marked, text, before=0):
    """Where each box is in the file and its lines, by the file with
    marks, as `{box number: Box}`: the number its mark says, whatever the
    order the file shows the boxes in."""
    want, have = unix(marked).split("\n"), unix(text).split("\n")
    taken, at = {}, 0
    for line in want:
        if line.lstrip(" ").startswith(_MARK):
            indent = line[:len(line) - len(line.lstrip(" "))]
            start = at
            while at < len(have) and (have[at] == ""
                                      or have[at].startswith(indent)):
                at += 1
            while at > start and have[at - 1] == "":
                at -= 1
            taken[int(line.lstrip(" ")[len(_MARK):])] = Box(
                before + start + 1,
                tuple(part[len(indent):] for part in have[start:at]))
            continue
        if at >= len(have) or have[at] != line:
            raise TextError(before + at + 1, _DIFFERS)
        at += 1
    if at != len(have):
        raise TextError(before + at + 1, "the file goes on where the "
                        "project's rungs end")
    return taken


def _text(old, lines):
    """The box's text for these lines of the file: the one it holds when
    they are its lines, else them, with its line ends."""
    if lines == _shown(old):
        return old
    body = old.rstrip("\r\n")
    end = "\r\n" if "\r\n" in old or "\n" not in old else "\n"
    return end.join(lines) + old[len(body):]


def _shown(text):
    """A box's text as the file shows it (smcint/sync/laddertext.py)."""
    return unix(text).rstrip("\n").split("\n") if text.strip() else []


def _same(again, text, before=0):
    have, want = text.split("\n"), again.split("\n")
    for number, (one, other) in enumerate(zip(have, want), 1):
        if one != other:
            raise TextError(before + number, "the file does not read back "
                            "as the rungs it gives")
    if len(have) != len(want):
        raise TextError(before + min(len(have), len(want)) + 1, "the file "
                        "does not read back as the rungs it gives")
