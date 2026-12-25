"""Which programs each task runs: the part of `Configurations/Tasks.txt`
that `compare` and `import` read back (SPEC 4.4, 6.1).

A task's payload lists its programs, each by name and by the program's
tracking id written without its dashes, with the place it runs in; and the
task has an entity of its own for each, named after it, in that order. In
every task of the store and the samples (123 tasks, 362 programs) the two
agree, the places run from 1, and each program is listed with its own name
for an instance, to start at once and not as a debug program; a task that
holds a program otherwise is shown as it is and not read back.

So the text says a task's programs by name, in the order they run, under
`RUNS` (the ids are the project's, as everywhere in the text, 4.4). The
rest of the file is the task's settings, for reading.

A task the file does not name keeps its programs, and so does every task
when the file is not there (SPEC D3). A file that does not open with the
header was written before this part was read back, or by hand, and is not
read either; the reader is told so, since its `RUNS` then change nothing.
"""
import re
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime

from smcint.project import indexedit, settings, tasks, units
from smcint.project.errors import CodecError
from smcint.project.indexedit import MOMENT, Node
from smcint.sync import folder, settingstext
from smcint.sync.errors import TextError
from smcint.sync.lines import INDENT

TASKS = "Configurations/Tasks.txt"
KIND = "task"
RUNS = "RUNS"
HEADER = ("// Written by smcint export: compare and import read back which "
          "programs each task runs, under RUNS in the order they run; the "
          "rest is for reading only.")
_PROGRAMS = "Programs"
_ROW = "AssociatedProgramData"
ASSOCIATED = "NexAssociatedProgram"
# What every program row of the store and the samples holds besides its
# name, id and place.
_USUAL = {"StartupSetting": "TRUE", "IsDebugProgram": "false"}
_ASSOCIATED_MODEL = (
    b'<AssociatedProgramModel xmlns="http://schemas.datacontract.org/2004/07/'
    b'Omron.Cxap.Modules.TaskConfiguration.Models" xmlns:i="http://www.w3.org/'
    b'2001/XMLSchema-instance"><PouInstanceName/></AssociatedProgramModel>')
_PROGRAMS_BLOCK = re.compile(r"(<Programs>)(.*?)(\r?\n *</Programs>)", re.S)


@dataclass(frozen=True)
class Task:
    """A task of the project: its entity, the names of the programs it
    runs in their order, and why those cannot be read back, or None."""

    entity: object
    runs: tuple
    problem: str | None = None

    @property
    def name(self):
        return self.entity.name


def held(project):
    """{task name: Task} of every task."""
    return {task.name: task for task in map(
        lambda entity: _task(project, entity), _tasks(project))}


def _tasks(project):
    return [entity for entity in project.top.walk()
            if entity.type == tasks.TASK]


def _task(project, entity):
    try:
        rows = _rows(project.payload(entity))
    except CodecError as exc:
        return Task(entity, (), str(exc))
    runs = tuple(row.get("ProgramName", "") for row in rows)
    programs = _programs(project)
    for number, row in enumerate(rows, 1):
        name = row.get("ProgramName", "")
        unusual = [key for key, value in dict(
            _USUAL, InstanceName=name, SequenceNumber=str(number)).items()
            if row.get(key) != value]
        if unusual:
            return Task(entity, runs, "it holds %s with %s otherwise than "
                        "smcint has seen" % (name, ", ".join(unusual)))
        program = programs.get(name)
        if program is None or _plain(program) != row.get("IniFileTrackingId"):
            return Task(entity, runs, "it names %s by an id that is no "
                        "program of that name" % name)
    associated = tuple(child.name for child in entity.children)
    if associated != runs or any(child.type != ASSOCIATED
                                 for child in entity.children):
        return Task(entity, runs, "its entities are not one for each of "
                    "its programs, in their order")
    return Task(entity, runs)


def _rows(data):
    if data is None:
        raise CodecError("the project holds no payload for it")
    try:
        root = ET.fromstring(data.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise CodecError("its payload is not XML: %s" % exc) from exc
    rows = root.findall("%s/%s" % (_PROGRAMS, _ROW))
    return sorted(rows, key=lambda row: _place(row.get("SequenceNumber")))


def _place(number):
    return int(number) if (number or "").isdecimal() else 1 << 30


def _programs(project):
    """{name: entity} of the programs of the controller."""
    return {unit.entity.name: unit.entity
            for root in units.program_roots(project.top)
            if not root.referenced
            for unit in root.units if unit.kind == units.PROGRAM}


def _plain(entity):
    return entity.attributes.get(tasks.TRACKING_ID, "").replace("-", "")


def render(project):
    """The lines of `Tasks.txt`, header first, and what was not read; None
    when the project has no task."""
    found = _tasks(project)
    if not found:
        return None
    lines, problems = [HEADER], []
    for entity in found:
        task = _task(project, entity)
        lines.append("TASK " + entity.name)
        if task.problem is None:
            lines.append(INDENT + RUNS)
            lines.extend(INDENT * 2 + name
                         for name in task.runs)
        else:
            lines.append("%s%s %s: %s" % (INDENT,
                                          settingstext.NOT_UNDERSTOOD, RUNS,
                                          task.problem))
            problems.append("TASK %s: %s" % (entity.name, task.problem))
        try:
            nodes = [node for node in settings.task(project.payload(entity)
                                                    or b"")
                     if node.name != _PROGRAMS]
        except CodecError as exc:
            nodes = [settings.Node("its settings", problem=str(exc))]
        more, wrong = settingstext.render("", nodes)
        lines.extend(more[1:] + [""])
        problems.extend("TASK %s: %s" % (entity.name, problem)
                        for problem in wrong)
    return lines[:-1], problems


@dataclass
class OnDisk:
    """{task name: tuple of program names} the file says, or None when
    the file does not count; and what the reader is to be told."""

    runs: dict | None
    notes: list


def on_disk(sync_dir):
    """What `Tasks.txt` says of the programs of each task. Raises
    TextError for a file that does not read."""
    data = folder.read_bytes(sync_dir, TASKS)
    if data is None:
        return OnDisk(None, [])
    text = data.decode("utf-8", "replace").lstrip("﻿")
    first = text.split("\n", 1)[0].rstrip("\r")
    if first == HEADER:
        return OnDisk(parse(text), [])
    if first == settingstext.FOR_READING:
        return OnDisk(None, [
            "%s was written by an export that did not read the programs of "
            "tasks back, and is not read; export again to write it anew"
            % TASKS])
    return OnDisk(None, [
        "%s does not open with the line an export writes first, and is not "
        "read: no task's programs are compared or changed. Export again to "
        "write it anew, or put that line back" % TASKS])


def parse(text):
    """{task name: tuple of program names}, of each heading's `RUNS`."""
    found, chunk, start = {}, [], 1
    numbered = list(enumerate(text.replace("\r\n", "\n").split("\n"), 1))
    for number, line in numbered + [(len(numbered) + 1, "TASK")]:
        if line.startswith("TASK"):
            if chunk:
                _chunk(found, chunk, start)
            chunk, start = [line], number
        elif chunk:
            chunk.append(line)
    return found


def _chunk(found, lines, start):
    try:
        said = settingstext.parse_settings("\n".join(lines))
    except TextError as exc:
        raise TextError(start + exc.line - 1, exc.problem) from exc
    if said.keyword != "TASK":
        raise TextError(start, "a heading here is TASK and a name")
    if said.name in found:
        raise TextError(start, "the file names the task %s twice"
                        % said.name)
    runs = [node for node in said.nodes
            if node.name == RUNS and node.problem is None]
    if not runs:
        return
    if len(runs) > 1 or any(child.value is not None or child.children
                            for child in runs[0].children):
        raise TextError(start, "%s of %s is a program's name a line, and "
                        "nothing else" % (RUNS, said.name))
    found[said.name] = tuple(child.name for child in runs[0].children)


def differences(project, sync_dir):
    """(task, the runs the file says) of each task whose file gives other
    runs, the file's notes, and the names it gives of tasks the project
    lacks."""
    disk = on_disk(sync_dir)
    if disk.runs is None:
        return [], disk.notes, []
    have = held(project)
    changed = [(have[name], runs) for name, runs in disk.runs.items()
               if name in have and have[name].runs != runs]
    return changed, disk.notes, sorted(set(disk.runs) - set(have))


def row(task, runs, state):
    return {"unit": task, "kind": KIND, "path": TASKS, "state": state,
            "runs": list(runs)}


def written(project, task, runs, programs, now=None, new_id=None):
    """The task's payload with these programs and the index edits that go
    with it: (payload, [edit of the index text], {entry: None} of what
    goes). `programs` is {name: (subtype, tracking id)} of every program
    that may run, made in this import or not."""
    now = now or datetime.now()
    new_id = new_id or (lambda: str(uuid.uuid4()))
    data = project.payload(task.entity)
    text = data.decode("utf-8-sig")
    rows = {row.get("ProgramName"): row for row in _rows(data)}
    lines = []
    for number, name in enumerate(runs, 1):
        old = rows.get(name)
        attributes = dict(old.attrib) if old is not None else {
            "ProgramName": name, "InstanceName": name,
            "IniFileTrackingId": programs[name][1].replace("-", ""),
            "StartupSetting": _USUAL["StartupSetting"],
            "SequenceNumber": "", "IsDebugProgram": _USUAL["IsDebugProgram"]}
        attributes["SequenceNumber"] = str(number)
        lines.append("\r\n    <%s %s />" % (_ROW, " ".join(
            '%s="%s"' % (key, indexedit.escape(value))
            for key, value in attributes.items())))
    text, count = _PROGRAMS_BLOCK.subn(
        lambda match: match.group(1) + "".join(lines) + match.group(3),
        text, count=1)
    if count != 1:
        raise CodecError("the task %s does not list its programs where "
                         "smcint looks for them" % task.name)
    payload = text.encode("utf-8")
    if data.startswith(b"\xef\xbb\xbf"):
        payload = b"\xef\xbb\xbf" + payload
    kept = {child.name: child for child in task.entity.children}
    edits = [lambda index, child=child: indexedit.removed(index, child.id)
             for child in task.entity.children]
    gone = {child.id + ".xml": None for child in task.entity.children
            if child.name not in runs}
    made = {}
    for name in runs:
        child = kept.get(name)
        node = _node(child) if child is not None \
            else _new_node(name, programs[name][0], now, new_id, made)
        edits.append(lambda index, node=node: indexedit.appended(
            index, task.entity.id, node))
    return payload, edits, dict(gone, **made)


def _node(child):
    return Node(tuple(child.attributes.items()))


def _new_node(name, subtype, now, new_id, made):
    identity = new_id()
    stamp = now.strftime(MOMENT)
    made[identity + ".xml"] = _ASSOCIATED_MODEL
    return Node((("type", ASSOCIATED), ("subtype", subtype),
                 ("id", identity), ("name", name), ("version", "0"),
                 ("dateCreated", stamp), ("dateLastModified", stamp),
                 ("trackingId", new_id()), ("DN", name)))
