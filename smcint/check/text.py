"""What `check` is given: the text tree as it lies, and of the project only
what has no file there (SPEC D8).

Disk wins (SPEC D3), so the program that is checked is the one an import
would make: a unit whose file is gone is not in it, a file with no unit
behind it is, and a missing `Global Variables.st` or `Data Types.st` is an
empty one. The project is asked for what no file can say and every unit is
still compiled against: the function blocks and functions with no text
form (SPEC D7), and the data types of the libraries it refers to.
"""
from dataclasses import dataclass, field

from smcint.check.errors import Unwritten
from smcint.project import units
from smcint.sync import compare, content, folder, ladderboxes, reading
from smcint.sync.errors import TextError
from smcint.sync.lines import unix
from smcint.sync.sttext import lines_before_body
from smcint.sync.snapshot import DATA_TYPES, FOLDERS, FORMS, \
    GLOBAL_VARIABLES

_EMPTY = {GLOBAL_VARIABLES: content.Globals(()),
          DATA_TYPES: content.Types(())}


@dataclass(frozen=True)
class Piece:
    """Structured Text the compiler is given on its own, and where it is
    in its file: a unit's body, or one inline box of a ladder unit. Its
    line N is the file's line `line + N - 1`, and none is past `last`."""

    text: str
    line: int
    last: int


@dataclass(frozen=True)
class Source:
    """One unit file that reads. `entity` is the id of the project's unit
    it is the text of, None for a file the project has no unit for.
    `unit` is what its declaration says, and `pieces` the Structured Text
    of it that is compiled, none when nothing of it can be; `untold` says
    what of it is not, None when nothing is left out."""

    path: str
    kind: str
    text: str
    unit: content.Unit
    entity: str | None
    pieces: tuple
    untold: str | None = None

    @property
    def name(self):
        return content.qualified(self.unit.namespace, self.unit.name)


@dataclass(frozen=True)
class Broken:
    """A file that does not read, and where it stops reading."""

    path: str
    kind: str
    line: int
    problem: str
    name: str


@dataclass
class Said:
    """`listings` holds the global variables and the data types, each
    under its kind, and lacks the one that could not be read; `unread`
    then says why. `strays` are files in no place of the text tree."""

    units: list = field(default_factory=list)
    broken: list = field(default_factory=list)
    listings: dict = field(default_factory=dict)
    texts: dict = field(default_factory=dict)
    unread: dict = field(default_factory=dict)
    strays: list = field(default_factory=list)


def read(snapshot, sync_dir):
    said = Said(listings=dict(_EMPTY))
    for row in snapshot.not_synced:
        if row["kind"] in _EMPTY:
            said.listings.pop(row["kind"], None)
            said.unread[row["kind"]] = ("the project's %s could not be "
                                        "brought to text" % row["unit"])
    for pair in compare.pairs(snapshot, sync_dir):
        if pair.path is None:
            continue
        if pair.kind is None:
            said.strays.append(pair.path)
            continue
        _take(said, pair, sync_dir)
    for unit in snapshot.ladder_units:
        _take_ladder(said, snapshot.project, unit, sync_dir)
    return said


def _take(said, pair, sync_dir):
    try:
        text = folder.read_text(sync_dir, pair.path)
        parsed = FORMS[pair.kind].parse(text)
    except TextError as exc:
        said.broken.append(Broken(pair.path, pair.kind, exc.line,
                                  exc.problem, folder.stem(pair.path)))
        if pair.kind in _EMPTY:
            said.listings.pop(pair.kind, None)
            said.unread[pair.kind] = "%s does not read" % pair.path
        return
    if pair.kind not in FOLDERS:
        said.listings[pair.kind] = parsed
        said.texts[pair.kind] = text
        return
    said.units.append(Source(
        pair.path, pair.kind, text, parsed,
        None if pair.item is None else pair.item.sources[0],
        (_body(text, parsed),)))


def _body(text, unit):
    """A unit file's body, as the piece of it that is compiled: it starts
    on the line after the separator and runs to the file's end."""
    return Piece(unit.body, lines_before_body(text) + 1,
                 len(unix(text).split("\n")))


def _take_ladder(said, project, unit, sync_dir):
    """A ladder unit's file, as an import would take it (smcint/sync/
    ladderboxes.py): its declaration and the text of its inline boxes,
    each box a piece of its own, as the IDE compiles each within its rung.
    The rest of its rungs is not compiled. A file that is gone says
    nothing of its unit (SPEC D3), and is no unit file to check."""
    path = ladderboxes.path_of(unit)
    name = content.qualified(unit.namespace, unit.name)
    try:
        given = ladderboxes.given_on_disk(project, sync_dir, unit)
    except TextError as exc:
        said.broken.append(Broken(path, unit.kind, exc.line, exc.problem,
                                  name))
        return
    if given is None:
        return
    said.units.append(Source(
        path, unit.kind, folder.read_text(sync_dir, path), given.unit,
        unit.entity.id, _boxes(given), _untold(given)))


def _boxes(given):
    """The pieces of a ladder unit: its boxes; with none, an empty one,
    for the declaration to be compiled all the same. None at all where
    its boxes could not be read: then nothing of it is compiled."""
    if given.unread:
        return ()
    return tuple(Piece("\n".join(box.lines), box.line,
                       box.line + max(len(box.lines), 1) - 1)
                 for box in given.boxes) \
        or (Piece("", given.rungs, given.rungs),)


def _untold(given):
    rest = "its rungs, contacts, coils and calls, are not compiled"
    if given.unread:
        return "its inline boxes are not read: %s; nothing of it is " \
            "compiled" % given.unread
    if not given.boxes:
        return "it has no inline box: only its declaration is compiled, " \
            "and %s" % rest
    return "its declaration and the text of its %d inline box(es) are " \
        "compiled; the rest of %s" % (len(given.boxes), rest)


def callable_units(project, snapshot, said):
    """Every function block and function a unit can be compiled against,
    as `(unit, source)`, the source None for one that has no file.

    In the order of the project's index, which is the order the IDE names
    them to the compiler in, and the text's new ones after. Raises
    `Unwritten` when one cannot be had: whoever calls it would be refused
    by the compiler for that alone.
    """
    if any(broken.kind != units.PROGRAM and broken.kind in FOLDERS
           for broken in said.broken):
        raise Unwritten("%s does not read, and a unit that uses it cannot "
                        "be compiled" % ", ".join(
                            broken.path for broken in said.broken
                            if broken.kind in FOLDERS))
    by_entity = {source.entity: source for source in said.units}
    with_file = {item.sources[0] for item in snapshot.items}
    found = []
    for root in units.program_roots(project.top):
        for unit in root.units:
            if unit.kind == units.PROGRAM:
                continue
            if unit.entity.id in by_entity:
                found.append((by_entity[unit.entity.id].unit,
                              by_entity[unit.entity.id]))
            elif unit.entity.id not in with_file:
                found.append((_interface(project, unit), None))
    found.extend((source.unit, source) for source in said.units
                 if source.entity is None and source.kind != units.PROGRAM)
    return found


def library_types(project):
    """The data types of the libraries the project refers to."""
    found = []
    for root in units.program_roots(project.top):
        if root.referenced:
            try:
                found.extend(reading.data_types(project,
                                                root.data_types).types)
            except reading.Unreadable as exc:
                raise Unwritten("a data type of the library %s cannot be "
                                "read: %s" % (root.entity.name, exc)) from exc
    return tuple(found)


def _interface(project, unit):
    try:
        return reading.interface(project, unit)
    except reading.Unreadable as exc:
        raise Unwritten("the pins of %s, which has no file, cannot be "
                        "read: %s" % (unit.name, exc)) from exc
