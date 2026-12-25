"""Codec for a controller's own payload: which controller it is (SPEC 5.1).

The index calls every controller by one subtype whatever it is; the model
and the unit version are in the payload of the controller's entity, an XML
element for each. Read only: nothing smcint does changes a controller.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from smcint.project.errors import CodecError


@dataclass(frozen=True)
class Controller:
    """`model` and `detail` are the two halves of what the controller is
    sold as (`NX1P2`, `1040DT`); `version` is its unit version as two
    numbers; `packages` is what the payload says of optional function
    packages, as it says it, or None."""

    model: str
    detail: str
    version: tuple
    packages: str | None


def decode(data):
    try:
        root = ET.fromstring(data.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise CodecError("the controller's settings are not XML: %s"
                         % exc) from exc
    said = {child.tag: (child.text or "").strip() for child in root}
    try:
        version = (int(said["MajorVersion"]), int(said["MinorVersion"]))
        model = said["ModelName"]
    except (KeyError, ValueError) as exc:
        raise CodecError("the controller's settings do not say its model "
                         "and version") from exc
    return Controller(model=model, detail=said.get("ModelDetail", ""),
                      version=version, packages=said.get("Packages") or None)
