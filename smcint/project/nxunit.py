"""Reader for a unit of the CPU rack's NX bus (SPEC 5.1): what it is and
where it sits. Read only: the IDE makes a unit, with its I/O ports and its
place in the tasks' lists (smcint/ide/rack.py).

The unit's payload is XML, a `Module` whose attributes say the vendor, the
product code and the revision of what is fitted, the name the engineer
gave the unit, its serial number and whether it is enabled; below it are
the unit's parameters and I/O ports, which are not read. The model is not
in the payload: a product code is the IDE's to look up. It is in the label
the IDE gives the unit's entity, with the unit's number and its name:
`單元1:NX-OC4633(N1)`, the first word being the display language's (SPEC 9.1
F103).
"""
import re
import xml.etree.ElementTree as ET

from smcint.project.errors import CodecError
from smcint.project.settings import Node

MODEL = "Model"
NUMBER = "UnitNumber"
NAME = "DeviceName"
# The attributes of the payload that are shown, as it spells them.
_SAID = ("VenderID", "ProductCode", "Revision", "SerialNo", "IsEnabled")
_LABEL = re.compile(r"\D*?(\d+):(.+)\((.*)\)")


def name(data):
    """The name of the unit whose payload this is."""
    return _module(data).get(NAME, "")


def unit(data, label):
    """What a unit's payload and its entity's label say of it, a node
    each: the model and the unit number of the label first, then the
    payload's own. A label that does not read as measured, or names
    another unit than the payload does, is a node with a problem in place
    of the two it would have given."""
    module = _module(data)
    found = _LABEL.fullmatch(label or "")
    if found is None or found.group(3) != module.get(NAME, ""):
        of_label = (Node("its label", problem=(
            "the unit's entity is labelled %r, which does not say its "
            "number, its model and the name %r as smcint knows a label to"
            % (label, module.get(NAME, "")))),)
    else:
        of_label = (Node(MODEL, found.group(2)), Node(NUMBER, found.group(1)))
    return of_label + tuple(Node(key, module.get(key, "")) for key in _SAID
                            if key in module.attrib)


def _module(data):
    try:
        root = ET.fromstring(data.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise CodecError("the unit's payload is not XML: %s" % exc) from exc
    if root.tag != "Module":
        raise CodecError("the unit's payload is a %s and not a Module"
                         % root.tag)
    return root
