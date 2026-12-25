"""The values of a slave, an axis and an axes group, and which memory
areas for CJ-series units a controller has, written into a project no IDE
has open (SPEC 6.1).

A change is the file's value for one place of the settings, as
smcint/sync/settingstext.py finds them. It is written as the project holds
that value and nothing around it is touched: a slave's member as the record
it was (smcint/project/nrbfrecords.py), an axis parameter's present value
inside its own XML (smcint/project/settings.py). A change this cannot write
so is `writing.Unwritable`, with the reason; one with no value for the file
is a line that gives none where the project has no such line, most often a
value written another way than `name = value`, and there is nothing to
write for it.

What a value is written as is what reads back as the file's text: a text
that would read back as another (`1` for a member that holds `1.0`) is
refused, so that an import never ends in a project that compares different
from the text it was given.

That comparison sees the members the text shows and no more. A slave's
value is written by writing its whole configuration again from the records
read, and after the records come the device descriptions, far the most of
its bytes, which nothing of smcint reads. So the bytes are checked here,
where they are made: a configuration is changed only if, read and written
with nothing changed, it is the bytes it was, and what is written is as
much longer than that as the changed values are, which for a slave's is not
at all.

Some values are where other entries look, and the text does not show those
entries. Where they were measured to follow the value, they are made to:
a slave's proxy entity is labelled with its station address in all of the
267 there are in the store and the samples, and an axes group has an entity
under it for each of its axes, named after the axis and labelled with its
number. Where it was not, the value is refused: an axis's number, type and
slave, an axes group's number, type and how many axes it has, and the
station address of a slave with a drive's entities under the EtherCAT
node, whose topology says the address too and was seen not to follow it,
not even when the IDE saved the project (SPEC 9.1 F82).

A parameter of an axis, an axes group or the controller's setup is held to
what its payload says it may be (`settings.misfit`), and a station address
to 1 to 512 and to being no other slave's. The last is asked once every
change is in (`clashes`), so that two slaves can swap theirs.

The text names a slave or an axis by its name (smcint/sync/settingsfiles.py);
what is written is the id the project names it by.

Whatever is written, the project's configuration compare id is given a new
value (SPEC 9.2 B18).
"""
import re
import struct
from collections import Counter
from dataclasses import replace

from smcint.project import ethercat, indexedit, nrbf, nrbfrecords, settings
from smcint.project.errors import CodecError
from smcint.project.index import CONTENT
from smcint.sync import settingsfiles, settingstext
from smcint.sync.writing import Unwritable

# What of a slave may be changed. Its Profile is its model, and a PDO
# mapping's entries are where its process data lie (SPEC 9.1 F62); a
# change of either is a slave deleted and another added.
_SLAVE_VALUES = re.compile(r"StationAddress|IsEnabled")
# Values that make a drive act otherwise, and no copy the IDE opened had
# one changed: which PDO mappings are on, and the drive's parameters. Whether
# turning a mapping on moves other members with it is not known (SPEC 9.2
# B18), so these are refused until the IDE is seen to take one.
_UNSEEN = re.compile(r"SdoSettings/.+|PdoMapping[0-9A-Fa-f]+/IsEnabled")
_PDO_ENTRY = re.compile(r"PdoMapping[0-9A-Fa-f]+/Pdo\d+")
PROFILE = "Profile"
ADDRESS = "StationAddress"
LAST_ADDRESS = 512
_GUID = "Guid"
PROXY = "SlaveProxy"
_DEVICE = "IODeviceId"
# The entity under the EtherCAT node that a drive's own entities hang from,
# and what in its payload says whose drive it is.
DRIVE = "Servo"
_DRIVE_SLAVE = re.compile(r"<IODeviceID>([^<]*)</IODeviceID>")
_TRACKING_ID = "TrackingId"
# A proxy's label: a word, the station address, the model and the name.
_PROXY_LABEL = re.compile(r"(\D*?)(\d+)( : .*)")
LABEL = "DN"

# The group of an axis's parameters that its number, its type and its slave
# are in, and an axes group's that has its number, its type and its axes.
_AXIS_GENERAL = "NexAxisGeneralSetting"
_GROUP_GENERAL, _GROUP_AXIS, _ = settingsfiles.REFERENCES[
    settingsfiles.AXES_GROUP]
_AXIS_NUMBER = "NexAxisAxisNumber"
LINK = "AxisSettingLinkEntity"
# A link's label: what stands before the axis, the axis, its number and
# the controller (`軸A0: X (0,MC1)`).
_LINK_LABEL = re.compile(r"(.*: )(.*) \((\d+),([^)]*)\)")

# What of a controller's setup may be changed: whether each memory area
# for CJ-series units is there, which the IDE's build was seen to go by
# (SPEC 9.1 F102). An area's size was not tried.
_SETUP_VALUES = re.compile(
    r"NexCpuCjMemorySettingTable(CIO|WR|HR|DM)Generation")

COMPARE_ID = "SourceCompareId"
_COMPARE_ID = re.compile(r"(<ConfigurationSourceCompareId>)[^<]*"
                         r"(</ConfigurationSourceCompareId>)")

_BOOLEAN, _SINGLE, _DOUBLE, _STRING = 1, 11, 6, 18
_INTEGERS = (2, 7, 8, 9, 10, 14, 15, 16)


class Writer:
    """The settings an import changes, put together: the payloads by entry
    name, and the edits of the index."""

    def __init__(self, project, new_id):
        self.project = project
        self.new_id = new_id
        self.payloads = {}
        self.index = []
        self._tokens = {}
        # {path of a slave's file: (entry, its new station address)}
        self._moved = {}
        self._entities = {entity.id: entity for entity in project.top.walk()}

    def change(self, kind, item, changes):
        for place, _old, new in changes:
            if place == settingstext.HEADING:
                raise Unwritable("the file's heading names another, and "
                                 "smcint does not yet rename one")
            if new is None:
                raise Unwritable(
                    "the file's line %s gives no value, and it is not a "
                    "line the project has without one; a value is written "
                    "`name = value`" % settingstext.name_of(place))
        entity = self._entities[item.sources[0]]
        if kind == settingsfiles.ETHERCAT_SLAVE:
            self._slave(entity, item, changes)
        else:
            self._parameters(entity, kind, changes, item.ids)
        self.renew_compare_id()

    def clashes(self):
        """{path: why} of the slaves whose new station address is another's
        too, all changes made."""
        used = {entry: Counter(
            slave.get(ADDRESS) for _name, slave in ethercat.slave_objects(
                self.payloads[entry]))
            for entry in {entry for entry, _new in self._moved.values()}}
        return {path: "the project would have %d slaves at the station "
                      "address %d" % (used[entry][new], new)
                for path, (entry, new) in self._moved.items()
                if used[entry][new] > 1}

    def _slave(self, entity, item, changes):
        entry = "%s.%s" % (entity.id, settingsfiles.BINARY)
        data = self.project.container.read(entry)
        tokens, rest = self._stream(entry, data)
        slave = dict(ethercat.slave_objects(data))[item.unit]
        held = nrbfrecords.members(tokens)
        shared = _shared(tokens)
        edits, address = {}, None
        for place, old, new in changes:
            key = _slave_key(place, old,
                             (slave.identity, place[0][0]) in shared)
            token = _member_token(slave, key, held)
            edits[token] = _typed(token, key, new)
            if key == ADDRESS:
                if not 1 <= edits[token] <= LAST_ADDRESS:
                    raise Unwritable("a slave's %s is 1 to %d, and not %s"
                                     % (key, LAST_ADDRESS, new))
                address = (old, new)
                moved = (entry, edits[token])
        try:
            changed = nrbfrecords.edited(tokens, edits)
        except CodecError as exc:
            raise Unwritable(str(exc)) from exc
        written = _rewritten(self.payloads.get(entry, data), tokens, changed,
                             rest)
        if address is not None:
            self._refuse_drive(slave.get(_GUID))
            self._relabel_proxy(slave.get(_GUID), *address)
            self._moved[item.path] = moved
        self._tokens[entry] = (changed, rest)
        self.payloads[entry] = written

    def _stream(self, entry, data):
        """The records of a configuration and the bytes after them, as the
        changes made so far left them. All of it is written from these and
        nothing from `data`, so read for the first time it has to be
        written back as the bytes it is: one that is not holds something
        read otherwise than it stands, which a change of any value would
        write along with it."""
        if entry in self._tokens:
            return self._tokens[entry]
        tokens, rest = nrbfrecords.read(data)
        if nrbfrecords.write(tokens, rest) != data:
            raise Unwritable(
                "the EtherCAT configuration is not written back as the bytes "
                "it is, so it holds something smcint does not read in full; "
                "change the slave in Sysmac Studio")
        self._tokens[entry] = (tokens, rest)
        return tokens, rest

    def _relabel_proxy(self, guid, old, new):
        """The proxy entity of the slave says its station address. A
        project with no proxies at all, as the demo is, has none to say
        it."""
        every = [entity for entity in self._entities.values()
                 if entity.subtype == PROXY]
        if not every:
            return
        proxies = [entity for entity in every if self._proxied(entity) == guid]
        if len(proxies) != 1:
            raise Unwritable("the project has %d proxies of the slave, not "
                             "one, and their label says its station address"
                             % len(proxies))
        label = proxies[0].attributes.get(LABEL, "")
        match = _PROXY_LABEL.fullmatch(label)
        if match is None or match.group(2) != old:
            raise Unwritable("the slave's proxy is labelled %r, which does "
                             "not say its station address as smcint knows "
                             "it" % label)
        self.index.append(lambda text: indexedit.with_attributes(
            text, proxies[0].id,
            {LABEL: match.group(1) + new + match.group(3)}))

    def _refuse_drive(self, guid):
        """Refuse to move a slave whose drive's entities say where it was:
        those of it, and any whose payload does not say whose they are."""
        for entity in self._entities.values():
            if entity.type != DRIVE:
                continue
            data = self.project.payload(entity)
            found = _DRIVE_SLAVE.findall(
                data.decode("utf-8-sig", "replace")) if data else []
            if len(found) != 1 or found[0] == guid:
                raise Unwritable(
                    "the slave has a drive's entities under the EtherCAT "
                    "node, whose topology says the station address too and "
                    "does not follow it; change the address "
                    "in Sysmac Studio")

    def _proxied(self, entity):
        entry = "%s.%s" % (entity.id, settingsfiles.BINARY)
        if settingsfiles.BINARY not in self.project.entries_of(entity):
            return None
        proxy = nrbf.parse(self.project.container.read(entry))
        return ethercat.guid(proxy.get(_DEVICE)) \
            if isinstance(proxy, nrbf.Instance) else None

    def _parameters(self, entity, kind, changes, ids):
        data = self.project.payload(entity)
        if data is None:
            raise Unwritable("the project holds no payload for it")
        groups = settings.axis(data)
        held = settingstext.places(groups)
        wanted = {}
        for place, _old, new in changes:
            _parameter(place, held)
            wanted[place] = new
        if kind == settingsfiles.CONTROLLER_SETUP:
            for place in wanted:
                _setup_value(place)
        elif kind == settingsfiles.AXES_GROUP:
            wanted = _ids(wanted, ids)
            self._group_axes(entity, held, wanted)
        elif any(place[0][0] == _AXIS_GENERAL for place in wanted):
            raise Unwritable(
                "smcint does not yet change the general settings of an axis "
                "(its number, its type, its slave), which other entries "
                "follow; change them in Sysmac Studio")
        for place, new in wanted.items():
            why = settings.misfit(held[place], new)
            if why:
                raise Unwritable("%s %s, and not %r"
                                 % (settingstext.name_of(place), why, new))
        self.payloads["%s.%s" % (entity.id, CONTENT)] = settings.axis_written(
            data, _given(groups, wanted))

    def _group_axes(self, entity, held, wanted):
        """An axes group's axes may be other axes; the rest of its general
        settings may not change here."""
        moved = {place: new for place, new in wanted.items()
                 if place[0][0] == _GROUP_GENERAL}
        others = [place for place in moved
                  if not _GROUP_AXIS.fullmatch(place[0][1])]
        if others:
            raise Unwritable(
                "smcint does not yet change %s of an axes group, which other "
                "entries follow; change it in Sysmac Studio"
                % settingstext.name_of(others[0]))
        axes = {axis.attributes.get(settingsfiles.TRACKING_ATTRIBUTE): axis
                for axis in self._entities.values()
                if axis.type == settingsfiles.AXIS_ENTITY}
        for place, new in moved.items():
            self._relink(entity, axes, held[place].value, new)
        members = [wanted.get(place, node.value)
                   for place, node in held.items()
                   if place[0][0] == _GROUP_GENERAL
                   and _GROUP_AXIS.fullmatch(place[0][1])]
        members = [member for member in members if member]
        if len(set(members)) != len(members):
            raise Unwritable("the axes group would have one axis twice")

    def _relink(self, group, axes, old, new):
        """The entity under the group for the axis it had is the one for
        the axis it has: named after it, and labelled with its number."""
        if not old or not new:
            raise Unwritable("smcint does not yet add an axis to an axes "
                             "group or take one out")
        if new not in axes or old not in axes:
            raise Unwritable("no axis of the project has the tracking id %s"
                             % (new if new not in axes else old))
        was, now = axes[old], axes[new]
        links = [child for child in group.children
                 if child.type == LINK and child.name == was.name]
        if len(links) != 1:
            raise Unwritable("the axes group has %d entities for the axis "
                             "%s, not one" % (len(links), was.name))
        label = links[0].attributes.get(LABEL, "")
        match = _LINK_LABEL.fullmatch(label)
        if match is None or match.group(2) != was.name \
                or match.group(3) != self._axis_number(was):
            raise Unwritable("the axes group's entity for %s is labelled %r, "
                             "which does not say the axis as smcint knows it"
                             % (was.name, label))
        changed = {"name": now.name, LABEL: "%s%s (%s,%s)" % (
            match.group(1), now.name, self._axis_number(now),
            match.group(4))}
        self.index.append(lambda text: indexedit.with_attributes(
            text, links[0].id, changed))

    def _axis_number(self, axis):
        data = self.project.payload(axis)
        numbers = [parameter.value for group in settings.axis(data or b"")
                   for parameter in group.children
                   if parameter.name == _AXIS_NUMBER]
        if len(numbers) != 1:
            raise Unwritable("the axis %s has %d axis numbers, not one"
                             % (axis.name, len(numbers)))
        return numbers[0]

    def renew_compare_id(self):
        """The configuration's compare id, given a new value once."""
        found = [entity for entity in self._entities.values()
                 if entity.type == COMPARE_ID]
        if not found:
            return
        if len(found) != 1:
            raise Unwritable("the project has %d configuration compare ids, "
                             "not one" % len(found))
        entry = "%s.%s" % (found[0].id, CONTENT)
        if entry in self.payloads:
            return
        data = self.project.payload(found[0]) or b""
        text, count = _COMPARE_ID.subn(
            lambda match: match.group(1) + self.new_id() + match.group(2),
            data.decode("utf-8-sig"))
        if count != 1:
            raise Unwritable("the configuration compare id is not where "
                             "smcint looks for it")
        written = text.encode("utf-8")
        self.payloads[entry] = (b"\xef\xbb\xbf" + written
                                if data.startswith(b"\xef\xbb\xbf")
                                else written)


def _setup_value(place):
    """Raise unless this place of a controller's setup is one smcint
    changes."""
    name = place[0][-1]
    if settingsfiles.BOARD.fullmatch(name):
        # Written alone, the board has no I/O: a variable at one of its
        # ports was refused by the IDE's build (SPEC 9.1 F104).
        raise Unwritable(
            "an option board is put into a slot by Sysmac Studio, which "
            "makes the board's I/O with it: import with the project open "
            "in Sysmac Studio, and without --reopen")
    if not _SETUP_VALUES.fullmatch(name):
        raise Unwritable(
            "smcint does not yet change %s of the controller's setup; it "
            "changes which memory areas for CJ-series units there are. "
            "Change it in Sysmac Studio"
            % settingstext.name_of(place))


def _rewritten(was, tokens, changed, rest):
    """The configuration `was` of `tokens`, written with those that
    `changed`. It may be longer or shorter by what the changed ones are
    written longer or shorter, which for a value of a fixed size is not at
    all; by any other length, something besides the values would be
    written otherwise than it stands, and where that is among the device
    descriptions nothing that reads the project back would see it."""
    pairs = [(old, new) for old, new in zip(tokens, changed)
             if old is not new]
    wanted = len(was) + len(nrbfrecords.write([new for _old, new in pairs])) \
        - len(nrbfrecords.write([old for old, _new in pairs]))
    written = nrbfrecords.write(changed, rest)
    if len(written) != wanted:
        raise Unwritable(
            "the EtherCAT configuration would be written %d bytes long, and "
            "with the values that change it is %d: something else of it "
            "would change too" % (len(written), wanted))
    return written


def _shared(tokens):
    """(object id, member) of every member that holds a string another
    member holds too: written as a reference to it, or written first and
    referred to (SPEC 9.1 F62)."""
    referred = {token.fields[0] for token in tokens
                if token.kind == nrbfrecords.REFERENCE}
    return {(token.owner, token.key) for token in tokens
            if token.kind == nrbfrecords.REFERENCE
            or (token.kind == nrbfrecords.STRING
                and token.fields[0] in referred)}


def _ids(wanted, ids):
    """The axes an axes group's file names, as the ids the project names
    them by."""
    found = dict(wanted)
    for place, new in wanted.items():
        if place[0][0] == _GROUP_GENERAL and _GROUP_AXIS.fullmatch(
                place[0][1]) and new:
            if new not in ids:
                raise Unwritable("no axis of the project with a file is "
                                 "named %s" % new)
            found[place] = ids[new]
    return found


def _slave_key(place, old, shared):
    """The member a slave's change is to, if it may be changed."""
    path, occurrence = place
    key = path[0]
    if settingsfiles.KEPT_OUT.fullmatch(key):
        raise Unwritable("%s is an id the project keeps and the text leaves "
                         "out" % key)
    if key == settingsfiles.MOTOR:
        raise Unwritable("the motor of a slave the project has is changed "
                         "in Sysmac Studio; smcint gives a slave its motor "
                         "only when it adds the slave")
    if len(path) > 1 or _PDO_ENTRY.fullmatch(key):
        raise Unwritable("%s is an entry of a PDO mapping, and smcint does "
                         "not change which entries a mapping has"
                         % settingstext.name_of(place))
    if key == PROFILE:
        raise Unwritable("the Profile is the slave's model, and another "
                         "model is another slave, which smcint does not yet "
                         "add")
    if old is None or occurrence:
        raise Unwritable("the slave has no member %s"
                         % settingstext.name_of(place))
    if shared:
        raise Unwritable("%s holds a string other members hold too, and "
                         "changing it would change them" % key)
    if _UNSEEN.fullmatch(key):
        raise Unwritable("%s changes how the drive acts, and Sysmac Studio "
                         "has not been seen to take such a change from "
                         "smcint; change it in Sysmac Studio"
                         % key)
    if not _SLAVE_VALUES.fullmatch(key):
        raise Unwritable("smcint does not yet change %s of a slave; it "
                         "changes StationAddress and IsEnabled" % key)
    return key


def _member_token(slave, key, held):
    value = slave.get(key)
    if isinstance(value, nrbf.Instance) \
            and list(value.members) == [ethercat.ENUM_VALUE]:
        token = held.get((value.identity, ethercat.ENUM_VALUE))
    else:
        token = held.get((slave.identity, key))
    if token is None:
        raise Unwritable("%s is not a value the slave holds itself" % key)
    return token


def _typed(token, key, text):
    """The value a member is written with, for it to read back as `text`."""
    primitive = _STRING if token.kind == nrbfrecords.STRING \
        else token.fields[0]
    try:
        value = _converted(primitive, text)
    except (ValueError, struct.error, OverflowError):
        value = None
    if value is None or ethercat.said(value) != text:
        raise Unwritable("%s holds a value of .NET primitive type %d, and %r "
                         "is not one as the project writes it (it holds %s)"
                         % (key, primitive, text,
                            ethercat.said(token.fields[1])))
    return value


def _converted(primitive, text):
    if primitive == _STRING:
        return text
    if primitive == _BOOLEAN:
        return {"True": True, "False": False}.get(text)
    if primitive in _INTEGERS:
        value = int(text)
        struct.pack("<" + nrbfrecords.FIXED[primitive], value)
        return value
    if primitive in (_DOUBLE, _SINGLE):
        value = float(text)
        if primitive == _SINGLE:
            (value,) = struct.unpack("<f", struct.pack("<f", value))
        return value
    return None


def _parameter(place, held):
    """Refuse a change to what is no one parameter of the payload."""
    path, occurrence = place
    if path[:1] == (_TRACKING_ID,):
        raise Unwritable("the tracking id is an id the project keeps and the "
                         "text leaves out")
    node = held.get(place)
    if len(path) != 2 or node is None or node.problem is not None:
        raise Unwritable("it has no parameter %s"
                         % settingstext.name_of(place))
    if occurrence or (path, 1) in held:
        raise Unwritable("it has more than one parameter %s, and the text "
                         "cannot say which" % settingstext.name_of(place))


def _given(groups, wanted):
    """The groups with the wanted values and None for every other, which
    `settings.axis_written` leaves as it is."""
    seen = {}
    given = []
    for group in groups:
        children = []
        for parameter in group.children:
            path = (group.name, parameter.name)
            place = (path, seen.get(path, 0))
            seen[path] = place[1] + 1
            children.append(replace(parameter, value=wanted.get(place)))
        given.append(replace(group, children=tuple(children)))
    return tuple(given)
