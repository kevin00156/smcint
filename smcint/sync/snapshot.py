"""A project as the text tree would hold it: which files, and what is left out.

`export`, `compare` and `discover` all start here, so they cannot disagree
about what is synced. Each file comes with the content it was rendered from,
and each unit that gets no file comes with the reason (SPEC D7).

A unit that should have a file and cannot be given one is `unknown_kind`, and
a snapshot holding one makes its command not ok: that unit was asked for.
The other reasons are units no command is asked to write. The ladder ones
are kept as `ladder_units`, for `export` to write out for reading
(smcint/sync/exportonly.py), and for what of their files is read back,
the variables and the text of the inline boxes (smcint/sync/
ladderboxes.py): `compare` and `import` write it, and `check` compiles
it. They are no items.

The slaves, axes and axes groups are `settings` (smcint/sync/settingsfiles.py),
files of the text tree that are not units.
"""
from dataclasses import dataclass

from smcint.project import body, units
from smcint.sync import folder, kept, reading, settingsfiles, \
    settingstext, sttext, typetext
from smcint.sync.content import qualified
from smcint.sync.errors import SyncError, TextError

LADDER = "ladder"
PROTECTED = "protected"
LIBRARY = "library"
UNKNOWN_KIND = "unknown_kind"

GLOBAL_VARIABLES = "global_variables"
DATA_TYPES = "data_types"
FOLDERS = {units.PROGRAM: "POUs/Programs",
           units.FUNCTION_BLOCK: "POUs/Function Blocks",
           units.FUNCTION: "POUs/Functions"}
PATHS = {GLOBAL_VARIABLES: "Data/Global Variables.st",
         DATA_TYPES: "Data/Data Types.st"}
EXTENSION = ".st"
LADDER_BODY = "Ladder"


@dataclass(frozen=True)
class Form:
    """How one kind of file is written and read."""

    render: object
    parse: object


FORMS = {units.PROGRAM: Form(sttext.render_unit, sttext.parse_unit),
         units.FUNCTION_BLOCK: Form(sttext.render_unit, sttext.parse_unit),
         units.FUNCTION: Form(sttext.render_unit, sttext.parse_unit),
         GLOBAL_VARIABLES: Form(sttext.render_globals, sttext.parse_globals),
         DATA_TYPES: Form(typetext.render_types, typetext.parse_types),
         **{kind: Form(settingstext.render_settings,
                       settingstext.parse_settings)
            for kind in settingsfiles.KINDS}}


@dataclass(frozen=True)
class Item:
    """One file of the text tree, and the unit behind it.

    `kept` is a call: what the project holds of the unit that the text does
    not say (smcint/sync/kept.py). Only an import through the IDE asks.
    """

    path: str
    unit: str
    kind: str
    content: object
    text: str
    sources: tuple
    kept: object


class _Skip(Exception):
    def __init__(self, reason, detail=""):
        Exception.__init__(self, detail)
        self.reason = reason
        self.detail = detail


class Snapshot:
    def __init__(self, project):
        self.project = project
        self.items = []
        self.not_synced = []
        self.ladder_units = []
        self.warnings = []
        roots = units.program_roots(project.top)
        self.controllers = [root.entity.name for root in roots
                            if not root.referenced]
        for root in roots:
            self._read_root(root)
        self.settings = settingsfiles.gather(project)

    @property
    def unknown(self):
        """The units that should have a file and could not be given one."""
        return [row["unit"] for row in self.not_synced
                if row["reason"] == UNKNOWN_KIND]

    def _read_root(self, root):
        for unit in root.units:
            self._add(qualified(unit.namespace, unit.name), unit.kind,
                      _unit_item, root, unit)
        if root.referenced:
            return
        if root.global_tables:
            self._add("Global Variables", GLOBAL_VARIABLES, _globals_item,
                      root)
        if root.data_types:
            self._add("Data Types", DATA_TYPES, _types_item, root)

    def _add(self, name, kind, build, root, *found):
        try:
            self.items.append(build(self.project, root, name, *found))
        except _Skip as skip:
            self.not_synced.append({"unit": name, "kind": kind,
                                    "reason": skip.reason})
            if skip.reason == LADDER:
                self.ladder_units.extend(found)
            if skip.detail:
                self.warnings.append("%s is not synced: %s"
                                     % (name, skip.detail))


def one_controller(snapshot):
    """Refuse a project the text tree has no room for.

    The tree of SPEC 4.4 has no level for a controller, so two of them would
    write to the same paths.
    """
    if len(snapshot.controllers) != 1:
        raise SyncError(
            "the project holds %d controller programs (%s) and the text tree "
            "holds one" % (len(snapshot.controllers),
                           ", ".join(snapshot.controllers) or "none"))
    clashes = _clashes(snapshot.items)
    if clashes:
        raise SyncError("these units would be written to one file: "
                        + "; ".join(clashes))


def _clashes(items):
    seen = {}
    for item in items:
        seen.setdefault(item.path.casefold(), []).append(item.unit)
    return ["%s (%s)" % (path, ", ".join(names))
            for path, names in seen.items() if len(names) > 1]


def _unit_item(project, root, name, unit):
    if root.referenced:
        raise _Skip(LIBRARY)
    payloads = [project.payload(entity) for entity in unit.bodies]
    if any(data is not None and body.is_protected(data) for data in payloads):
        raise _Skip(PROTECTED)
    if any(entity.subtype == LADDER_BODY for entity in unit.bodies):
        raise _Skip(LADDER)
    if not folder.names_a_file(unit.name):
        raise _Skip(UNKNOWN_KIND, "its name cannot be a file name")
    path = "%s/%s%s" % (FOLDERS[unit.kind], unit.name, EXTENSION)
    sources = [unit.entity] + unit.tables + unit.bodies
    return _item(path, name, unit.kind, sources,
                 lambda: reading.unit(project, unit),
                 lambda: kept.unit(project, unit))


def _globals_item(project, root, name):
    if len(root.global_tables) != 1:
        raise _Skip(UNKNOWN_KIND, "the controller has %d global variable "
                    "tables, not one" % len(root.global_tables))
    return _item(PATHS[GLOBAL_VARIABLES], name, GLOBAL_VARIABLES,
                 root.global_tables,
                 lambda: reading.global_variables(project,
                                                  root.global_tables[0]),
                 lambda: kept.global_variables(project,
                                               root.global_tables[0]))


def _types_item(project, root, name):
    return _item(PATHS[DATA_TYPES], name, DATA_TYPES, root.data_types,
                 lambda: reading.data_types(project, root.data_types),
                 lambda: kept.data_types(project, root.data_types))


def _item(path, name, kind, sources, read, read_kept):
    """The file for one unit, checked by reading it back.

    A file that does not read back as the content it was written from would
    lose something at the next import. Such a unit is not written at all.
    """
    try:
        content = read()
    except reading.Unreadable as exc:
        raise _Skip(UNKNOWN_KIND, str(exc)) from exc
    text = FORMS[kind].render(content)
    try:
        survived = not FORMS[kind].parse(text).differing(content)
    except TextError as exc:
        raise _Skip(UNKNOWN_KIND, "its text does not read back: %s"
                    % exc) from exc
    if not survived:
        raise _Skip(UNKNOWN_KIND, "its text reads back as something else")
    return Item(path=path, unit=name, kind=kind, content=content, text=text,
                sources=tuple(entity.id for entity in sources),
                kept=read_kept)
