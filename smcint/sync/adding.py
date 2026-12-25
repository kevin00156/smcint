"""A slave, an axis and an axes group the project lacks, made by the IDE
from their files (SPEC 6.1).

The IDE adds them from a file of motor sizing tool results (SPEC 9.1 F81),
and so it makes what an engineer adding them by hand gets: the default PDO
mappings of the slave's device description, the drive's own entities, the
axis's global variable, the primary task's list of slaves to refresh. What
that file cannot say is the IDE's default, whatever the text says of it;
a text that says otherwise reads back as other, and the import is not ok.

Everything is checked here before the IDE is asked, because the IDE takes
a file that is wrong and says it is done (F81): a slave of a model that
another slave at that address has is skipped and the axis bound to it is
left with no slave, and an axis with values that make it invalid is added
and builds. So a thing is refused here when its file lacks what the IDE's
file needs, and when its name, address or number is taken. An axis is
added only with a slave added in the same import, and an axes group only
with its axes: how the IDE binds a new axis to a slave the project has was
not measured, nor whether one import may name what another made.

The file needs one slave and one axis at least; the IDE's schema says so.
"""
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from smcint.sync import settingsfiles, settingstext

SLAVE, AXIS, GROUP = (settingsfiles.ETHERCAT_SLAVE, settingsfiles.AXIS,
                      settingsfiles.AXES_GROUP)

PROFILE = "Profile"
ADDRESS = "StationAddress"
MOTOR = "MotorSettings"
MOTOR_NAME = "MotorModelName"
# The motor sizing tool's motor, every key its schema asks for. The project
# keeps the model alone (smcint/sync/settingsfiles.py), so the others are
# read only when a slave is added.
MOTOR_KEYS = ("MotorModelFamily", "MotorFamilyID", MOTOR_NAME,
              "MotorRatedRotation", "MotorRatedVoltage", "MotorPower",
              "MotorEncoderCode", "MotorBrake", "MotorOilSeal", "MotorShaft",
              "MotorConnectorType")

_GENERAL = "NexAxisGeneralSetting"
_NUMBER = "NexAxisAxisNumber"
_TYPE = "NexAxisAxisType"
_SERVO = "NexAxisServoType"
_SLAVE = "NexAxisOutputDevice1"
_CHANNEL = "NexAxisOutputDevice1Channel"
# What an axis's file must say for it to be added, group by group, in the
# order the IDE's file has them. Its units and velocities are among them:
# an axis whose units were left to a default was added as invalid (F81).
AXIS_KEYS = (
    (_GENERAL, (_NUMBER, "NexAxisUseAxis", _TYPE, _SLAVE, _CHANNEL)),
    ("NexAxisScaling", ("NexAxisUnitsConversion", "NexAxisUnitsNumerator",
                        "NexAxisUnitsDenominator")),
    ("NexAxisDynamics", ("NexAxisMaxVelocity", "NexAxisMaxJogVelocity",
                         "NexAxisMaxAcceleration",
                         "NexAxisMaxDeceleration")),
    ("NexAxisCount", ("NexAxisCountMode", "NexAxisEncoderTypes")),
)
# The project holds a choice of these as the place of its word in the
# IDE's file's list, from 1: pulse and degree, and the linear mode, were
# seen so (F81), the rest go by the same order (SPEC 9.2 B19).
_WORDS = {"NexAxisUnitsConversion": ("pulse", "mm", "um", "nm", "degree",
                                     "inch"),
          "NexAxisCountMode": ("Linear mode", "Rotary mode")}
_ELEMENT = re.compile(r"EnumElement([1-9]\d*)")

_GROUP_GENERAL = "NexAxisGroupGeneralSetting"
_GROUP_NUMBER = "NexAxisGroupGroupNumber"
_GROUP_USE = "NexAxisGroupGroupUse"
_GROUP_TYPE = "NexAxisGroupGroupType"
_GROUP_AXIS = "NexAxisGroupGroupTypeNexAxisGroupAxis"
_GROUP_AXES = {"NexAxisGroup2Axes": "XY", "NexAxisGroup3Axes": "XYZ",
               "NexAxisGroup4Axes": "XYZU"}

_PROFILE = re.compile(r"([0-9A-Fa-f]{8}):([0-9A-Fa-f]{8}):([0-9A-Fa-f]{8}):"
                      r"(.+)")
_FORMAT = ("1", "0")
# The IDE's schema for the file takes a controller's detail of exactly this
# many characters, and refuses the whole file for one of six, as an
# NX1P2's `1040DT` is (SPEC 9.1 F105).
_DETAIL_CHARS = 4
_PROJECT_NAME = "smcint"


class Unaddable(Exception):
    """A thing that cannot be added, and why."""


@dataclass(frozen=True)
class New:
    """A file of a thing the project lacks: its kind, its path, and what it
    says (smcint/sync/settingstext.py)."""

    kind: str
    path: str
    said: object

    @property
    def name(self):
        return self.said.name


@dataclass(frozen=True)
class Taken:
    """What the project has that a new thing must not be: by kind, the
    names, the slaves' addresses, the axes' and the groups' numbers; and
    the names of its global variables, which an axis's name becomes."""

    names: dict
    addresses: set
    numbers: dict
    variables: set


def taken(items, variables):
    """What the settings `items` (smcint/sync/settingsfiles.py) and the
    global variables of the project take."""
    names = {kind: set() for kind in settingsfiles.KINDS}
    addresses, numbers = set(), {AXIS: set(), GROUP: set()}
    for item in items:
        names[item.kind].add(item.unit.casefold())
        held = settingstext.places(item.content.nodes)
        if item.kind == SLAVE:
            addresses.update(_values(held, (ADDRESS,)))
        elif item.kind == AXIS:
            numbers[AXIS].update(_values(held, (_GENERAL, _NUMBER)))
        elif item.kind == GROUP:
            numbers[GROUP].update(
                _values(held, (_GROUP_GENERAL, _GROUP_NUMBER)))
    return Taken(names, addresses, numbers,
                 {name.casefold() for name in variables})


def _values(held, path):
    return {node.value for (each, _n), node in held.items()
            if each == path and node.value}


def checked(news, taken_):
    """{path: why} of every new thing that is refused, and the things that
    may go into the IDE's file. A thing whose slave or axes are refused is
    refused too."""
    refused = {}
    by_kind = {kind: [new for new in news if new.kind == kind]
               for kind in settingsfiles.KINDS}
    for kind, check in ((SLAVE, _slave), (AXIS, _axis), (GROUP, _group)):
        _twice(by_kind[kind], kind, refused)
        for new in by_kind[kind]:
            if new.path in refused:
                continue
            try:
                _named(new)
                check(new, taken_, by_kind, refused)
            except Unaddable as exc:
                refused[new.path] = str(exc)
    left = [new for new in news if new.path not in refused]
    if left and not (any(new.kind == SLAVE for new in left)
                     and any(new.kind == AXIS for new in left)):
        for new in left:
            refused[new.path] = (
                "Sysmac Studio adds a slave, an axis and an axes group from "
                "one file that holds a slave and an axis at least, and this "
                "import adds no %s; add them together, or add it in Sysmac "
                "Studio" % ("axis" if any(new.kind == SLAVE for new in left)
                            else "slave"))
        left = []
    return refused, left


def _twice(news, kind, refused):
    """Two files of the import that would be one thing."""
    seen = {}
    for new in news:
        seen.setdefault(new.name.casefold(), []).append(new)
    for same in seen.values():
        if len(same) > 1:
            for new in same:
                refused[new.path] = ("%d files add a %s named %s"
                                     % (len(same), _what(kind), new.name))


def _named(new):
    stem = new.path.rpartition("/")[2].rpartition(".")[0]
    if stem.casefold() != new.name.casefold():
        raise Unaddable("the file is named %s and its heading names %s; "
                        "the IDE would make %s, and the file would name "
                        "nothing" % (stem, new.name, new.name))


def _what(kind):
    return {SLAVE: "slave", AXIS: "axis", GROUP: "axes group"}[kind]


def _value(new, *path):
    """The file's value at this path, or Unaddable when it gives none."""
    found = [node.value for (each, occurrence), node
             in settingstext.places(new.said.nodes).items()
             if each == path and node.problem is None]
    if len(found) != 1 or found[0] is None or found[0] == "" \
            and path[-1] not in _MAY_BE_EMPTY:
        raise Unaddable("a new %s's file must say %s, and Sysmac Studio "
                        "does not guess it" % (_what(new.kind),
                                               "/".join(path)))
    return found[0]


# A motor without a brake, an oil seal or a connector of its own says so
# with nothing (the schema lists "" among each one's words).
_MAY_BE_EMPTY = {"MotorBrake", "MotorOilSeal", "MotorShaft",
                 "MotorConnectorType", "MotorEncoderCode"}


def _free(new, taken_, kind):
    if new.name.casefold() in taken_.names[kind]:
        raise Unaddable("the project has a %s named %s already"
                        % (_what(kind), new.name))


def _slave(new, taken_, by_kind, refused):
    _free(new, taken_, SLAVE)
    profile = _value(new, PROFILE)
    if _PROFILE.fullmatch(profile) is None:
        raise Unaddable("its Profile is %r, which is not vendor:product:"
                        "revision:model as an export writes it" % profile)
    address = _number(new, ADDRESS)
    if not 1 <= int(address) <= 512:
        raise Unaddable("its StationAddress is %r, and a slave's is 1 to "
                        "512" % address)
    if address in taken_.addresses:
        raise Unaddable("the project has a slave at the station address %s "
                        "already; Sysmac Studio would take this one for "
                        "that one" % address)
    same = [other for other in by_kind[SLAVE] if other is not new
            and _given(other, ADDRESS) == address]
    if same:
        raise Unaddable("%s is at the station address %s too"
                        % (same[0].name, address))
    for key in MOTOR_KEYS:
        _value(new, MOTOR, key)


def _number(new, *path):
    """A number written as an export writes one. The numbers taken are
    told apart as text, so `01` would pass for free beside a `1`."""
    value = _value(new, *path)
    if not (value.isascii() and value.isdecimal()) \
            or str(int(value)) != value:
        raise Unaddable("its %s is %r, and a number here is digits alone, "
                        "with no sign and no zero before it"
                        % (path[-1], value))
    return value


def _given(new, *path):
    try:
        return _value(new, *path)
    except Unaddable:
        return None


def _axis(new, taken_, by_kind, refused):
    _free(new, taken_, AXIS)
    if new.name.casefold() in taken_.variables:
        raise Unaddable("the project has a global variable named %s, which "
                        "is the name the axis's variable would have"
                        % new.name)
    for group, keys in AXIS_KEYS:
        for key in keys:
            _value(new, group, key)
    if _value(new, _GENERAL, _TYPE) != _SERVO:
        raise Unaddable("smcint adds a servo axis (%s) and no other kind "
                        "yet" % _SERVO)
    number = _number(new, _GENERAL, _NUMBER)
    if number in taken_.numbers[AXIS] or any(
            _given(other, _GENERAL, _NUMBER) == number
            for other in by_kind[AXIS] if other is not new):
        raise Unaddable("another axis has the number %s" % number)
    for key, words in _WORDS.items():
        group = next(group for group, keys in AXIS_KEYS if key in keys)
        _word(_value(new, group, key), words, key)
    slave = _value(new, _GENERAL, _SLAVE)
    slaves = [other for other in by_kind[SLAVE]
              if other.name.casefold() == slave.casefold()]
    if not slaves:
        raise Unaddable(
            "its slave %s is no slave this import adds, and smcint adds an "
            "axis only with its slave: how Sysmac Studio binds a new axis "
            "to a slave the project has was not measured" % slave)
    if slaves[0].path in refused:
        raise Unaddable("its slave %s is refused" % slave)


def _word(value, words, key):
    match = _ELEMENT.fullmatch(value)
    if match is None or int(match.group(1)) > len(words):
        raise Unaddable("%s is %r, and the project holds it as EnumElement1 "
                        "to EnumElement%d (%s)" % (key, value, len(words),
                                                   ", ".join(words)))
    return words[int(match.group(1)) - 1]


def _group(new, taken_, by_kind, refused):
    _free(new, taken_, GROUP)
    if new.name.casefold() in taken_.variables:
        raise Unaddable("the project has a global variable named %s, which "
                        "is the name the group's variable would have"
                        % new.name)
    _value(new, _GROUP_GENERAL, _GROUP_USE)
    number = _number(new, _GROUP_GENERAL, _GROUP_NUMBER)
    if number in taken_.numbers[GROUP] or any(
            _given(other, _GROUP_GENERAL, _GROUP_NUMBER) == number
            for other in by_kind[GROUP] if other is not new):
        raise Unaddable("another axes group has the number %s" % number)
    kind = _value(new, _GROUP_GENERAL, _GROUP_TYPE)
    if kind not in _GROUP_AXES:
        raise Unaddable("its %s is %r, and it is one of %s"
                        % (_GROUP_TYPE, kind, ", ".join(_GROUP_AXES)))
    axes = {axis.name.casefold(): axis for axis in by_kind[AXIS]}
    for letter in _GROUP_AXES[kind]:
        name = _value(new, _GROUP_GENERAL, _GROUP_AXIS + letter)
        axis = axes.get(name.casefold())
        if axis is None:
            raise Unaddable(
                "its axis %s is no axis this import adds, and smcint adds "
                "an axes group only with its axes" % name)
        if axis.path in refused:
            raise Unaddable("its axis %s is refused" % name)


def sizing_file(controller, news):
    """The file of motor sizing tool results that adds `news`, which
    `checked` let through, to a project of this controller
    (smcint/project/controller.py)."""
    data = ET.Element("Data")
    project = ET.SubElement(data, "ProjectProperty")
    _texts(project, ("FormatMajorRevision", _FORMAT[0]),
           ("FormatMinorRevision", _FORMAT[1]), ("ProjectName", _PROJECT_NAME))
    system = ET.SubElement(data, "SystemConfiguration")
    _texts(ET.SubElement(system, "Controller"),
           ("ModelName", controller.model),
           ("ModelDetail", controller.detail[:_DETAIL_CHARS]),
           ("MajorVersion", str(controller.version[0])),
           ("MinorVersion", str(controller.version[1])))
    devices = ET.SubElement(system, "Devices")
    slaves = [new for new in news if new.kind == SLAVE]
    addresses = {new.name.casefold(): _value(new, ADDRESS) for new in slaves}
    for new in slaves:
        _device(ET.SubElement(devices, "Device"), new)
    axes = ET.SubElement(data, "NexAxisSettings")
    numbers = {}
    for new in news:
        if new.kind == AXIS:
            numbers[new.name.casefold()] = _value(new, _GENERAL, _NUMBER)
            _axis_setting(ET.SubElement(axes, "NexAxisSetting"), new,
                          addresses)
    groups = [new for new in news if new.kind == GROUP]
    if groups:
        holder = ET.SubElement(data, "NexAxisGroupSettings")
        for new in groups:
            _group_setting(ET.SubElement(holder, "NexAxisGroupSetting"), new,
                           numbers)
    ET.indent(data)
    return ET.tostring(data, encoding="utf-8", xml_declaration=True)


def _texts(parent, *pairs):
    for tag, text in pairs:
        ET.SubElement(parent, tag).text = text


def _device(device, new):
    vendor, product, revision, model = _PROFILE.fullmatch(
        _value(new, PROFILE)).groups()
    revision = int(revision, 16)
    _texts(device, ("DeviceName", new.name),
           ("NodeAddress", _value(new, ADDRESS)), ("TypeName", model),
           ("VendorId", "#x" + vendor.upper()),
           ("ProductCode", "#x" + product.upper()),
           ("MajorRevision", str(revision >> 16)),
           ("MinorRevision", str(revision & 0xFFFF)))
    _texts(ET.SubElement(device, MOTOR),
           *((key, _value(new, MOTOR, key)) for key in MOTOR_KEYS))


def _current(parent, tag, value):
    ET.SubElement(ET.SubElement(parent, tag), "CurrentValue").text = value


def _axis_setting(setting, new, addresses):
    general = ET.SubElement(setting, _GENERAL)
    _current(general, _NUMBER, _value(new, _GENERAL, _NUMBER))
    _current(general, "NexAxisAxisName", new.name)
    _current(general, "NexAxisUseAxis",
             _value(new, _GENERAL, "NexAxisUseAxis"))
    _current(general, _TYPE, _value(new, _GENERAL, _TYPE))
    _current(general, "NexAxisDevice",
             addresses[_value(new, _GENERAL, _SLAVE).casefold()])
    _current(general, "NexAxisDeviceChannel",
             _value(new, _GENERAL, _CHANNEL))
    for group, keys in AXIS_KEYS[1:]:
        holder = ET.SubElement(setting, group)
        for key in keys:
            value = _value(new, group, key)
            if key in _WORDS:
                value = _word(value, _WORDS[key], key)
            _current(holder, key, value)


def _group_setting(setting, new, numbers):
    general = ET.SubElement(setting, _GROUP_GENERAL)
    _current(general, _GROUP_NUMBER,
             _value(new, _GROUP_GENERAL, _GROUP_NUMBER))
    _current(general, "NexAxisGroupGroupName", new.name)
    _current(general, _GROUP_USE, _value(new, _GROUP_GENERAL, _GROUP_USE))
    kind = _value(new, _GROUP_GENERAL, _GROUP_TYPE)
    _current(general, _GROUP_TYPE, kind)
    for letter in _GROUP_AXES[kind]:
        name = _value(new, _GROUP_GENERAL, _GROUP_AXIS + letter)
        _current(general, _GROUP_AXIS + letter, numbers[name.casefold()])
