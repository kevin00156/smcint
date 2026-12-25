"""The settings that are files of the text tree read back (SPEC 4.4): each
EtherCAT slave, axis, axes group and unit of the CPU rack, and two pages
of the controller's setup.

`export` writes them, and `compare` and `import` read them, from the list
made here, so that the three cannot disagree on which there are. A thing
that cannot have a file (no name a file can have, two of one name, a text
that does not read back as what the project holds) is a row for the record
and no file; it is then neither compared nor changed (SPEC D7).

A slave, an axis and an axes group name each other in the text by name,
though the project names them by id: an axis its slave by the slave's
`Guid`, an axes group its axes by their tracking ids. The IDE makes those
ids anew whenever it adds a thing, so a text that held them could never
read back as what an import made of it; the IDE itself knows a slave by
its name and address and an axis by its name and number. For the same
reason the ids the IDE gives the bits of a PDO entry (`.../DivisionN/ID`)
are left out: nothing else in a project names them (SPEC 4.4). An id that
names no one thing with a file is a line under `?` (SPEC D7).

A slave with a drive's entities under the EtherCAT node says its motor
there, as the model alone; that is the one line of `MotorSettings` export
writes. The other lines of `MotorSettings` say what the IDE's file of motor
sizing tool results needs to add a slave (smcint/sync/adding.py) and are
nothing the project keeps, so they are read when a slave is added and
not compared once it is there.

Which files of the folder count is the folder's to say (SPEC D3): a folder
that is not there leaves those settings alone, and one that is there lists
all of them. A file that opens with the header of an export that did not
read settings back is not read, because it may be long out of date; a
folder with nothing else in it is taken for one that is not there.
"""
import os
import re
from dataclasses import dataclass, field, replace

from smcint.project import ethercat, nxunit, settings
from smcint.project.errors import ProjectError
from smcint.sync import folder, reading, settingstext
from smcint.sync.errors import TextError

ETHERCAT_SLAVE = "ethercat_slave"
AXIS = "axis"
AXES_GROUP = "axes_group"
CONTROLLER_SETUP = "controller_setup"
RACK_UNIT = "rack_unit"
KINDS = (ETHERCAT_SLAVE, AXIS, AXES_GROUP, CONTROLLER_SETUP, RACK_UNIT)
FOLDERS = {ETHERCAT_SLAVE: "Configurations/EtherCAT",
           AXIS: "Configurations/Axes",
           AXES_GROUP: "Configurations/Axes Groups",
           CONTROLLER_SETUP: "Configurations/Controller Setup",
           RACK_UNIT: "Configurations/CPU Rack"}
KEYWORDS = {ETHERCAT_SLAVE: "SLAVE", AXIS: "AXIS", AXES_GROUP: "GROUP",
            CONTROLLER_SETUP: "SETUP", RACK_UNIT: "UNIT"}
EXTENSION = ".txt"
# A unit of the CPU rack's NX bus: its entity, and the attribute of that
# which labels it (smcint/project/nxunit.py).
RACK = "NxCpuRack"
RACK_CONFIGURATION = "NexNXBusConfiguration"
RACK_CONTENT = "NXUnit"
LABEL = "DN"
# The page of a controller's setup that says which option board each slot
# holds, and the parameters of it that say so.
BOARD_PAGE = "Option Board Settings"
BOARD = re.compile(r"Slot([12])OptionBoard")
# The pages of a controller's setup that have a file, by the type of the
# entity each is held in, and what its file is called. The entity's own
# name is in the display language of whoever made the project (`記憶體設定0`),
# so a file named after it would be another file for the same page of
# another project. The payload is parameters in a group, as an axis's is.
SETUP_PAGES = {"NexControllerSetupMemorySetting": "Memory Settings",
               "NexControllerSetupOptionBoardSetting": BOARD_PAGE}

AXIS_ENTITY = "AxisSettingEntity"
GROUP_ENTITY = "AxesGroupSettingEntity"
ETHERCAT_CONFIGURATION = "NexEcatConfiguration"
ETHERCAT_CONTENT = "EcatConfigurationSubstance"
BINARY = "dat"
# An axis's tracking id is the index's, not its payload's; an axes group
# names its axes by it (SPEC 9.1 F63).
TRACKING_ATTRIBUTE = "trackingId"
SLAVE_ID = "Guid"
# The members of a slave the project keeps and the text does not.
KEPT_OUT = re.compile(r"Guid|PdoMapping[0-9A-Fa-f]+/Pdo[^/]+/Division\d+/ID")
# By kind, the group of parameters that name other things, which of its
# parameters do, and the kind of what they name. No axis of the store or
# the samples has an input device set; it is a slave all the same.
# A drive's entities: the one its payload names the slave of, and below it
# the one whose payload names the motor.
DRIVE = "Servo"
_DRIVE_SLAVE = re.compile(r"<IODeviceID>([^<]*)</IODeviceID>")
_MOTOR_ENTRY = "motor"
_MOTOR_ID = re.compile(r'<motorInformation\b[^>]*\bid="([^"]*)"')
MOTOR = "MotorSettings"
MOTOR_NAME = "MotorModelName"
REFERENCES = {
    AXIS: ("NexAxisGeneralSetting",
           re.compile(r"NexAxis(Input|Output)Device\d+|PDO\d+MappedDevice"),
           ETHERCAT_SLAVE),
    AXES_GROUP: ("NexAxisGroupGeneralSetting",
                 re.compile(r"NexAxisGroupGroupTypeNexAxisGroupAxis[XYZU]"),
                 AXIS)}

_UNREADABLE = (ProjectError, reading.Unreadable, RecursionError)


@dataclass(frozen=True)
class Item:
    """One settings file and what is behind it, in the shape of a unit's
    (smcint/sync/snapshot.py), so that `compare` and the plan of an import
    walk both alike. `sources` are the ids of the entities read."""

    path: str
    unit: str
    kind: str
    content: object
    text: str
    sources: tuple
    # {name: id} of the things its references may name, as its text was
    # made.
    ids: dict = field(default_factory=dict, compare=False)

    def kept(self):
        """Nothing goes through the IDE's import, so nothing is kept."""
        return None


@dataclass
class Gathered:
    """The settings files of a project; a row for everything that has no
    file or could not be read in full; and, by kind, why none of that
    kind could be read at all."""

    items: list
    rows: list
    unread: dict


def gather(project):
    found = Gathered([], [], {})
    made = []
    for entity in _entities(project, AXIS_ENTITY):
        made.append(_axis(project, entity, AXIS))
    for entity in _entities(project, GROUP_ENTITY):
        made.append(_axis(project, entity, AXES_GROUP))
    for entity in _entities(project, ETHERCAT_CONFIGURATION,
                            ETHERCAT_CONTENT):
        made.extend(_slaves(project, entity, found))
    for type_, name in SETUP_PAGES.items():
        for entity in _entities(project, type_):
            made.append(replace(_axis(project, entity, CONTROLLER_SETUP),
                                name=name, id=None))
    for entity in _entities(project, RACK_CONFIGURATION, RACK_CONTENT):
        # A unit behind an EtherCAT coupler is an entity of the same type,
        # under the coupler (SPEC 9.1 F103); only the CPU rack's are these.
        if any(above.type == RACK for above in entity.ancestors()):
            made.append(_unit(project, entity))
    _keep(found, made)
    return found


def boards(changes):
    """{slot: board} when every one of these changes of a setup page is a
    board put into a slot of the option board page, else None. A slot that
    is emptied is not one: the IDE's word for no board is its display
    language's."""
    found = {}
    for place, _old, new in changes:
        if place == settingstext.HEADING or not new:
            return None
        path, occurrence = place
        slot = BOARD.fullmatch(path[-1])
        if slot is None or occurrence:
            return None
        found[int(slot.group(1))] = new
    return found or None


# How a unit's model and an option board are written: what the helper
# takes of either (smcint/ide/request.py), so that a plan refuses what the
# helper would, before anything is done.
MODEL = re.compile(r"[A-Z0-9]+(-[A-Z0-9]+)*")
MODEL_CHARS = 32


def is_model(text):
    return bool(text) and len(text) <= MODEL_CHARS \
        and MODEL.fullmatch(text) is not None


def changes(item, said):
    """What `said` changes of the thing behind `item`, as
    `Settings.changes` has it, but for the lines that are read only when a
    thing is added."""
    return [change for change in item.content.changes(said)
            if not _added_only(*change)]


def _added_only(place, _old, new):
    """Is this a line of the motor that only an added slave is given? Each
    of those gives a value, so a line under the motor that gives none is
    not one: it is a line written another way, to be named."""
    if place == settingstext.HEADING or new is None:
        return False
    path, _occurrence = place
    return len(path) == 2 and path[0] == MOTOR and path[1] != MOTOR_NAME


def _entities(project, type_, subtype=None):
    return [entity for entity in project.top.walk() if entity.type == type_
            and subtype in (None, entity.subtype)]


@dataclass
class _Made:
    kind: str
    name: str
    nodes: tuple
    sources: tuple
    id: str | None


def _axis(project, entity, kind):
    try:
        data = project.payload(entity)
        if data is None:
            raise reading.Unreadable("the project holds no payload for it")
        nodes = settings.axis(data)
    except _UNREADABLE as exc:
        nodes = (_unread(exc),)
    return _Made(kind, entity.name, nodes, (entity.id,),
                 entity.attributes.get(TRACKING_ATTRIBUTE) or None)


def _unit(project, entity):
    """A unit of the CPU rack, named as its payload names it; one whose
    payload does not read keeps its entity's name and says why."""
    name = entity.name
    try:
        if BINARY not in project.entries_of(entity):
            raise reading.Unreadable("the project holds no payload for it")
        data = project.container.read("%s.%s" % (entity.id, BINARY))
        name = nxunit.name(data) or name
        nodes = nxunit.unit(data, entity.attributes.get(LABEL))
    except _UNREADABLE as exc:
        nodes = (_unread(exc),)
    return _Made(RACK_UNIT, name, nodes, (entity.id,), None)


def _slaves(project, entity, found):
    try:
        if BINARY not in project.entries_of(entity):
            return []
        slaves = ethercat.slaves(project.container.read(
            "%s.%s" % (entity.id, BINARY)))
    except _UNREADABLE as exc:
        problem = ("the EtherCAT configuration is not read, and no slave "
                   "has a file: %s" % _reason(exc))
        found.unread[ETHERCAT_SLAVE] = problem
        found.rows.append({"path": FOLDERS[ETHERCAT_SLAVE],
                           "problem": problem})
        return []
    motors = _motors(project)
    return [_slave(name, nodes, entity, motors) for name, nodes in slaves]


def _slave(name, nodes, entity, motors):
    ids = [node.value for node in nodes if node.name == SLAVE_ID]
    id_ = ids[0] if len(ids) == 1 else None
    kept = tuple(node for node in nodes if not KEPT_OUT.fullmatch(node.name))
    if id_ in motors:
        kept += (settings.Node(MOTOR, children=(motors[id_],)),)
    return _Made(ETHERCAT_SLAVE, name, kept, (entity.id,), id_)


def _motors(project):
    """{slave Guid: node of its motor's model} of every drive whose motor
    is said once; a drive whose motor cannot be read is a node under `?`."""
    found = {}
    for drive in project.top.walk():
        if drive.type != DRIVE:
            continue
        data = project.payload(drive) or b""
        slave = _DRIVE_SLAVE.findall(data.decode("utf-8-sig", "replace"))
        if len(slave) != 1:
            continue
        said = []
        for entity in drive.walk():
            if _MOTOR_ENTRY in project.entries_of(entity):
                text = project.container.read(
                    "%s.%s" % (entity.id, _MOTOR_ENTRY))
                said.extend(_MOTOR_ID.findall(
                    text.decode("utf-8-sig", "replace")))
        if len(said) == 1:
            found[slave[0]] = settings.Node(MOTOR_NAME, said[0])
        elif said:
            found[slave[0]] = settings.Node(MOTOR_NAME, problem=(
                "the drive names %d motors" % len(said)))
    return found


def _unread(exc):
    return settings.Node("it is not read", problem=_reason(exc))


def _reason(exc):
    if isinstance(exc, RecursionError):
        return "it is nested deeper than smcint follows"
    return str(exc)


def _keep(found, made):
    """The ones that can have a file, each checked by reading it back."""
    by_path = {}
    for one in made:
        if not folder.names_a_file(one.name):
            found.rows.append({"path": FOLDERS[one.kind], "problem": (
                "%r cannot be a file name, and it has no file" % one.name)})
            continue
        path = "%s/%s%s" % (FOLDERS[one.kind], one.name, EXTENSION)
        by_path.setdefault(folder.key(path), []).append((path, one))
    kept = []
    for same in by_path.values():
        if len(same) > 1:
            found.rows.append({"path": same[0][0], "problem": (
                "%d things of the project would be this one file, and it "
                "was not written" % len(same))})
            continue
        kept.append(same[0])
    names = _names(one for _path, one in kept)
    for path, one in kept:
        _item(found, path, one, names)


def _names(kept):
    """By kind, {id: name} of the things with a file whose id is theirs
    alone."""
    found, twice = {}, set()
    for one in kept:
        if one.id is None:
            continue
        place = found.setdefault(one.kind, {})
        if one.id in place:
            twice.add((one.kind, one.id))
        place[one.id] = one.name
    for kind, id_ in twice:
        del found[kind][id_]
    return found


def _named(one, names):
    """The nodes with each id they name another thing by as its name, and
    {name: id} of every thing of the kind they name."""
    if one.kind not in REFERENCES:
        return one.nodes, {}
    group, pattern, target = REFERENCES[one.kind]
    by_id = names.get(target, {})

    def named(node):
        if not node.value or not pattern.fullmatch(node.name):
            return node
        if node.value not in by_id:
            return settings.Node(node.name, problem=(
                "it names %s, which is no one %s of the project with a file"
                % (node.value, target.replace("_", " "))))
        return replace(node, value=by_id[node.value])

    nodes = tuple(
        replace(top, children=tuple(named(child) for child in top.children))
        if top.name == group else top for top in one.nodes)
    return nodes, {name: id_ for id_, name in by_id.items()}


def _item(found, path, one, names):
    nodes, ids = _named(one, names)
    content = settingstext.Settings(KEYWORDS[one.kind], one.name, nodes)
    text = settingstext.render_settings(content)
    try:
        survived = settingstext.parse_settings(text) == content
    except TextError:
        survived = False
    if not survived:
        found.rows.append({"path": path, "problem": (
            "its text does not read back as what the project holds, and it "
            "has no file")})
        return
    _lines, problems = settingstext.render("", nodes)
    found.rows.extend({"path": path, "problem": problem}
                      for problem in problems)
    found.items.append(Item(path=path, unit=one.name, kind=one.kind,
                            content=content, text=text, sources=one.sources,
                            ids=ids))


@dataclass
class OnDisk:
    """The settings files that count, as {key: (kind, path)}; the kinds
    whose folder counts; and what the reader is to be told of the rest."""

    files: dict
    kinds: set
    notes: list


def on_disk(sync_dir):
    found = OnDisk({}, set(), [])
    for kind, place in FOLDERS.items():
        directory = folder.locate(sync_dir, place)
        if not os.path.isdir(directory):
            continue
        counted, old = [], []
        for name in sorted(os.listdir(directory)):
            path = "%s/%s" % (place, name)
            if not name.endswith(EXTENSION) or not os.path.isfile(
                    folder.locate(sync_dir, path)):
                continue
            (old if _first_line(sync_dir, path) == settingstext.FOR_READING
             else counted).append(path)
        found.files.update((folder.key(path), (kind, path))
                           for path in counted)
        if counted:
            found.kinds.add(kind)
        if old:
            found.notes.append(_old_note(place, old, counted))
    return found


def _first_line(sync_dir, path):
    data = folder.read_bytes(sync_dir, path) or b""
    return data.decode("utf-8", "replace").lstrip("﻿") \
        .split("\n", 1)[0].rstrip("\r")


def _old_note(place, old, counted):
    said = ("%d file(s) in %s were written by an export that did not read "
            "settings back, and are not read" % (len(old), place))
    if not counted:
        said += ", so the folder is taken as not there"
    return said + "; export again to write them anew"
