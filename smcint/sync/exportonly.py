"""The files `export` writes besides the units' (SPEC 4.4).

A ladder unit rung by rung, the tasks and the referenced libraries are for
reading: what a project holds besides its Structured Text, put where git
and an agent can see it. They are not part of the snapshot
(smcint/sync/snapshot.py) that `compare` and `import` walk, and that is the
whole of how those two are kept from reading them: only `export` calls this.
Each slave, axis, axes group and unit of the CPU rack is a file too, and
so are two pages of the controller's setup, files that `compare` and
`import` do read; which there are is the snapshot's to say
(smcint/sync/settingsfiles.py), and this only writes them.

A file is written for what the project holds and for nothing else, so a
project without axes gets no folder for them. Nothing here stops an export.
What cannot be read is a line under `?` in the file it belongs to, and a row
handed back for the record with the file's path and what was wrong; a thing
with no usable name of its own gets the row and no file (SPEC D7).

Every file for reading opens with the same line, which says it is not read
back. The tasks' file is for reading but for which programs each task runs,
and opens with a line that says that. Nothing in one comes from the clock or the machine: the same project
gives the same bytes.
"""
from collections import defaultdict

from smcint.project import body as bodies
from smcint.project import ladder, ladderxml, settings, tasks, units, \
    variables
from smcint.project.errors import ProjectError
from smcint.sync import content, folder, laddertext, reading, settingstext, \
    sttext, taskruns
from smcint.sync.lines import EOL
from smcint.sync.snapshot import FOLDERS, LADDER_BODY

HEADER = settingstext.FOR_READING
LADDER_HEADER = settingstext.LADDER_READ_BACK
LADDER_EXTENSION = ".ladder.txt"
EXTENSION = ".txt"
RUNGS = "// === RUNGS ==="
TASKS = taskruns.TASKS
LIBRARIES = "Configurations/Libraries.txt"

# What reading one file's worth of the project can end in without being a
# fault of smcint's: a payload that is missing or in another form than its
# reader takes, and one nested deeper than a rendering can follow.
_UNREADABLE = (ProjectError, reading.Unreadable, RecursionError)


def gather(project, snapshot):
    """The export-only files of a project, as `{path: text}`, and a row
    for everything in them that could not be read."""
    found = _Found()
    for unit in snapshot.ladder_units:
        found.add(FOLDERS[unit.kind], unit.name, LADDER_EXTENSION,
                  *_ladder(project, unit), header=LADDER_HEADER)
    _add_tasks(found, project)
    _add_libraries(found, project)
    for item in snapshot.settings.items:
        found.text(item.path, item.text)
    found.rows.extend(snapshot.settings.rows)
    return found.files()


class _Found:
    """The files as they are put together, and the rows."""

    def __init__(self):
        self._texts = defaultdict(list)
        self._paths = {}
        self.rows = []

    def add(self, directory, name, extension, lines, problems,
            header=HEADER):
        """One file, called after the thing it shows."""
        if not folder.names_a_file(name):
            self.row(directory, "%r cannot be a file name, and it has no "
                     "file" % name)
            return
        self.put("%s/%s%s" % (directory, name, extension), lines, problems,
                 header)

    def put(self, path, lines, problems, header=HEADER):
        self.text(path, EOL.join([header] + lines) + EOL)
        for problem in problems:
            self.row(path, problem)

    def text(self, path, text):
        self._paths.setdefault(folder.key(path), path)
        self._texts[folder.key(path)].append(text)

    def row(self, path, problem):
        self.rows.append({"path": path, "problem": problem})

    def files(self):
        """Two things of one name would be one file, and are neither."""
        files = {}
        for key, texts in self._texts.items():
            if len(texts) == 1:
                files[self._paths[key]] = texts[0]
                continue
            self.rows = [row for row in self.rows
                         if folder.key(row["path"]) != key]
            self.row(self._paths[key], "%d things of the project would be "
                     "this one file, and it was not written" % len(texts))
        return files, self.rows


def _entities(project, type_, subtype=None):
    return [entity for entity in project.top.walk() if entity.type == type_
            and subtype in (None, entity.subtype)]


def ladder_text(project, unit, rungs_of=None):
    """The file of a ladder unit as `export` writes it, and what in it
    could not be read. `rungs_of(body)` stands in for the rungs the
    project holds of a body (smcint/sync/ladderboxes.py)."""
    lines, problems = _ladder(project, unit, rungs_of)
    return EOL.join([LADDER_HEADER] + lines) + EOL, problems


def _ladder(project, unit, rungs_of=None):
    lines, problems = _declaration(project, unit)
    lines.append(RUNGS)
    for body in unit.bodies:
        lines.extend(["", "SECTION " + body.name])
        try:
            rungs, found = laddertext.render(
                rungs_of(body) if rungs_of else rungs_of_body(project, body))
        except _UNREADABLE as exc:
            rungs, found = _unread(exc)
        lines.extend(rungs)
        problems.extend("section %s, %s" % (body.name, problem)
                        for problem in found)
    return lines, problems


def rungs_of_body(project, body):
    if body.subtype != LADDER_BODY:
        raise reading.Unreadable("it is a body of subtype %s" % body.subtype)
    data = _payload(project, body)
    boxes = {entity.name: project.payload(entity)
             for entity in body.children}
    if ladder.is_xml(data):
        return ladderxml.decode(data, boxes.get)
    return ladder.decode(data, lambda name: bodies.is_protected(
        boxes.get(name) or b""))


def declared_unit(project, unit, rows=None):
    """The unit as its declaration says it, with no body. Raises what
    reading its variable table raises."""
    rows = _variable_rows(project, unit) if rows is None else rows
    returns = [row.get(variables.TYPE) for row in rows
               if row.get(variables.SECTION) == reading.RETURN]
    return content.Unit(
        keyword=reading.KEYWORDS[unit.kind], name=unit.name,
        returns=returns[0] if returns else None, namespace=unit.namespace,
        using=unit.using, body="", variables=tuple(
            reading.variable(row) for row in rows
            if row.get(variables.SECTION) != reading.RETURN))


def _declaration(project, unit):
    """The unit's declaration as a `.st` file has it. One whose variables
    cannot be read keeps its header line and says so under it."""
    try:
        rows = _variable_rows(project, unit)
        problem = None
    except _UNREADABLE as exc:
        rows, problem = [], "its variables are not read: %s" % exc
    lines = sttext.declaration_lines(declared_unit(project, unit, rows))
    if problem is None:
        return lines, []
    return lines + ["%s %s" % (laddertext.NOT_UNDERSTOOD, problem)], [problem]


def _variable_rows(project, unit):
    if len(unit.tables) != 1:
        raise reading.Unreadable("it has %d variable tables, not one"
                                 % len(unit.tables))
    return variables.decode(_payload(project, unit.tables[0])).variables()


def _payload(project, entity):
    data = project.payload(entity)
    if data is None:
        raise reading.Unreadable("the project holds no payload for it")
    return data


def _unread(exc):
    """What stands in a file for a part that could not be read."""
    problem = "it is not read: %s" % _reason(exc)
    return ["%s %s" % (settingstext.NOT_UNDERSTOOD, problem)], [problem]


def _reason(exc):
    if isinstance(exc, RecursionError):
        return "it is nested deeper than smcint follows"
    return str(exc)


def _settings(heading, read, data):
    """The lines for one heading, from a payload and its reader."""
    try:
        if data is None:
            raise reading.Unreadable("the project holds no payload for it")
        return settingstext.render(heading, read(data))
    except _UNREADABLE as exc:
        lines, problems = _unread(exc)
        return [heading] + lines, ["%s: %s" % (heading, problem)
                                   for problem in problems]


def _add_tasks(found, project):
    """Which programs each task runs is read back, and the file opens
    with a line of its own that says so (smcint/sync/taskruns.py)."""
    made = taskruns.render(project)
    if made is None:
        return
    lines, problems = made
    found.text(TASKS, EOL.join(lines) + EOL)
    for problem in problems:
        found.row(TASKS, problem)


def _add_libraries(found, project):
    """The libraries the project references itself: a library it embeds
    has a list of its own, and that one is the library's."""
    entities = [entity for entity in _entities(project, units.REFERENCED)
                if not any(above.type == units.REFERENCED
                           for above in entity.ancestors())]
    if not entities:
        return
    lines, problems = [], []
    for entity in entities:
        more, wrong = _libraries(project.payload(entity))
        lines.extend(more)
        problems.extend(wrong)
    found.put(LIBRARIES, lines or ["// The project references no library."],
              problems)


def _libraries(data):
    try:
        if data is None:
            raise reading.Unreadable("the project holds no payload for it")
        nodes = settings.libraries(data)
    except _UNREADABLE as exc:
        return _unread(exc)
    lines, problems = [], []
    for node in nodes:
        more, wrong = settingstext.render("LIBRARY " + node.name,
                                          node.children)
        lines.extend(more)
        problems.extend(wrong)
    return lines, problems
